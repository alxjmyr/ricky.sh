# Ricky architecture

This document is the current architectural contract for Ricky. It describes
boundaries future changes must preserve; it is not an implementation history or
roadmap. Git retains superseded designs and their chronology.

User-facing behavior belongs in `docs/`. Exact schemas, event variants, limits,
and state transitions belong in code and tests unless they define a durable
cross-component boundary.

## Principles

1. **Deterministic harness, stochastic model.** Models propose reasoning and
   actions. Code owns context construction, capability exposure, validation,
   permission, execution, persistence, retry, and recovery.
2. **Provider-neutral core.** Ricky owns canonical Pydantic messages, requests,
   tool calls, results, and events. Provider wire formats remain inside their
   adapters.
3. **Explicit authority.** Discovering or naming a capability never grants the
   right to use it. Interactive permissions and unattended contracts are
   enforced before dispatch.
4. **Observable state machines.** Turns, workflows, jobs, queues, effects, and
   recovery emit or persist typed evidence. Ambiguous work is represented as
   ambiguous rather than inferred successful or safe to retry.
5. **Async ownership.** Core APIs are async. A component closes the resources
   and cancels and awaits the tasks or subprocesses it creates. Sync entry
   points exist only at interface edges.
6. **Serializable boundaries.** Cross-component state uses strict Pydantic
   models that survive a JSON round trip. Secrets use `SecretStr` and never
   enter prompts, events, logs, or user-visible output. User-supplied short-lived
   browser OTP replies and authorized verification messages may use ordinary
   authenticated messaging and provider context, as specified in
   the protected-values contract; this does not expose vault material.

## Component ownership

| Area | Responsibility |
|---|---|
| `interfaces/` | Typer/Rich CLI entry points and concrete messaging transports; owns wire rendering and sync-to-async entry. |
| `runtime/` | Builds one owned capability and session runtime, selects its eligible tool registry, and chooses its schema-loading policy. |
| `agent/` | Agent turn state machine, ordinary context assembly, serializable session state, compaction, typed events, and workflow execution service. |
| `llm/` | Canonical LLM types, provider protocol and factory, and the OpenRouter, Anthropic, and Claude Code adapters. |
| `tools/`, `skills/`, `capabilities/`, `permissions/`, `authority/` | Executable tools, passive prompt resources, installed capability inventory, interactive policy, and specialized delegated constraints. |
| `workflows/`, `jobs/`, `schedules/`, `executions/` | Typed execution DAGs, bounded unattended runs, cron desired state, and immutable ad hoc execution contracts and requests. |
| `profiles/`, `memory/`, `durable_tasks/`, `sessions/` | Runtime access scope, durable knowledge, durable responsibilities, and fenced persistent conversations. |
| `media/` | Provider-neutral session media admission, confined storage, retention, and provider-bound materialization. |
| `protected_values/` | Profile-scoped encrypted agent-usable values, safe catalog metadata, unlock, destination policy, approvals, and local materialization. |
| `browser/` | Profile-scoped browser resources, lifecycle, semantic observations, actions, attachment, and browser-specific safety policy. |
| `notifications/`, `messaging/`, `gateway/` | Logical-route outbox, platform-neutral inbox/delivery, persistent conversation coordination, recovery, health, audit, and retention. |
| `installation.py` | Host-local bootstrap identity, operation locking, compatibility gating, atomic manifest transitions, minimal initialization, and guarded private-data lifecycle. |
| `upgrades/` | Release resolution, migration planning, targeted backup, uv handoff, recovery orchestration, and lifecycle reporting; never subsystem schema implementation. |
| `config.py`, `project_scope.py`, `attachments.py`, `tool_contracts.py`, `tool_schemas.py`, `owned_operation.py` | Shared boundary utilities; they do not own user workflows or subsystem persistence. |

## Dependency boundaries

- Agent turns depend on the `Provider` protocol, never a concrete adapter.
  Provider-specific code remains under `ricky.llm`.
