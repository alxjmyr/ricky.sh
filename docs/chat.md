# Chat with Ricky

Use chat for interactive work that needs files, shell commands, integrations, memory, skills, or
workflows.

## Start a chat

```bash
ricky chat
```

Override the configured model for this chat when needed:

```bash
ricky chat --provider anthropic --model claude-sonnet-5
```

Choose a primary profile and optional additional readable profiles when needed:

```bash
ricky chat --profile work --access-profile personal
```

The profile scope, provider, and model are pinned when the chat starts. You cannot switch them
without starting a new chat. See [Profiles](profiles.md).

## Give Ricky an effective request

State the outcome, the relevant location or system, and important constraints. For example:

```text
Review the Python files under src/ricky/memory. Explain how profile access is enforced. Do not
change any files.
```

For changes, include a success condition:

```text
Add a concise usage example to README.md. Preserve the existing structure and verify that every
documented command exists.
```

Ricky can plan complex work with its session task list. This task list is temporary working state;
it is not the same as a [durable task](durable-tasks.md).

## Edit a prompt

Chat provides multiline editing in an interactive terminal. Paste multiline text directly; Ricky
keeps the complete paste in the composer and sends it only when you press `Enter`.

| Key | Action |
|---|---|
| `Enter` | Send the complete prompt. |
| `Ctrl+J` | Insert a newline. |
| `Alt+Enter` or `Esc`, then `Enter` | Insert a newline when the terminal reports the Alt modifier. Use `Ctrl+J` if it does not. |
| Arrow keys | Move through characters and lines. Up and down recall input history at prompt boundaries. |
| `Ctrl+Left` or `Ctrl+Right` | Move backward or forward by one word. |
| `Ctrl+A` or `Ctrl+E` | Move to the beginning or end of the current line. |
| `Ctrl+K` or `Ctrl+U` | Delete from the cursor to the end or beginning of the current line. |
| `Ctrl+W` or `Alt+Backspace` | Delete the previous word. |
| `Alt+D` | Delete the next word. |
| `Ctrl+Z` or `Ctrl+Y` | Undo or redo an edit. |
| `Ctrl+R` | Search input history from this chat. |
| `Ctrl+X Ctrl+E` | Edit the draft with `$VISUAL` or `$EDITOR`, then return to the composer. |
| `Ctrl+X Ctrl+I` | Add or remove images while preserving the draft. |
| `Tab` | Complete a slash command or a skill name after `/skill`. |
| `Ctrl+C` | Clear a non-empty draft. At an empty prompt, interrupt as described below. |

Input history recalls text only; it never restores image attachments. History exists only for
the current process and is discarded when chat exits. Ricky does not
write prompt history to disk. Answers to permission, approval, and selection prompts are kept out
of chat history. Enhanced editing is disabled when input or output is redirected so scripts and
captured output retain ordinary stream behavior.

## Read agent output

While the model is producing a response, chat shows a transient `Thinking…` indicator. Tool calls
and their results remain visible as they happen, with a transient running indicator during longer
tools. Ricky renders each completed model response as Markdown. If one turn contains an explanation,
tool calls, and a later answer, each model response appears in sequence around the tool events.

If a provider fails or a turn is interrupted after returning partial text, chat preserves that text
and labels it as a partial response. Redirected output omits transient indicators.
If the model reaches its output token limit, Ricky reports incomplete work and preserves
the partial response. It does not execute truncated tool calls or automatically retry the response.
Interrupting a tool batch preserves results and observations from tools that already completed;
unfinished calls remain uncertain until their state is checked.

## Work with project and host files

For text files, ask Ricky to read a file by its
workspace-relative path, a `~` home-relative path, or an absolute path:

```text
Read reports/quarterly.md and summarize the risks.
```

```text
Read ~/Documents/quarterly.md and summarize the risks.
```

Reads, directory listings, path searches, and text searches inside the active project run
automatically by default. The same tools can work elsewhere on the host, including below
`user_data_dir`, but Ricky asks for permission using the exact canonical path first. Symlinks are
authorized as their resolved destination. Writes and exact edits require permission wherever they
target. Parent directories must exist before Ricky writes a new file.

When a text tool result is too large for model context, Ricky saves the complete result as a
session artifact and sends the model a bounded excerpt plus an opaque artifact ID. Ricky can page
through the stored result with its artifact reader. Ask it to continue reading if the excerpt omits
needed content.

