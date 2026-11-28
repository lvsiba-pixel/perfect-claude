---
name: economy
description: Token and cost discipline for multi-step coding work. Routes broad search to the Haiku scout, keeps reads narrow, protects the prompt cache, verifies before "done". Use at the start of any multi-file bug fix, feature, refactor or audit.
---

# Economy

Goal: solve the task with the fewest tokens in the main context, without losing correctness.

## 1. Classify the task first

| Type | Route |
|---|---|
| Question about code | Grep yourself if the location is obvious; otherwise one `perfect-claude:scout` call. Answer with path:line. |
| Small edit, location known | Read the range, Edit, run the narrowest check. No agents. |
| Bug | Locate (scout if unknown) -> write or run a failing test first -> fix -> same test green -> related tests. |
| Feature | Locate entry points (scout) -> short plan with a check per step -> implement -> tests. |
| Audit / review | Read the diff or the named files only. Report findings with path:line. Do not fix unless asked. |

## 2. Count requests, not only tokens

Every model request re-reads the whole context. With a 250k context, ten one-line Bash calls cost about ten times one combined call.

- Chain dependent shell steps in one command (`a && b`) or a short script; put independent calls in one message.
- Never poll with `sleep`: run long work in the background and wait for its notification.
- Plan the next 2-3 steps before calling tools, so they go out together.

## 3. Search

- Reading through Bash is reading: the rules below apply to `cat`, `grep`, `sed -n`, `ls` the same way as to Read and Grep.
- Location known: one Grep (or one `grep -n` over all candidate files), then Read with offset/limit around the hit. Never Read a whole file over ~300 lines to find one function.
- Location unknown and the search would take more than about 6 calls here: one scout call with a precise question ("where is X computed and who calls it"). A subagent starts with its own fixed context (tens of thousands of tokens), so a 1-3 call search is cheaper in the main thread. Several independent questions: several scout calls in one message.
- Do not re-read what is already in context. After your own Edit the file state is tracked; do not Read it back to "verify".

## 4. Edit

- Edit with a minimal diff. Write only for new files.
- Do not paste code back into the reply. Cite path:line.

## 5. Verify

- Order: lint/types (if cheap) -> the one relevant test -> the test file or module -> full suite only if the change is broad.
- Long passing logs are shortened by the plugin hook; read the full log path from its header only when the summary is not enough. Failing runs are never shortened.
- Do not claim success without green output from this session.

## 6. Protect the prompt cache

- Do not change model or effort mid-task: the whole context is written to the cache again. Recommend it for the next session.
- Keep CLAUDE.md edits small; do not add timestamps or counters to anything loaded at session start.
- Before a long break, or when the context passes ~200k, suggest `/perfect-claude:park` and a fresh session: after the cache expires, resuming writes the whole context again.
- Do not send messages to idle sessions just to share a rule: each one writes its whole context again. Rules belong in CLAUDE.md, which every session reads at start.

## 7. Stop rules

- Same approach failed twice: stop, state what you learned, change the approach or ask.
- The task is answered: stop. No extra polishing, no unrequested refactors.

## 8. Final report

3-6 lines: what changed (path:line), which checks are green, what was not verified.