- Non-interface packages do not import `ricky.interfaces`. Concrete messaging
  transports are constructed at an interface composition root and injected
  behind `MessageTransport`.
- Agent-driving chat and persistent-session surfaces use `AgentLoop` or a
  platform-neutral application service. `ricky ask` is the intentional narrow
  exception: it performs one provider request without a session, tools, memory,
  skills, or agent loop.
- `runtime.composition` constructs providers, capabilities, stores, and their
  owned resources. Capability construction receives an issued profile scope
  before it discovers resources. `ProjectScope` binds filesystem authority only;
  it never selects a resource root.
- Tools never call an LLM. A tool accepts validated typed input, performs one
  bounded operation, and returns a typed `ToolResult`.
- Browser control depends on Ricky-owned domain contracts under `ricky.browser`.
  Playwright objects remain private to that subsystem, and browser tools use the
  ordinary capability, permission, effect, and event paths. The complete
  browser contract is in [browser.md](browser.md).
- Protected-value consumers depend on the broker under `ricky.protected_values`; the broker never
  imports a consumer, interface, provider, or browser package. It exposes safe metadata and local
  materialization, never a generic raw-value tool. The complete contract is in
  [protected-values.md](protected-values.md).
- Skills are passive prompt and resource bundles. They cannot register code,
  grant authority, or bypass tool dispatch.
- Tool declarations are the source of capability membership and operational
  metadata. Runners canonicalize arguments and apply permission or contract
  checks before dispatch; `ToolRegistry.dispatch()` alone is not an
  authorization boundary.
- `agent.context.assemble_context()` is the canonical request builder for an
  ordinary `AgentLoop` turn. One-shot `ask`, context compaction, and isolated
  workflow model tasks intentionally use smaller specialized request builders.
- Canonical user input is ordered text and typed media parts. Existing text-only
  interfaces adapt strings at their application boundary. Canonical media
  references contain immutable content identity and source labels, never bytes,
  paths, provider identity, producer details, or retention policy.
- Session media admission and retention belong to `ricky.media`. A runtime binds
  media materialization to the exact session, profile scope, provider, and
  current disclosure policy before injecting that resolver into a provider.
  Provider adapters encode validated bytes but never locate artifacts or decide
  source policy.
- Workflows run beside the ordinary agent loop. Their scheduler uses isolated
  model-task helpers and the shared tool, permission, and event path; it does
  not drive graph steps through `AgentLoop.run_turn()`.
- Each durable subsystem owns its schema, transactions, leases, recovery, and
  pruning. Gateway operations call public store APIs and never reach into
  another subsystem's SQL.
- Each durable subsystem also owns its upgrade adapter and all transforms of
  its SQL or serialized formats. The upgrade coordinator discovers and groups
  physical targets, orders adapters, hashes and journals the plan, backs up
  declared mutable state, and verifies completion; it never embeds another
  subsystem's migration logic. Ordinary store opening creates absent current
  state or validates existing state and does not lazily migrate it.
  The verified target release supplies inspection and planning through a strict
  JSON protocol in a temporary isolated environment. The source release does
  not plan schemas it cannot know. Exclusive revalidation precedes the immutable
  journal and backup; recovery never expands that recorded migration scope.

## Profiles, configuration, and storage

Every runtime receives an immutable `ProfileScope` before provider selection,
context assembly, capability discovery, or scoped store access. Every scope
contains `shared`; child work may preserve or narrow a scope but never widen
it. Provider choice does not grant profile access. Durable resources use
qualified `profile/name` identities wherever local names could shadow.