## Attach images

Enter `/img` to open the terminal image picker. Start with `~/`, a relative path, or an absolute
path and use `Tab` to complete directories, including those without images. Add `/` to continue
into a selected directory and complete image filenames. Select additional files from any
directory, then enter `/done` to return to
the composer. `/remove N` removes a selected image. `Esc` or `/cancel` discards picker changes.
Use `Ctrl+X Ctrl+I` to open the same picker while preserving text you have already written.

You can also stage paths directly:

```text
/img ./before.png "./screenshots/after version.png"
```

Relative paths, `~/` paths, and absolute paths work. The composer shows the selected filenames
in order. Write your request and press `Enter` to send text and images together, or press `Enter`
with no text to request a response to the images alone. Selecting files never sends a message.
`Ctrl+C` clears both draft text and attachments. With redirected input, use the direct path form;
`/img /remove N` removes a staged image.

Attach up to 10 static PNG, JPEG, or WebP images, subject to the configured model and media
limits. Selection snapshots the file contents. Ricky corrects orientation, removes metadata,
and reports resizing required to fit an individual image. If the complete set cannot be accepted,
Ricky explains the error and preserves the draft for correction.

Images remain available across turns until `/clear` or compaction removes their historical turn
from active context. If active images exceed a request limit, compact the conversation or start
fresh; Ricky does not silently omit uploaded images. Exiting removes the chat's image copies.
The pinned model must support image input; Ricky never switches providers automatically.

