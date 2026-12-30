# proof-before-promise (Claude Code plugin)

Evidence-first review of an AI vendor's claims, packaged so it runs from this folder alone.
The bundled case (TalentSignal AI) is fictional. This is decision support, not legal advice or a
certification; a qualified human remains accountable.

## What it adds

- **MCP server** `proof-before-promise`: ten read-only tools (`evaluate_case`, `get_decision`,
  `list_claims`, `get_claim`, `list_evidence`, `get_evidence`, `verify_citation`,
  `list_missing_evidence`, `list_policy_controls`, `check_integrity`) over the bundled engine,
  evidence pack, and ledger in `runtime/`. Requires `python3` (3.10+, standard library only).
- **Agents** `advocate`, `skeptic`, `decision-officer`, `claim-auditor` — read-only, quote-verifying.
- **Skill** `verify-analysis`.
- **Hooks**: a Bash safety guard (PreToolUse) and a verification gate (Stop). The Stop gate runs only
  inside a ProofBeforePromise project; in any other project it allows silently.

## Try it

```bash
claude --plugin-dir /path/to/proof-before-promise-plugin
```

## Provenance

Every file except `.claude-plugin/plugin.json`, `LICENSE`, and this README is generated from the
ProofBeforePromise project by `scripts/sync_plugin.py`, which copies files byte for byte. The one
exception is the agents' `tools:` line, which is rewritten to the plugin's MCP tool names.