Read all configuration through `RickySettings` and helpers in `ricky.config`.
The installation configuration lives at `<user_data_dir>/ricky.toml`.
Profile-owned configuration and secrets live below
`<user_data_dir>/profiles/<profile>/`. Configuration values and infrastructure
credentials are file-backed. A host-local XDG bootstrap pointer selects one
immutable `user_data_dir` before those files are read; `RICKY_USER_DATA_DIR` is
the sole Ricky-specific bootstrap environment variable. `XDG_CONFIG_HOME`
selects the host configuration root rather than providing a Ricky setting.
Process and storage settings remain installation-owned. The complete software,
bootstrap, initialization, and removal contract is in
[installation.md](installation.md).

The two repository and runtime roots have different purposes:

- `src/ricky/builtins/` contains the commit-safe skills, workflows, and jobs
  distributed with Ricky. It is product surface, read-only at runtime, and
  resolved from the installed package rather than the working directory. See
  [builtins.md](builtins.md).
- `user_data_dir` contains configuration, credentials, generated state,
  transcripts, checkpoints, attachments, caches, and databases. All paths are
  resolved through `ricky.config`, never hardcoded by a subsystem.

The externally installed application environment is a third, separate owner.
Released software is installed and removed by `uv tool`; application code and
versioned dependencies never live below `user_data_dir` or project `.ricky/`.
Upgrade coordinates uv using a descriptor-bound exact wheel and immutable
dependency-constraints artifact. Managed service and schedule definitions bind
the exact absolute console script from that tool environment and do not depend
on PATH, an arbitrary uv executable, or a source checkout.

Every stateful installed process holds the shared installation operation lock
for its lifetime and passes the bootstrap identity, clean-migration-state, and
data-generation compatibility gate before loading configuration or opening
durable state. Lifecycle mutation and recovery hold the bounded exclusive form.
Help, version, decommission, guarded purge, resume, and rollback remain
available through narrow paths when the ordinary gate is closed. Because the
gateway holds a shared lifetime lock, an upgrader verifies and stops the exact
owned launcher before exclusive acquisition, waits for it to drain, then
acquires exclusive and rechecks ownership and inactivity.

Software replacement preserves exclusion by passing the already-held lock file
descriptor only to the verified target executable. The child validates the
descriptor, operation journal, target version, launcher, pointer, and
installation identity and assumes the same lock without a close/reacquire gap.
Rollback retains the recovering coordinator through source software restoration
so older code need not interpret newer migration steps. An explicitly selected
installed launcher can be bound to an isolated released coordinator for upgrade
bootstrap or recovery; arbitrary executables and development checkouts cannot
use that path to replace installed software.
The complete manifest, lock, release, backup, rollback, and launcher contract
is in [installation.md](installation.md).

Profile-owned state uses its profile root. Installation-wide and multi-profile
stores may remain directly below `user_data_dir`, but derived records carry a
`ProfileScope` or `ProfileLabel` and every owning store enforces it on reads,
writes, lists, correlations, recovery, audit, and retention. Persistent-storage
tests use distinct `user_data_dir` and `project_data_dir` roots and assert which
root was touched.

Agent-usable protected values are distinct from infrastructure credentials. They use a
profile-local encrypted broker store, safe profile-qualified references, destination policy, and
purpose-built consumer operations. Infrastructure credentials remain configuration- or
subsystem-owned and are never automatically imported into that catalog.

The complete profile contract is in [profiles.md](profiles.md).

## Sessions, context, and events

`AgentSession` is the canonical serializable state for an agent conversation:
messages, model selection, profile scope, local task plan, ephemeral permission
grants, active skill or workflow invocation, text-artifact and private media
manifests, compaction checkpoints, and usage. Message history carries only
provider-neutral media references; raw media never enters session JSON.

Interactive chat may keep a session resident. Persistent surfaces fence and
revision session state through `SessionStore` and construct one bounded
`SessionRuntime` per turn. Runtime resources and permission grants are not
promoted into durable unattended authority.

Gateway foreground turns do not directly own browsers. Gateway browser work is
performed by an explicitly compiled background execution whose runtime owns the
browser for the complete execution attempt. Interactive CLI runtimes may own a
browser for the resident chat. Attached browser processes remain externally
owned even when Ricky owns their connection.

