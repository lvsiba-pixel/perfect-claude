# perfect-claude-meter

A status line entry for Claude Code that shows what the next request costs, so you see it before you act:

```
экономия 93% от общей суммы · контекст 258k · запрос ≈ $0.05
```

- **context**: input tokens of the last response.
- **запрос** (next request): the context read from the prompt cache at list price.
- **экономия N% от общей суммы** (saving): the whole bill of this session (input, cache, output) against the same requests with no prompt cache, `1 - paid / full`. Kept across plugin reloads.

Prices are list prices per model (same table as `perfect-claude/plugin/data/prices.json`); on a subscription read them as relative cost. Subagent turns are ignored.

Needs a Claude Code build with hooks modules (the Claude desktop app, CLI 2.1.3xx). Install from the perfect-claude marketplace:

```bash
claude plugin install perfect-claude-meter@perfect-claude
```

Tests: `claude plugin test .`