A permitted browser visual snapshot can also add an image reference in the same chat.
At most the latest two browser snapshots that fit the remaining context ceilings are projected.
`/clear` and runtime shutdown remove browser screenshot media;
durable browser downloads are separate and remain under their owning profile. The browser resource
owner must allow the chat's pinned provider, and the pinned model must accept image input. See
[Browser control](browser-control.md#use-visual-fallback) for the disclosure and model-selection
steps.

## Review tool use

Ricky keeps common tools available and loads other tools' detailed argument
definitions when it needs them. You may see a `load_tools` call before an
integration or browser action. The model can load several tools together from
a compact catalog; you do not need to manage the selection yourself.

Loaded definitions remain available through the current response and its tool
calls, then reset for your next message. Loading does not run the selected
tools or grant permission to use them. Your configured integrations and normal
approval rules still apply.

Ricky also selects its operating instructions for the capabilities available in
the current runtime. Detailed browser guidance is included when browser tools
are available, even before their argument definitions are loaded. General
permission and completion rules always apply.

If Ricky requests definitions that are already available, it receives guidance
to use those tools directly. Reloading does not change supported arguments or
fix a failed call. If it repeatedly loads tools without making any new ones
available, Ricky gives recovery feedback and then stops with an explanation
instead of continuing the loading loop.

Read-only tools run automatically by default. When Ricky proposes a mutating or destructive tool,
the prompt shows:

- The tool name
- A summary of the proposed action
- Ricky's reason for using the tool
- Any session-wide grant choices the tool safely supports

Use `y` to allow the call once or `n` to deny it. Some prompts also offer:

- `a` for a scoped session grant, such as writes to one exact path
- `d` for reads or searches below one resolved directory
- `A` for the whole tool during this session, when the tool permits that breadth

Grant choices are case-sensitive. Use the narrowest choice that fits the task.

## Skip approval prompts for this chat

Start with `ricky chat --send-it`, or enter `/send-it on` in an active chat. While enabled,
Ricky automatically authorizes tool approval requests, including browser resource opens, file
transfers, protected fills, and consequential purchases or submissions. Chat also accepts workflow
confirmation checkpoints automatically. The prompt shows a persistent send-it indicator.

Use `/send-it` to inspect the status and `/send-it off` to restore normal approval prompts.
Explicit deny policies still apply, as do argument validation, profile scope, browser destination
and screenshot-disclosure rules, protected-value policy, and safeguards against replaying uncertain
effects. A protected value's `confirm_new` destination prompt becomes an allow-once decision;
it never creates a durable destination approval.

Ricky still asks for information it needs, such as a vault password, an OTP, a local browser
handoff, or a workflow selection. Send-it mode belongs only to this running chat. It is not saved
in configuration or session records, and background executions and other interfaces do not inherit
it. `/clear` turns it off; exiting discards it. `/permissions clear` only clears remembered grants.

## Use chat commands

Enter these commands at the `ricky>` prompt:

| Command | Action |
|---|---|
| `/help` | List chat commands. |
| `/debug` | Toggle detailed event rendering. You can also use `/debug on` or `/debug off`. |
| `/tasks` | Show the current chat's temporary task list. |
| `/context` | Inspect the assembled context without calling the model. |
| `/compact [focus]` | Summarize older context while keeping the current request and a recent verbatim tail. |
| `/model` | Show the provider and model pinned to this chat. |
| `/img [paths...]` | Select images for the next message. |
| `/clear` | Discard the current chat state and start a fresh session with the same model. |
| `/send-it [on\|off]` | Show send-it status, enable it, or disable it. |
| `/permissions` | List active session permission grants. |
| `/permissions clear` | Revoke all active session permission grants. |
| `/remember <text>` | Ask Ricky to save one durable fact. |
| `/remember` | Ask Ricky to propose memory notes for your review. |
| `/skill` | List loaded skills. |
| `/skill <name> [args]` | Activate a skill for later turns. |
| `/workflow` | List loaded workflows. |
| `/workflow <name> [key=value ...]` | Run a workflow. |
| `/quit` | Exit the chat. `/exit` and `/q` also work. |

## Inspect model context

Use `/context` when you need to understand what Ricky will send to the model. The report includes
the context sections, estimated token use, capacity source, configured reserve, and retained versus
projected image counts, bytes, pixels, and token estimates.

At an idle prompt, advertised tool definitions cover the baseline for your
next message. The discovery catalog is accounted separately. Detailed schemas
loaded during a turn appear in that turn's context reports; older tool calls
and results remain conversation history after their schemas are unloaded.

Ricky keeps unchanged instructions and conversation history ahead of current runtime data to
support provider prompt caching. Time, memory, and active skills remain current on each request.
OpenRouter requests use the conversation's session ID for routing affinity, including across
gateway turns. Cache reuse depends on the model, provider, and time between requests; it does
not reduce the model's context usage or change permissions.
Loading and unloading tool definitions changes the request and can reduce cache
reuse. The smaller tool context is not a guarantee of lower cost or latency;
loading a tool can require an additional model request.

Use `/debug` when diagnosing a specific turn. Debug mode displays context assembly, request
metadata, token usage, normalized tool arguments, and tool results. Debug output can contain
non-secret user data returned by tools; handle terminal logs accordingly.

## Compact a long chat

Ricky automatically checks context before each model request, including after tool batches in
a long task. By default, it compacts at 90% of the configured character limit or the available
estimated token budget when model capacity is known. It targets 65% to leave room for more work.
The CLI displays compaction progress, then Ricky continues the same task.

Use `/compact` at an idle prompt to compact manually or provide a focus:

```text
/compact Preserve every decision about the release process.
```

Compaction asks the current model to summarize older chat context. Ricky keeps a recent tail
verbatim, including the user request that started the retained work. Long turns can be compacted
between completed tool batches; tool calls, their results, and attached observations stay together.
Large prefixes can require multiple summary requests and incur additional model usage.

Ricky validates the result before recording a checkpoint and rejects summaries cut short by
the model's output token limit. If compaction fails or cannot reduce
context enough to fit its limits, the previous context remains active. Original history remains
available as evidence within the session. After an automatic attempt fails, Ricky continues only
if the request still fits its hard limits. It does not repeat the attempt against unchanged history
within that turn. Cancelling compaction stops the turn.

Set `context.compaction.auto_enabled = false` to disable automatic triggering while keeping
`/compact` available. Configure `auto_trigger_ratio` and `auto_target_ratio` in
`[context.compaction]`; the target must be lower than the trigger. Setting `enabled = false`
disables both forms of compaction.

## Stop work safely

Press Ctrl+C during a turn to cancel that turn. At an idle prompt, Ctrl+C first clears a non-empty
draft. With an empty draft, press Ctrl+C twice to exit. Ricky cancels owned work and releases
durable-task leases when the chat closes cleanly.

## Understand chat persistence

`ricky chat` is ephemeral. Exiting discards its transcript, temporary tasks, active skill, context
checkpoints, session permission grants, and send-it mode. The following data can survive because
it is stored separately:

- Memory notes
- Durable tasks and their artifacts
- Workflow run checkpoints
- Integration downloads

The `ricky session` commands apply to persistent conversations created by the gateway, not ordinary
terminal chats. See [Messaging and the gateway](messaging-and-gateway.md).