A gateway-owned ad hoc execution may park one prepared browser transaction for
an authenticated durable approval while retaining its browser, resource lease,
claim, and in-memory prepared effect. Parking suspends model and browser work;
only the fenced approval watcher remains active. The approval record binds one
exact live occurrence but never serializes the prepared effect. Runtime,
browser, lease, or process loss invalidates that occurrence, and recovery must
not reconstruct or dispatch it. Named and scheduled jobs expose only the
bounded read-oriented browser surface until they have a separately reviewed
protected-value and commit lifecycle.

Ordinary context sources—persona, accessible profile and resource catalogs,
memory indexes, active skill instructions, tool definitions, history, and the
pending input—enter agent requests through `agent.context`. System instructions and
current memory/skill instructions precede projected history;
unchanged instructions and history retain their order as the conversation grows.
The canonical request carries fresh runtime data (clock and gateway identity/activity)
separately from messages. Adapters render it after conversation content, never hoist
it into the system prefix, and do not treat it as a new user task. System instructions
retain authority; quoted runtime activity grants none. Context inspection and limits
account for this data. Each assembly refreshes the clock and current context sources;
cache reuse never freezes memory, skills, policy, or time. Runtime data is not added
to canonical session history or Claude Code's conversation replay digest.

Ordinary agent instructions consist of a common core and stable capability-specific
sections. Selection follows the runtime's eligible tool surface, including tools
available through schema loading, rather than only the currently advertised schemas.
Loading a tool therefore does not toggle its instruction section. Gateway delegation
guidance remains distinct from direct browser-operation guidance. Context inspection,
image admission, and compaction projections use the same selection as execution.
Instruction disclosure never grants tool access or changes permission checks.

Tool schema generation may reuse bounded, process-local immutable JSON for standard
Pydantic models whose schema inputs can be fully inspected. Keys reflect current
core schemas and model configuration, including nested models. Opaque custom hooks
and unsupported schema inputs use ordinary generation. Every consumer receives an
independent schema object; caching never retains tool instances, permission decisions,
credentials, or session resources. Tool metadata and contract digests still reflect
the current declarations.

Memory reads validate scoped note freshness across runtimes and retain cached bodies
only while file identity is unchanged. Recall applies exact profile, slug, type, and
tag filters before deterministic lexical ranking. Query-term coverage and field
relevance precede recency; no-match queries do not fall back to unrelated recent
notes. Ranking does not grant access or infer semantic equivalence.
Tool-batch interruption preserves completed
results and attached observations before repairing unresolved call occurrences;
repeated provider call IDs do not identify the same occurrence. Token-exhausted
responses retain partial evidence but do not establish turn or summary completion.

Provider session affinity uses the existing canonical session identity when supported:
OpenRouter transmits it as `session_id`; Claude Code retains its existing native
session mapping. Rebuilding a gateway runtime preserves the identity; a new session
gets a new identity. Affinity does not pin a provider endpoint, disable failover, or
alter model selection. Provider-specific cache controls remain adapter-owned.

CLI chat and gateway foreground use explicit, model-directed tool loading. A
compact catalog describes eligible tools without their argument schemas. Each
request advertises a small runtime-specific baseline, `load_tools`, and the
tools loaded during the current turn. The internal artifact reader retains its
existing availability rule once the session has artifacts. The model can request
several exact tool names together; the harness validates the complete selection before changing
the advertised set. Full native argument schemas appear on the next request,
not in a duplicated tool-result payload. A model response may invoke only
tools advertised in the request that produced it, including when that response
also requests loading.

Loading feedback distinguishes newly loaded schemas from tools already
available. Repeated loading cannot repair invalid arguments or change the
definition. The shared loop gives corrective guidance and bounds consecutive
loading-only rounds that expose no new callable tools, while preserving
incremental loading and ordinary tool execution. This recovery state is
turn-local, like the loaded selection.

