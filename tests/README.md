# Test ownership and local execution

Harness defect regressions stay at their owners: `test_agent_loop.py` covers
partially completed tool batches, repeated call IDs, and truncated responses;
`test_context_compaction.py` rejects truncated summaries;
`test_tool_result_offloading.py` joins repeated cancellation before artifact cleanup;
`test_workflows_model_task.py` checks complete private-request budgets and metrics,
missing terminal events without read replay, and private-tool cleanup under
repeated cancellation.
`test_memory_store.py` covers peer/manual note changes without reparsing unchanged
bodies and preserves index failures until successful publication.
`test_sessions_store.py` bounds full-history deserialization for metadata
queries. `test_gateway_service.py` checks joined sibling failure and independent
slot refill, while `test_messaging_store.py` owns backlog selection across conversations.
`test_workflows_effects.py` and `test_workflows_store.py` cover lifetime execution
ownership, stale resumes, and cross-process exclusion. `test_durable_tasks_review.py`
owns concurrent deduplication and joined publication under repeated cancellation.
`test_jobs_recurring.py` covers task-pool selection beyond cooldown prefixes.
`test_email_triage_workflow.py` checks one processing pass per thread, durable
parking before marking messages read, and compact reporting; `test_gmail_tools.py`
retains message-effect receipt and newly arrived mail assertions.
`test_file_tool_bounds.py` covers scan completeness, bounded subprocess work,
untrusted working-directory imports, and cancellation. `test_shell_lifecycle.py`
owns bounded output capture and joined process-group cleanup. Integration tool
suites cover body ranges, continuation cursors, and joined Gmail fan-out failures.
The existing installed-wheel smoke in `test_upgrade_release_drill.py` checks the
standalone file worker from the installed package, without another release fixture.
`test_job_outcome.py` requires evidence reports for named, scheduled, ad hoc, and
dry-run agent jobs and retains uncertain/blocked outcome precedence. Success
fixtures explicitly emit reports through `job_outcome_support.py`; scripted
providers do not synthesize reports for missing evidence.
`test_memory_search.py` owns labeled synthetic retrieval cases, query coverage,
metadata weighting, whole-word Unicode handling, exact filters, and stable ties.
These acceptance cases do not establish production task-completion improvements
or semantic retrieval quality.

