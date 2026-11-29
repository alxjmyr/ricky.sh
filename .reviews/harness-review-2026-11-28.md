# Unverified harness improvement proposals

These remaining proposals require measurements or behavioral evaluation before
implementation. They are outside the verified-defect repair scope. Resolved
findings are represented by the current designs, documentation, code, and
regression coverage mapped in `tests/README.md`.

## O4 Checkpoint serialization cost

[Workflow saving](/home/alex/Developer/ricky.sh/src/ricky/workflows/run_store.py:54) also deep-copies and serializes the full run at each checkpoint, including preallocated foreach state. Aggregate bytes can grow quadratically with collection size. Instrument count/bytes/time before coalescing adjacent pure scheduling transitions. Preserve every pre-dispatch, receipt, and cancellation checkpoint; incremental journal redesign should follow evidence and approval.

### O5 Make instructions proportional to eligible capabilities

The fixed system template measured **8,332 characters**, including **2,815 characters of unconditional browser/protected-value guidance**. [Assembly](/home/alex/Developer/ricky.sh/src/ricky/agent/context.py:364) includes it even when direct browser tools are absent.

Experiment with stable capability-specific sections while retaining general authority, evidence, and delegation guidance where needed. Compare non-browser and browser tasks for success, inappropriate handoffs, tokens, cache behavior, and latency. Removing one third of template characters does not establish one third lower total cost; catalogs, history, schemas, and cache reuse also matter.

### O6 Improve memory relevance after fixing freshness

[Memory search](/home/alex/Developer/ricky.sh/src/ricky/memory/store.py:176) matches the entire query as a substring and ranks by update time. Multiword reordering can miss relevant notes, and a bounded type/slug-sorted catalog can systematically omit later entries.

Start with tokenized lexical retrieval, weighting title/summary/tags, bounded excerpts, scope, and provenance. Evaluate recall@k and downstream answer correctness on labeled tasks before adding an embedding service or another production dependency. This is a retrieval proposal; changing query semantics needs compatibility review.

### O7 Cache immutable metadata and measure tool loading tradeoffs

[ToolLoadingState.registry](/home/alex/Developer/ricky.sh/src/ricky/agent/tool_loading.py:77) repeatedly constructs registries; [specs](/home/alex/Developer/ricky.sh/src/ricky/tools/registry.py:143) regenerates Pydantic schemas. [Runtime construction](/home/alex/Developer/ricky.sh/src/ricky/runtime/composition.py:251) eagerly builds integration clients, discovers resources, compiles workflows, and validates inventories; gateway later derives a reduced surface.

Measure startup/assembly phases and cache immutable schema or parsed-bundle data by content identity. Keep owned clients session-scoped and keep policy, memory, credentials, and time fresh. A warm immutable catalog must not freeze eligibility or reuse a live runtime across incompatible scopes.

Turn-local schema loading adds model rounds on followups that need nonbaseline tools. Compare current loading, full exposure, and a bounded selection prototype using success, total tokens, cache usage, and latency. Sticky loading would revise an explicit architecture contract; it is an experiment proposal, not an approved implementation.

### O8 Require evidence of task completion beyond clean termination

[Job outcome classification](/home/alex/Developer/ricky.sh/src/ricky/jobs/outcome.py:93) returns success when a report is absent and not required. The [runner](/home/alex/Developer/ricky.sh/src/ricky/jobs/runner.py:1302) requires the report only for browser transaction-capable jobs. An ordinary agent job can therefore end in blocked/incomplete prose and still mechanically succeed if it never reports its outcome. This follows the current contract and is a proposed improvement, not a contract violation.

Define a uniform completion contract for unattended work: current explicit assessment plus observable task-specific postconditions where possible. Keep run termination, external-effect receipt, and user-goal completion separate. A model assessment alone is not verification. Measure false-success rate and extra rounds on blocked, no-op, research, and document tasks. This requires architecture approval.

Existing isolated read-only workflow agent steps can also support experiments with parallel research and structured evidence handback. Test whether they improve complex-task completion before introducing another general-purpose agent hierarchy.

### O9 Simplify specific ownership and type boundaries

The strongest maintainability problems are inconsistent lifecycle semantics and concentrated ownership. Module length is supporting evidence: BrowserService is 5,004 lines, JobRunner 2,600, gateway conversations 1,858, and workflow execution 1,701. Concrete seams are more useful than a global size rule:

- [BrowserHoldController](/home/alex/Developer/ricky.sh/src/ricky/browser/hold_service.py:38) accesses 12 private service members and manipulates locks, budgets, and snapshot state. Keep page authorization/preflight/invalidation under one action owner; give hold lifetime logic a narrow prepared-operation interface.
- [JobRunner](/home/alex/Developer/ricky.sh/src/ricky/jobs/runner.py:445) combines runtime construction, browser setup, input gathering, outcome settlement, cancellation, and reporting. Extract cohesive browser lifecycle, recurring-input, and terminal-settlement owners with typed contracts.
- Completion-reason handling, occurrence-aware batch settlement, repeated-cancellation joining, and request accounting have divergent implementations. Consolidate these small semantics while preserving distinct authority and context surfaces.
- [Canonical LLM types](/home/alex/Developer/ricky.sh/src/ricky/llm/types.py:15) and [ToolResult](/home/alex/Developer/ricky.sh/src/ricky/tools/base.py:105) do not consistently enforce the strict/unknown-field policy required by the architecture. The review did not establish an exploit. Audit serialized boundaries and add negative round-trip cases before tightening compatibility-sensitive models.
- Composition uses broad `Any` factories and wrappers copy metadata in several owners. Prefer narrow protocols or typed immutable metadata where they catch a concrete omission. Extend existing import-direction tests for approved provider/tool ownership rules.

Do these alongside the relevant fixes. Do not merge subsystem stores, effects, and recovery into a universal runner merely because code looks similar. Cross-cutting boundary revisions require approval.