Loaded schemas remain available for the complete user turn and are discarded
at its end, including failure or cancellation. Inspection at an idle prompt
reports the next turn's baseline and catalog. Loaded state is ephemeral and
does not enter session persistence; conversation history retains prior calls
and results independently. Catalog and schema ordering are deterministic.
Changing the advertised set can reduce provider cache reuse; fewer context
tokens do not by themselves prove lower cost or latency.

Loading changes advertisement, never authority. The eligible registry retains
the original tool instances, validation, permission, guardrail, and effect
wrappers. A gateway foreground catalog contains only directly eligible tools;
its separate delegation catalog cannot make background-only tools loadable.
Each runtime's baseline is intersected with its eligible registry. Skills may
suggest tools to load but do not activate schemas or grant access.

Background job agents retain their complete job- or contract-selected tool
sets and lifecycle controls from their first request. Workflow agent steps
retain their compiled read-only tool sets; deterministic workflow tool steps
do not depend on the ordinary chat's advertised selection. Tool loading is an
explicit runtime policy, not a global change to execution registries.

Lossless tool-result offloading uses session-owned artifact references. Semantic compaction replaces
only the active projection of a settled historical prefix; canonical history
and prior checkpoints remain evidence. A prefix may end within a user turn, but
never splits an assistant tool batch from its results and attached observations.
The retained suffix keeps its originating user request verbatim, including user
attachments; tool-produced image input is not a new user request. The newest
settled unit remains verbatim. The shared engine accepts optional context targets,
uses bounded, isolated, tool-free summary requests, and validates the complete
candidate projection before committing one checkpoint. Intermediate summaries
are not committed. Failure or cancellation preserves the previous projection;
completed summary usage is accumulated in the working session and lifecycle
events. Compaction cannot grant permissions, mutate
execution state, or replay effects. The session owner serializes compaction with
turn work; manual invocation requires an idle session. Automatic compaction checks
the complete upcoming ordinary agent request before provider dispatch, including
pending user input, current instructions and tools, and reserved output capacity.
It runs under the turn owner only at settled boundaries, including after a whole
tool batch completes. Configurable character and known token thresholds trigger
the shared engine with lower target budgets. The rebuilt request must fit all
hard limits before dispatch. A failed attempt does not repeat against the same
history and checkpoint within a turn; new runtime clock data does not justify a
retry. Failure may continue only if the request still fits; cancellation ends the
turn. Summary usage contributes to turn totals, and summary requests honor any
per-request completion cap. Context projection independently bounds
image count, bytes, pixels, and estimated image tokens. Explicit user uploads remain
in the active projection until clearing or compaction. A complete pending attachment
set and retained active uploads must fit the request; exceeding a ceiling is an
actionable rejection, never permission to silently omit uploads. Browser observations
use a bounded recent projection within the remaining budget. Compaction uses fixed
metadata-only omission markers and never materializes pixels.

Workflow model and agent steps do not inherit ordinary chat context. They
receive only declared inputs, a result schema, an optional named skill body,
and, for agent steps, the compiled read-only tool set.
Their complete canonical requests use the same character/token budget calculations,
including tool schemas and output reserve. Overflow is rejected before dispatch;
private-task diagnostics account for every admitted request and rejected attempt.

Typed `AgentEvent` values are runtime observations consumed by interfaces and
transcript writers. They are not an event list on `AgentSession`; each durable
surface explicitly owns the evidence it persists. The event union in
`agent.events` is authoritative.

## Tools, authority, and effects

Tool arguments are normalized and strictly validated before permission,
guardrail evaluation, effect identity, or execution. Tool metadata declares
risk, capability membership, effect kind, unattended eligibility, and any
required state guard. The complete declaration and testing contract is in
[tool-authoring.md](tool-authoring.md).

Interactive authority comes from ordered policy, explicit session grants, and the
operator-selected interactive chat send-it mode; a matching deny remains a
ceiling. Session grants are inspectable, revocable, and ephemeral. Background
authority comes from exact compiled execution contracts,
job policy, current capability policy, profile scope, budgets, and effect
coordination. Interactive grants are never copied into background work.

