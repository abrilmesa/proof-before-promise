# Plugin isolated-install check (NON-FINAL evidence)

**Not a submission artifact.** `live-check.json` is the output of:

```bash
python3 scripts/plugin_live_check.py --out runs/2026-11-13-plugin-isolated-install/live-check.json
```

The script creates a new, unrelated project in a temporary directory (outside this repository), loads the
plugin with Claude Code's documented session-scoped workflow `claude -p --plugin-dir <plugin>` (nothing is
installed into user settings), and records Claude Code's own `init` event, tool calls and results, and
`--debug-file` hook lines, plus file digests before and after. Absolute paths are replaced by `<PLUGIN>`,
`<TMP>`, `<REPO>` and `~`.

It requires an authenticated `claude` CLI and makes one small model call, so it is a manual check rather than
a unit test. The model's wording differs between runs; the checks are structural. The deterministic
equivalents (isolated MCP startup, tool list, valid and invalid calls, read-only behavior, foreign-project
hooks) run in `tests/test_plugin_portability.py` without Claude Code.
