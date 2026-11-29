# Track durable tasks

A durable task is a persistent statement of responsibility for an outcome. Use one when work must
survive the chat that discovered it or must pass between you and Ricky. Memory stores knowledge;
temporary chat tasks store model working state; workflow runs store execution of one graph.

## Choose an execution mode

| Mode | Responsibility |
|---|---|
| `agent` | Ricky owns progress and can autonomously claim and advance the task. |
| `joint` | You and Ricky share progress and can hand the next action back and forth. |
| `user` | You own progress. Ricky updates the record on your direct instruction. |

The default is `user`.

An `agent` task does not start a background process by itself. Ask a running Ricky
session to advance it, select it through a job's task source, or delegate an execution
through the gateway. See [Jobs and schedules](jobs-and-schedules.md) and
[Messaging and the gateway](messaging-and-gateway.md).

For gateway-delegated work, Ricky requests task read and mutation capabilities
alongside the capabilities needed for the work. The background agent checks the
closure criteria and records completion before its final report. If it needs
your input, it records a waiting state and a specific question; other unresolved
obstacles should be recorded as blockers. These instructions guide the agent;
execution success alone does not automatically close a durable task. If task
tools are unavailable or an update fails, the report should say closure was not
recorded.

## Create a task

```bash
ricky task create \
  --title "Review renewal proposal" \
  --objective "Decide whether to accept the Northwind renewal proposal" \
  --closure-criteria "The proposal is accepted, rejected, or returned with changes" \
  --mode joint \
  --profile work \
  --tag customer:northwind \
  --tag review
```

The command returns an opaque task ID such as `task_...`. You can also ask Ricky to create or park
work during chat.

## List and inspect tasks

Commands use the configured default profile unless you pass `--profile`:

```bash
ricky task list
ricky task list --profile work
ricky task list --profile personal --include-closed

ricky task show TASK_ID --profile work
ricky task activity TASK_ID --profile work
ricky task artifacts TASK_ID --profile work
```

These commands do not construct a model provider. In a multi-profile chat or gateway route, Ricky
can aggregate tasks across every accessible profile and labels each result with its owner.

## Update tags and lifecycle

Tags are exact, lowercase coordination keys:

```bash
ricky task tag TASK_ID \
  --profile work \
  --add queue:weekly-review \
  --remove review

ricky task complete TASK_ID \
  --profile work \
  --summary "Accepted the revised proposal after legal review."

ricky task cancel TASK_ID \
  --profile work \
  --reason "The vendor withdrew the proposal."

ricky task reopen TASK_ID \
  --profile work \
  --reason "The vendor submitted a new revision."
```

Cancellation keeps the task and append-only history. Ricky does not provide a task-delete command.

## Understand coordination and artifacts

Ricky uses expiring, fenced leases so only one session can mutate a task at a time. Readers can
inspect it concurrently. If a process stops, lease expiry lets a later session recover without
trusting a stale writer.

A successful claim advances the task revision and gives that session a lease for
progress and completion. The initial task snapshot in a background execution is
historical; subsequent task reads and updates provide newer state. A revision
conflict reports the current revision and guidance for recovering without
overriding another session's lease. If an unattended agent repeats the same claim
against unchanged conflicting state, Ricky supplies a recovery reminder after
two failing response rounds and stops the turn after three. This limit does not
retry external actions or mark the task completed.

Each profile has a separate task store and confined artifact workspace under
`<user_data_dir>/profiles/<name>/tasks/`. Always supply the owning profile for an exact CLI task
operation. Tools may access a task only when its profile is in the issued session scope.

Ask Ricky to save supporting text with `write_task_artifact` or make an exact edit
with `edit_task_artifact`. Artifact writes require a current task lease and the task's
ownership policy. `list_task_artifacts` returns logical references; `read_task_artifact`
reads bounded text without a lease. Use those references for attachments or background
browser uploads, rather than constructing a path inside the task store.

For a handoff, ask Ricky to record progress and the next action, then mark the task as
waiting on the user, agent, an external response, or a time. A blocked task should name
the blocker. `park_for_review` saves a review task with supporting artifacts and releases
its lease so another session can pick it up.
Concurrent parking requests with the same subject key share one open task within
the selected profile. The same key in another profile is independent. Cancelling
an in-progress publication waits for its local writes and lease release to settle.