See [the development guide](../docs/development.md#run-tests-locally) for local
commands. `uv run pytest` includes every lane. The core lane excludes only real
Chrome and released-installation drills; it retains real stores, transactions,
leases, recovery, provider adapters with fake transports, and tool policies.
The browser boundary file has one `xdist_group` to avoid running several large
DOMs and process-failure drills simultaneously. Other tests use small scheduling
batches, including the independent release recovery scenarios.

Chat send-it coverage stays in process: `test_chat_permissions.py` checks responder
isolation and workflow approval provenance; `test_fresh_review_permissions.py` keeps
the normal and automatic tool-review paths under the same preparation and denial
contract. `test_chat_send_it_integration.py` covers chat composition, browser commit
revalidation, and protected-value destination policy using the real service owners.
CLI command, prompt, and per-turn context coverage lives in the existing chat and
CLI test files. The real-browser and unattended suites retain their boundary coverage.

## Keep expensive coverage at its boundary

Use compact HTML for gateway journeys. The large checkout DOM belongs to
`test_real_chrome_modal_amount_preparation_and_final_transaction`, which explicitly
requests 180 background sections. That test still checks modal scoping, numeric
editing, financial preparation, bounded tool output, and exactly one submission.
It starts with the modal open; the gateway checkout separately checks the opening
click, amount editing, and commit through three performed effect receipts.
The modal boundary also exercises intermediate HTML submit controls inside the payment form,
verifies that they do not submit payment, and retains the final prepared transaction assertion.
Service and tool tests cover advisory consequence/payment hints without removing protected-field,
fresh-target, exact commit preparation, or destination checks. Execution-guard tests separately
prove that ordinary verification and intermediate actions remain unavailable in read-only scope.
The other real-browser tests retain navigation interception, redaction, process
loss, persistent profiles, and CDP ownership coverage.
The navigation/snapshot journey also checks `navigator.webdriver` in real Chrome
to guard the owned-launch automation-indicator default without another browser fixture.

`test_real_chrome_classifies_and_fills_protected_field_without_commit` also covers
vault-backed entry into unclassified username, card-number, and rich-text controls,
semantic redaction, screenshot masking, and separate submission. Broker and service
tests own unclassified-field destination checks, policy revocation, target changes,
and cancellation without replay. Agent context tests cover contextual catalog-first
guidance; they do not claim deterministic model selection.

`test_real_chrome_visual_scan_skips_offscreen_controls` owns the large offscreen
visual-candidate fixture. It checks bounded per-element geometry calls, retained
visible and partially clipped controls, and candidate-limit reporting. Existing
visual-mask and coordinate-freshness coverage owns frame geometry, protected
controls, and stale-image rejection.
`test_playwright_backend_snapshot.py` checks bounded concurrent visual inspection,
DOM-ordered results, candidate truncation, and joined cleanup on cancellation or
inspection failure without launching Chrome.
Semantic enrichment checks at most eight concurrent descriptor reads, unchanged
ARIA/ref order, atomic publication, and joined cleanup after failure or repeated
cancellation. Native handles are disposed before the snapshot deadline returns.
It also covers pinned-element disposal, reordered-locator rejection, and a
single fully masked recapture when a frame detaches. Real-browser mask and
freshness tests exercise the native element-handle observation path.

`test_browser_holds.py` owns independent deadlines and joined release cancellation.
The hold cases in `test_browser_actions_service.py` cover attempt ceilings, rejected controls,
observation failure, release while observation is blocked, and rejection of coordinates from
hold observations that finish after release. `test_browser_unattended.py`
checks separate verification budgets with common effect receipts; `test_browser_guardrails.py`
checks capability scope and legacy budget serialization. `test_browser_hold_job.py` runs a
named read-oriented worker through start, observation, release, cleanup, and durable accounting
with no ordinary mutation budget.
Post-release worker coverage also checks that background briefing permits the
separately exposed verification tools and that a released hold is followed by a
new visual observation. `test_browser_tools.py` checks distinct holding,
released, and uncertain-release guidance without treating input receipts as
verification verdicts. The real Chrome hold journey owns
native input, resized visual references, iframe targeting, animated observations while held,
feedback-driven release, and verified continuation. Agent-loop tests check cleanup before
turn completion and after interrupted model work.

`test_real_chrome_verifies_checkbox_and_visual_control_with_ordinary_interaction` covers
checkbox verification and a CAPTCHA canvas through ordinary interaction, with fresh outcome
observations and retained passkey/SSO coordinate restrictions. These actions use ordinary
interaction authority; the hold-only exception for read-oriented jobs remains separate.

These focused tests replace repeated full-checkout scenarios:

| Guarantee | Coverage owner |
|---|---|
| Duplicate replies cannot consume a challenge twice | `test_execution_challenge_replies.py` checks delivered receipts, wrong senders, duplicates, expiry, and restart; `test_browser_challenges.py` also races two replies |
| User waiting can exceed the active-work budget without resetting cumulative wait capacity | `test_browser_challenge_wait.py` advances only the budget owner's clock, coordinates live tasks with events, and retains a real-timer expiry test |
| Unavailable email or a message without an identifiable code requires a manual response | `test_browser_challenge_fallback.py` uses the real service, resolver, challenge store, and claim store; it checks the assistance reason, exact live binding, no premature dispatch, no email claim, and cancellation |
| A reply is followed by fresh approval and one purchase | `test_gateway_challenge_checkout.py` retains the complete real-browser journey and checks that the challenge pauses the exact budget observed by the job runner |
| Pending verification is not proof of purchase | The checkout worker first observes pending state; the fixture then permits settlement, or stays pending for bounded observations and an uncertain outcome |

The gateway Chrome matrix also retains cancellation, revoked authority, automatic
email, model interpretation, a separate final purchase action, and explicit site
rejection. Do not remove a browser-specific assertion merely because an in-process
fake has a similarly named test.

## Share setup, not mutable state

CLI tests use plain output and a fixed 80-column, 25-line terminal through the
shared fixture so wrapping does not depend on the developer's terminal or CI.
Rendering tests can pass explicit console dimensions or override the environment
when terminal geometry is part of the behavior under test.

Compaction lease tests advance only the session store's clock and keep provider
work blocked until renewals are observed. They retain the real heartbeat and
fenced database commit, including renewal during commit, without requiring a
loaded host to renew within a one-second wall-clock lease. The owned-operation
success test waits for a renewal event. The challenge active-work expiry test
retains its real timer against an explicitly blocked task, so delayed scheduling
cannot turn expiry into successful task completion. Owned tasks are cancelled
and joined if a bounded wait fails.

`test_claude_code.py::test_timeout_kills_subprocess` retains a real inactivity
timer and verifies termination through the actual spawned process. It does not
depend on child-side invocation logging completing before the timeout.
The gateway conversation concurrency case starts its second conversation while
the first provider is confirmed live and blocked, preserving the overlap check
without racing two cold runtime constructions. It cancels and joins owned tasks
if either bounded startup wait fails.

`test_context_compaction.py` owns settled intra-turn boundaries, preserved user
requests and attachments, bounded summary inputs, budget targets, repeated
checkpoint continuation, and atomic failure/cancellation. Its scripted browser
tool transcripts check projection and absence of tool replay without launching
Chrome. Provider and session-service tests retain native-session rotation and
durable fenced commit coverage; these are not replaced by projection tests.

`test_auto_compaction.py` owns pre-request trigger thresholds, full-request budget
accounting, continuation after settled tool batches, failure suppression,
cancellation, and summary usage. These use the real loop and shared compactor
with scripted providers; browser execution and persistent-store guarantees remain
in their existing boundary suites. The browser login fixture handles isolated
summary requests separately from scripted login steps, preserving credential,
verification, and final account-observation assertions under automatic compaction.

The workflow job timeout case waits for the provider's start event before arming
the runner's real 50 ms timer. It retains budget-expiry, persisted interruption,
and provider-cancellation assertions without requiring workflow checkpoint setup
to finish within that timer. Only the runner's test-local asyncio binding changes.

Conversation, checkout, and challenge builders live in their `*_support.py`
modules. New tests should not import helpers from test modules. Keep assertions
about the behavior under test in the test itself; support providers may assert
their scripted protocol preconditions.

Ordinary tests share an empty bundled catalog. Tests that author bundles request
the isolated `bundled_root` fixture. Home directories, user data, and the crontab
guard remain isolated for every test.

Release fixtures share one per-invocation uv cache and immutable wheels under a
cross-worker build lock. Completion uses the unmodified candidate; resume and
rollback use a separate wheel with a one-shot fault tied to each installation's
own marker. All installation and database state remains per-test. No build cache
survives into a later test invocation, so working-tree edits cannot reuse stale
candidate code.

Workflow design visualization uses `test_workflow_visualization.py` for prompt and
binding fidelity, fresh-source reads, profile/export isolation, tool contracts, and
CLI compatibility. `workflow_visualization_support.py` provides one small shared
design fixture. `test_workflow_visualization_browser.py` owns the real Chrome boundary
for offline document loading, text safety, theme persistence, loop expansion from
cards and the inspector, keyboard controls, prompt filtering with search, edge
inspection, zoom, and mobile layout. Extra parsing and policy cases belong in
the focused inspector tests rather than additional Chrome journeys.

`test_shell_lifecycle.py` owns real subprocess checks for desktop visualization
handoff through captured shell output, and cancellation/timeout after a shell
leaves a child holding its pipes. These tests use controlled local child processes;
Chrome rendering remains in `test_workflow_visualization_browser.py`.

`test_automation_store_resources.py` and `test_conversation_store_connections.py`
check connection lifetime and repeated cancellation at durable-store worker
boundaries. Connections are retained through closure assertions so garbage
collection cannot mask a leak. Controlled worker events verify that cancellation
returns only after the worker settles; these cases do not need real browser or
release environments. Workflow checkpoint, batch publication, schedule mutation,
and session media tests separately inspect the resulting files and durable state.

The headed Chrome setup tests close windows through an isolated Xvfb display.
`test_window_close_probe_handles_only_vanished_window_errors` deliberately destroys
a window after enumeration to verify the native close helper tolerates `BadWindow`
without allowing Xlib to terminate pytest. It also injects `BadAtom` to prove that
unexpected protocol errors still fail. The setup journeys retain normal Chrome
exit, flushed login state, and browser-resource lease assertions.

`test_prompt_cache_context.py` checks provider-wire prefix stability as time, activity,
and history change, plus live memory/skill/persona/approval updates and Claude Code
resume deltas. Adapter image tests cover the runtime suffix with materialized media.
Gateway conversation tests verify stable instructions and session affinity across
runtime reconstruction while the inbound identity remains fresh. These are payload
checks; they do not measure provider cache hits or model quality.
`test_agent_prompts.py` covers browser/protected-value instruction selection and
accounting from eligible capabilities without advertising additional tools.
`test_tool_loading.py` retains these instructions across schema loading and turn
reset; provider-wire and gateway runtime tests preserve stable prefixes and
delegation guidance without implying direct browser authority.
`test_tool_schema_cache.py` checks bounded schema reuse, nested mutation isolation,
live model/configuration invalidation, custom-hook fallback, and preservation of
tool instances, profile-specific permission arguments, and contract digests.
Runtime and provider tests continue to own lifecycle and wire-format coverage.

`test_tool_loading.py` owns batched schema loading, same-response rejection,
argument and permission enforcement, cancellation, concurrent session isolation,
result bounds, and deferred artifact-reader availability. It also covers redundant
loading feedback and bounded loading-only recovery in both loading profiles,
including name reordering, batched calls, incremental loading, and turn reset.
`test_tool_loading_runtime.py`
checks actual chat and reconstructed gateway composition, eligible catalog scope,
native tool execution, and turn-boundary reset. Provider-wire coverage in
`test_prompt_cache_context.py` verifies that loaded nested schemas remain intact
and the discovery catalog stays stable. Background and workflow suites retain
their existing explicit tool-set and effect-boundary assertions; they do not use
chat schema loading.