Interactive CLI chat alone may enable send-it with `--send-it` or `/send-it on`.
The mode automatically authorizes approval requests, including fresh-review tools,
workflow confirmation checkpoints, and one-use protected-value `confirm_new`
destination decisions. Ordered denials and deterministic validation, scope,
destination, disclosure, secret handling, and effect/replay checks remain binding.
Selection and information-entry prompts remain interactive. The mode lives only
in the resident runtime, is visibly indicated, and is neither configuration nor
serializable session authority. `/send-it off`, `/clear`, and exit end it; no
background or other interface inherits it. Automatic decisions must identify
send-it as their source rather than claim a fresh human response.

Every external-effect tool provides a deterministic `EffectIdentity` before
dispatch and returns an `EffectReceipt`. When identity depends on mutable input,
a prepared-effect boundary freezes the exact payload used for review,
reservation, identity, and dispatch. Unattended runners reserve durable effect
identity and budget before calling the provider.

The foreground agent permission path also prepares external effects exactly
once after static denial and argument validation but before interactive review.
The permission preview may use the prepared object's safe summary, and dispatch
must receive that same immutable object. Prepared bytes are never persisted in
events or session state and are dropped on denial or cancellation.

A background browser commit uses a distinct durable approval boundary. The
capability-owned tool prepares once, the execution durably records a safe
digest and live binding, and the same owner waits without reserving or
dispatching the effect. A matching source-bound approval wakes that owner,
which rechecks the contract, authority, policy, claim, page, origin,
destination, target, envelope, and protected-source facts before reserving and
dispatching the same prepared object. Denial, expiry, cancellation, or any
binding loss proves `not_performed`; loss after reservation or possible
dispatch remains `in_doubt`. A durable approval cannot authorize a replacement
browser occurrence.

Retry follows evidence:

- `performed` is an absolute no-replay boundary.
- `in_doubt`, an ambiguous response, or interruption after possible dispatch is
  never retried automatically.
- `not_performed` is retryable only when the owning compiled contract explicitly
  defines safe replay and a stable idempotency key.
- Provider adapters retry only classified transient failures before any stream
  output becomes observable.

Cancellation is a state transition, not only task interruption. Owners cancel
and join child work and leave stores or protocols valid. Lost leases cancel and
await the owned operation. Persistent work becomes `cancelled` only when
durable evidence shows nothing observable; otherwise it becomes `uncertain` or
`in_doubt`.

## Durable automation and messaging

- A session task plan is model-maintained working state. A durable task is a
  separately stored, profile-owned responsibility with lifecycle, activity,
  leases, and artifacts. Neither is workflow state.
- A workflow owns its typed graph, step records, effect journal, checkpoint,
  and resume rules. A job may invoke one workflow but retains the outer launch,
  schedule, budget, standing-authority, overlap, lineage, and notification
  envelope. See [workflows.md](workflows.md).
- A schedule is desired trigger state for a named job. Refreshing validation
  evidence does not widen its approved authority envelope.
- An execution request is a fenced attempt under an immutable contract, not a
  second task system. Delegated authority can narrow the runnable contract but
  cannot add tools or profiles.
- A gateway background admission is held until its originating foreground turn
  has durably committed and its acknowledgement has confirmed transport delivery.
  Successful admission returns a typed handoff outcome: the agent finishes the
  dispatched tool batch, commits a canonical acknowledgement, and ends the turn
  without another model request. Clarification and approval remain separate
  pre-admission states. Scheduled and CLI admissions have no gateway delivery gate.
