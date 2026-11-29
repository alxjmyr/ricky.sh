# Unverified harness improvement proposals

These remaining proposals require measurements or behavioral evaluation before
implementation. They are outside the verified-defect repair scope. Resolved
findings are represented by the current designs, documentation, code, and
regression coverage mapped in `tests/README.md`.

## O4 Checkpoint serialization cost

[Workflow saving](/home/alex/Developer/ricky.sh/src/ricky/workflows/run_store.py:54) also deep-copies and serializes the full run at each checkpoint, including preallocated foreach state. Aggregate bytes can grow quadratically with collection size. Instrument count/bytes/time before coalescing adjacent pure scheduling transitions. Preserve every pre-dispatch, receipt, and cancellation checkpoint; incremental journal redesign should follow evidence and approval.

### O5 Evaluate capability-specific instruction quality

Evaluate the current capability-based browser/protected-value instruction selection
on non-browser and browser tasks for success, inappropriate handoffs, total tokens,
provider cache behavior, and latency. Deterministic disclosure and provider-payload
tests establish which instructions are sent, not model task success or billed savings.
Other instruction groups need evidence of irrelevant guidance before further splitting.

### O6 Semantic retrieval and catalog relevance

Evaluate misses where the query and relevant memory share no useful keywords,
such as “airfare” versus “flights.” Compare the current ranked lexical search
against semantic or hybrid retrieval using labeled paraphrases, irrelevant-note
negatives, exact identifiers, and profile-isolation cases. Measure recall and
answer correctness before adding an embedding service or production dependency.

Partial lexical matching also needs relevance evaluation. In the synthetic
adversarial set, “what is it for quantum invoice?” retrieves a packing note through
the shared word “it.” Retaining that ambiguous term protects queries such as
“IT support,” but can admit incidental matches. The current scorer deliberately
does not infer which meaning was intended. Evaluate coverage thresholds, corpus
rarity weighting, or semantic retrieval on broader labels before changing that tradeoff.

The bounded type/slug-sorted context catalog can omit later entries. Evaluate
whether query-aware catalog selection improves discovery without making prompt
prefixes unstable or hiding exact note identities. Large memory collections also
need retrieval latency measurements before adopting a cached or persistent index.

### O7 Measure tool loading tradeoffs and remaining startup cost

Profile remaining startup and assembly costs after bounded schema reuse before
adding registry, parsed-bundle, or workflow caches. Keep owned clients session-scoped
and keep policy, memory, credentials, and time fresh. A warm immutable catalog must
not freeze eligibility or reuse a live runtime across incompatible scopes.

Turn-local schema loading adds model rounds on followups that need nonbaseline tools. Compare current loading, full exposure, and a bounded selection prototype using success, total tokens, cache usage, and latency. Sticky loading would revise an explicit architecture contract; it is an experiment proposal, not an approved implementation.

### O8 Task-specific completion checks and research experiments

A required model assessment is not independent proof that a user goal was met.
Evaluate task-specific observable postconditions for research, documents, and
other work, keeping execution termination, effect receipts, and goal completion
distinct. Measure false-success rates and the additional model rounds needed;
existing runtime, effect, and recurring-input checks remain authoritative.

Existing isolated read-only workflow agent steps can also support experiments
with parallel research and structured evidence handback. Test whether they
improve complex-task completion before introducing another agent hierarchy.

### O9 Simplify specific ownership and type boundaries

The strongest maintainability problems are inconsistent lifecycle semantics and concentrated ownership. Module length is supporting evidence: BrowserService is 5,004 lines, JobRunner 2,600, gateway conversations 1,858, and workflow execution 1,701. Concrete seams are more useful than a global size rule:

- [BrowserHoldController](/home/alex/Developer/ricky.sh/src/ricky/browser/hold_service.py:38) accesses 12 private service members and manipulates locks, budgets, and snapshot state. Keep page authorization/preflight/invalidation under one action owner; give hold lifetime logic a narrow prepared-operation interface.
- [JobRunner](/home/alex/Developer/ricky.sh/src/ricky/jobs/runner.py:445) combines runtime construction, browser setup, input gathering, outcome settlement, cancellation, and reporting. Extract cohesive browser lifecycle, recurring-input, and terminal-settlement owners with typed contracts.
- Completion-reason handling, occurrence-aware batch settlement, repeated-cancellation joining, and request accounting have divergent implementations. Consolidate these small semantics while preserving distinct authority and context surfaces.
- [Canonical LLM types](/home/alex/Developer/ricky.sh/src/ricky/llm/types.py:15) and [ToolResult](/home/alex/Developer/ricky.sh/src/ricky/tools/base.py:105) do not consistently enforce the strict/unknown-field policy required by the architecture. The review did not establish an exploit. Audit serialized boundaries and add negative round-trip cases before tightening compatibility-sensitive models.
- Composition uses broad `Any` factories and wrappers copy metadata in several owners. Prefer narrow protocols or typed immutable metadata where they catch a concrete omission. Extend existing import-direction tests for approved provider/tool ownership rules.

Do these alongside the relevant fixes. Do not merge subsystem stores, effects, and recovery into a universal runner merely because code looks similar. Cross-cutting boundary revisions require approval.

