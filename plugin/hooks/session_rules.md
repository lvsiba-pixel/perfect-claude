PERFECT CLAUDE economy rules (plugin perfect-claude):
1. Every model request re-reads the whole context, so count requests: chain related shell steps in one command or a short script, put independent tool calls in one message, never poll with sleep.
2. Read narrowly, through any tool: Grep first, then Read with offset and limit; with Bash, one grep/sed -n command covering all needed spots instead of one call per file. Do not re-read what is in context and unchanged.
3. Broad code search (unknown location, would take more than about 6 calls here): one `perfect-claude:scout` call (Haiku, returns file:line). A subagent starts with its own fixed context, so a 1-3 call search is cheaper in the main thread.
4. Small changes: Edit, not Write. Do not echo file contents back in replies; cite path:line.
5. Do not switch model or effort in the middle of a task: the whole context is written to the cache again. Suggest it for the next session.
6. Tests: run the narrowest relevant test first. Long logs of passing runs are shortened by a hook; the full log path is at the top.
7. Before saying "done", show green verification output (tests, build or a run).
8. Between unrelated tasks suggest /clear. Before a long break, or when the context is large, suggest /perfect-claude:park and then /clear: resuming a large context after the cache expires writes all of it again.
For a multi-step bug fix, feature or refactor, invoke the `perfect-claude:economy` skill first.