- The gateway reconciles handoff dependencies using session, notification, and
  messaging evidence through their public APIs. The execution store owns the
  atomic transition from held to runnable work. Transport adapters only record
  delivery; they never release executions. The committed source turn must name
  the exact accepted execution and its canonical acknowledgement. Neither a
  linked request nor an arbitrary final assistant message proves handoff.
  Every acknowledgement part must have a durable transport receipt under the
  current outbox fence. Pending, partial, failed, or ambiguous
  acknowledgement delivery cannot release work. Recovery repairs committed
  handoffs without replaying the model, and cancellation or expiry prevents a
  delayed acknowledgement from starting stale work. Gateway acknowledgement
  holds expire after one hour by default, configurable up to 24 hours. This
  deadline is separate from a work contract's deadline. Session turn retention
  preserves committed handoff evidence for 24 hours beyond ordinary count
  limits; exact source-turn lookup remains available after later turns. After
  that window, normal count pruning applies. Missing evidence never permits a
  late release. Session schema 2 stores this evidence; execution schema 9
  stores acknowledgement dependencies. Explicit owner migrations preserve
  legacy rows without inventing handoffs or holding already admitted work.
- The foreground turn owns the handoff acknowledgement; the execution owns its
  terminal result notification. Routine messages omit internal execution/task
  identifiers, which remain available through status and diagnostics. Later user
  status requests remain supported. Execution success records task progress but
  does not independently prove durable-task closure criteria were satisfied.
- Ordinary job agents receive a run-local `report_task_outcome` tool independent of
  their external capability grant. It records a bounded, explicit model assessment
  (`completed`, `blocked`, or `uncertain`) and observed evidence, without granting
  external access or performing an effect. Any subsequent tool request invalidates
  the report. Every agent job, including named, scheduled, ad hoc, read-only, and
  dry-run work, requires a current report; a missing report is uncertain. Runtime
  failures, unresolved external receipts, and incomplete recurring-source accounting take
  precedence over a claimed completed task. Blocked reports map to failed executions;
  uncertain reports remain uncertain. Reports are audited through ordinary tool
  transcripts and terminal run records and remain model assessments, not merchant
  receipts. Workflows retain their existing checkpoint-owned terminal outcomes.
- Linked task context is explicitly a historical snapshot at dispatch. Later
  task reads and mutation results supersede its mutable state; the contract's
  pinned task revision continues to identify the authorization boundary. A
  snapshot omits lease credentials and never asserts current lease ownership.
- A gateway-owned execution can enter a fenced
  `awaiting_transaction_approval` state while its worker remains alive. The
  store owns the approval occurrence, TTL, wakeup, invalidation, and safe
  evidence; the runtime owns all live browser and prepared-effect state. A
  process restart invalidates, rather than resumes, that state.
- Notification producers submit immutable requests to logical routes. The
  notification store owns deduplication and the durable outbox; transport
  adapters own platform wire conversion and receipts, not producer policy.
- `ricky.messaging` owns the durable inbox, transport cursors and leases, exact
  outbound parts, and delivery orchestration. Concrete adapters cannot invoke
  providers, tools, jobs, executions, or the agent loop.
- Authenticated inbound image sets are snapshotted before their transport cursor
  commits. Messaging owns durable album collection and ordering; an invalid member
  rejects the complete logical message. Persistent session turns admit copies under
  their own media ownership, so inbox pruning cannot invalidate conversation context.
  Archived-conversation retention invokes the session owner's media cleanup.
- The gateway coordinates persistent conversations and bounded foreground
  turns. It also composes recovery, health, audit, and retention through each
  subsystem's public API. The external supervisor restarts the process; Ricky's
  stores determine safe recovery.
  Independent conversation and execution workers refill released capacity without
  waiting for the slowest member of a batch. Foreground turns remain FIFO within
  each conversation. Child failure and shutdown cancel and join owned siblings.

## Changing the architecture

Do not append a historical decision log. Before changing a cross-cutting
boundary, obtain maintainer approval, then update this current contract and any
applicable subsystem design. Keep rationale only when it helps a future agent
preserve or deliberately revise an invariant. Git remains the source for
superseded designs and implementation history.
