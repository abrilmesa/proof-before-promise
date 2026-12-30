#!/usr/bin/env python3
"""Build and verify a non-final decision-room run record under runs/.

A run directory holds the agents' verbatim reports (``reports/*.md``). This
script adds the deterministic parts and checks the reports independently of
the agents that wrote them:

    python3 scripts/run_record.py build  runs/<run-id>   # writes evaluate_case.json, record.json
    python3 scripts/run_record.py verify runs/<run-id>   # writes verification.json; exit 1 on any failure
    python3 scripts/run_record.py verify                 # verifies every run under runs/

The agent reports are language-model output and are not regenerated; what is
reproducible is the engine output, the fingerprints, and the verification.
Run records are demonstrations, never final submission artifacts.
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from engine import load_sources, normalize_markdown, verify_citation  # noqa: E402
from mcp_server import evaluate_case  # noqa: E402

RUNS_DIR = PROJECT_ROOT / "runs"
AGENT_DIR = PROJECT_ROOT / ".claude" / "agents"
RECORD_STATUS = "NON-FINAL demonstration run record; not a submission artifact and not a decision"

# Order is the order the decision room ran in; file names are reports/<n>-<role>.md.
STEPS: tuple[tuple[str, str, str], ...] = (
    ("a", "mcp:evaluate_case", "Establish the deterministic case result (no satisfied conditions)."),
    ("b", "advocate", "Build the strongest evidence-backed case for proceeding within the permitted scope."),
    ("c", "skeptic", "Identify contradictions, unsupported claims, missing evidence, and residual risks."),
    ("d", "decision-officer", "Reconcile both reports using the policy controls and decision rules; report the engine verdict verbatim."),
    ("e", "claim-auditor", "Verify every material citation and quotation in the resulting review."),
)
EVIDENCE_ID = re.compile(r"\bE-\d{3}\b")
MISSING_ID = re.compile(r"\bM-\d{2}\b")
# A quote bound to a line label, in either order:  "quote" (file.md:L1-L2)  /  "quote", file.md:L1-L2  /  file.md:L1-L2): "quote"
# A single-line label (file.md:L9) is read as L9-L9.
QUOTE_THEN_LABEL = re.compile(r'"([^"\n]{3,})"(?:\s*\(|,\s*)([\w.-]+\.md):L(\d+)(?:-L(\d+))?\b')
LABEL_THEN_QUOTE = re.compile(r'\b([\w.-]+\.md):L(\d+)(?:-L(\d+))?\)?[:,]\s*"([^"\n]{3,})"')
# A sentence may name missing evidence under "Contradictions Found" only to say it is NOT a contradiction.
ABSENCE_DISCLAIMER = re.compile(r"missing[- ]evidence|not a (?:second )?contradiction|never (?:call|treat)", re.IGNORECASE)
# Double quotes are paired left to right on each line (so short quotes such as "never" cannot shift the pairing).
ANY_QUOTE = re.compile(r'"([^"\n]*)"|“([^”\n]*)”')
MIN_CHECKED_QUOTE = 12
ELLIPSIS = re.compile(r"\s*(?:…|\.\.\.)\s*")

LIMITATIONS = (
    "The vendor and evidence pack are fictional; this run demonstrates the workflow, not a real procurement conclusion.",
    "Agent reports are language-model output; re-running the agents will not reproduce them word for word. "
    "The engine output, fingerprints, and this verification are reproducible.",
    "Quote verification proves that a quote exists at the cited lines (or in the evidence pack or engine output), "
    "not that the agents interpreted it correctly.",
    "Vendor-authored evidence is the vendor's assertion, not independent proof.",
    "Missing evidence leaves claims unverified; it is never treated as a contradiction.",
    "The engine's recommendation is decision support only. A qualified human remains accountable; this is not legal advice or a certification.",
)


# --------------------------------------------------------------------------- helpers


DISTRIBUTION_MANIFEST = PROJECT_ROOT / "DISTRIBUTION_REDACTIONS.json"


def report_sha256(path: Path, text: str) -> str:
    """Hash of a run report as recorded in record.json.

    In the source repository this is simply the SHA-256 of the file. Only in a privacy-safe
    distribution copy (which ships DISTRIBUTION_REDACTIONS.json at its root) may a declared,
    redacted report stand in for its canonical version: its SHA-256 must equal the manifest's
    redacted_sha256 for that exact path, and it must hold exactly the declared number of
    placeholders. The canonical hash from the manifest is then compared with record.json as usual.
    """
    actual = sha256_text(text)
    if not DISTRIBUTION_MANIFEST.is_file():
        return actual
    manifest = json.loads(DISTRIBUTION_MANIFEST.read_text(encoding="utf-8"))
    relative = path.resolve().relative_to(PROJECT_ROOT.resolve()).as_posix()
    for entry in manifest.get("files", []):
        if (entry.get("path") == relative and entry.get("redacted_sha256") == actual
                and text.count(manifest.get("placeholder", "\0")) == entry.get("replacements")):
            return entry["canonical_sha256"]
    return actual


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def serialize(value: Any) -> str:
    return json.dumps(value, indent=2, ensure_ascii=False) + "\n"


def report_path(run_dir: Path, step: str, role: str) -> Path:
    index = "abcde".index(step)
    return run_dir / "reports" / f"{index}-{role}.md"


def agent_steps(run_dir: Path) -> list[tuple[str, str, str, Path]]:
    """Return (step, role, purpose, report path) for the four agent steps."""
    return [(step, role, purpose, report_path(run_dir, step, role)) for step, role, purpose in STEPS if not role.startswith("mcp:")]


def agent_tools(role: str) -> list[str]:
    text = (AGENT_DIR / f"{role}.md").read_text(encoding="utf-8")
    match = re.search(r"^tools: (.+)$", text, re.MULTILINE)
    return [tool.strip() for tool in match.group(1).split(",")] if match else []


def section(markdown: str, heading: str) -> str:
    """Return the body under a ``## heading`` up to the next ``## `` heading."""
    match = re.search(rf"^## {re.escape(heading)}\s*$(.*?)(?=^## |\Z)", markdown, re.MULTILINE | re.DOTALL)
    return match.group(1) if match else ""


def engine_strings(value: Any) -> list[str]:
    """Every string value in the deterministic engine output."""
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [s for item in value.values() for s in engine_strings(item)]
    if isinstance(value, list):
        return [s for item in value for s in engine_strings(item)]
    return []


# --------------------------------------------------------------------------- build


def evidence_effects(case: dict[str, Any]) -> dict[str, list[str]]:
    """Map each evidence ID to the ``target:effect`` labels the engine assigns it."""
    effects: dict[str, list[str]] = {}
    for claim in case["claims"]:
        for item in claim["evidence"]:
            effects.setdefault(item["evidence_id"], []).append(f"{claim['id']}:{item['effect']}")
    for control in case["policy_controls"]:
        for item in control["findings"]:
            effects.setdefault(item["evidence_id"], []).append(f"{control['id']}:{item['effect']}")
    return effects


def build_record(run_dir: Path) -> dict[str, Any]:
    """Assemble record.json from the saved reports and the current engine output."""
    case = evaluate_case({})
    reports = {role: path.read_text(encoding="utf-8") for _, role, _, path in agent_steps(run_dir)}
    register = {item["evidence_id"]: item for item in case["evidence_register"]}
    effects = evidence_effects(case)
    sources = load_sources()

    used_by: dict[str, list[str]] = {}
    missing_by: dict[str, list[str]] = {}
    for role, text in reports.items():
        for evidence_id in sorted(set(EVIDENCE_ID.findall(text))):
            used_by.setdefault(evidence_id, []).append(role)
        for missing_id in sorted(set(MISSING_ID.findall(text))):
            missing_by.setdefault(missing_id, []).append(role)

    decision = case["decision"]
    missing = {item["id"]: item for item in case["missing_evidence"]}
    return {
        "run_id": run_dir.name,
        "status": RECORD_STATUS,
        "inputs": {
            "case_id": case["meta"]["case_id"],
            "vendor": case["meta"]["vendor"],
            "satisfied_conditions": [],
            "evidence_sha256": case["meta"]["evidence_sha256"],
            "ledger_sha256": case["meta"]["ledger_sha256"],
            "evaluate_case_sha256": sha256_text(serialize(case)),
            "mcp_server": ".mcp.json -> python3 mcp_server.py (proof-before-promise)",
        },
        "steps": [
            {"step": step, "actor": role, "purpose": purpose,
             **({"output": "evaluate_case.json"} if role.startswith("mcp:") else {
                 "agent_definition": f".claude/agents/{role}.md",
                 "agent_definition_sha256": sha256_text((AGENT_DIR / f"{role}.md").read_text(encoding="utf-8")),
                 "allowed_tools": agent_tools(role),
                 "report": report_path(run_dir, step, role).relative_to(run_dir).as_posix(),
                 "report_sha256": report_sha256(report_path(run_dir, step, role), reports[role]),
             })}
            for step, role, purpose in STEPS
        ],
        "deterministic_verdict": {
            "recommendation": decision["recommendation"],
            "pilot_may_start": decision["pilot_may_start"],
            "pilot_status": decision["pilot_status"],
            "production_status": decision["production_status"],
            "rules_applied": decision["rules_applied"],
            "permitted_scope": decision["permitted_scope"],
            "prohibited_scope": decision["prohibited_scope"],
        },
        "integrity": case["integrity"],
        "evidence_references": [
            {**{key: register[eid][key] for key in ("evidence_id", "file", "line_start", "line_end", "quote", "party")},
             "engine_effects": effects.get(eid, []),
             "cited_by": used_by[eid],
             "verbatim_check": verify_citation(register[eid], sources) or "PASS"}
            for eid in sorted(used_by) if eid in register
        ],
        "contradicted_claims": [
            {"claim_id": claim["id"], "claim": claim["claim"],
             "contradicting_evidence": [e["evidence_id"] for e in claim["evidence"] if e["effect"] == "contradicts"]}
            for claim in case["claims"] if claim["status"] == "Contradicted"
        ],
        "missing_evidence": [
            {"id": mid, "absence_type": missing[mid]["absence_type"], "artifact": missing[mid]["artifact"],
             "gate": missing[mid]["gate"], "cited_by": missing_by.get(mid, []),
             "note": "Absence of evidence; leaves claims unverified and is never a contradiction."}
            for mid in sorted(missing)
        ],
        "superseded_reports": superseded_reports(run_dir),
        "limitations": list(LIMITATIONS),
    }


def superseded_reports(run_dir: Path) -> list[dict[str, str]]:
    """List reports replaced during the run, kept unedited with the reason they were replaced."""
    folder = run_dir / "superseded"
    if not folder.is_dir():
        return []
    reasons = json.loads((folder / "REASONS.json").read_text(encoding="utf-8"))
    return [{"file": f"superseded/{path.name}", "sha256": report_sha256(path, path.read_text(encoding="utf-8")),
             "reason": reasons[path.name]}
            for path in sorted(folder.glob("*.md"))]


def build(run_dir: Path) -> int:
    for _, role, _, path in agent_steps(run_dir):
        if not path.is_file():
            print(f"FAIL — missing report for {role}: {path}")
            return 1
    (run_dir / "evaluate_case.json").write_text(serialize(evaluate_case({})), encoding="utf-8")
    (run_dir / "record.json").write_text(serialize(build_record(run_dir)), encoding="utf-8")
    print(f"Built {run_dir.relative_to(PROJECT_ROOT)}/record.json and evaluate_case.json")
    return 0


# --------------------------------------------------------------------------- verify


def check_cited_quotes(role: str, text: str, sources: dict[str, list[str]],
                       report_lines: dict[str, list[str]] | None = None) -> tuple[int, list[str]]:
    """Every ``"quote" (file.md:Lx-Ly)`` must be verbatim at those lines.

    The label may name an evidence file in data/ or, for the auditor, one of the run's own
    reports (``1-advocate.md:L70``); either way the quote must be at exactly those lines.
    """
    failures, count = [], 0
    bound = {(q, f, s, e or s) for q, f, s, e in QUOTE_THEN_LABEL.findall(text)}
    bound |= {(q, f, s, e or s) for f, s, e, q in LABEL_THEN_QUOTE.findall(text)}
    for quote, file_name, start, end in sorted(bound):
        count += 1
        citation = {"file": file_name, "line_start": int(start), "line_end": int(end), "quote": quote}
        lookup = sources if file_name in sources or file_name not in (report_lines or {}) else report_lines
        problem = verify_citation(citation, lookup)
        if problem:
            failures.append(f"{role}: \"{quote}\" ({file_name}:L{start}-L{end}): {problem}")
    return count, failures


def locate_quote(quote: str, pack_lines: list[str], engine_text: list[str], prior_reports: list[str] = (),
                 own_text: str = "") -> str | None:
    """Classify an uncited quote as exact/shortened in the evidence pack or engine output, or None.

    A later agent may quote an earlier agent's report; that counts only as an exact match and is
    labelled, because a report is an input to the reconciliation, not evidence.
    """
    fragments = [f for f in ELLIPSIS.split(quote) if f]
    for label, haystack in (("evidence pack", pack_lines), ("engine output", engine_text)):
        if any(quote in item for item in haystack):
            return f"exact in {label}"
    if any(quote in " ".join(report.split()) for report in prior_reports):
        return "exact quote of an earlier agent report (not evidence)"
    if own_text.count(quote) >= 2:
        return "exact self-reference to text elsewhere in the same report (not evidence)"
    for label, haystack in (("evidence pack", pack_lines), ("engine output", engine_text)):
        for item in haystack:
            folded, position = item.casefold(), 0
            for fragment in fragments:
                position = folded.find(fragment.casefold(), position)
                if position < 0:
                    break
                position += len(fragment)
            else:
                return f"shortened or re-cased label from {label}"
    return None


def check_all_quotes(role: str, text: str, pack_lines: list[str], engine_text: list[str],
                     prior_reports: list[str] = ()) -> tuple[list[dict], list[str]]:
    located, failures = [], []
    for match in ANY_QUOTE.finditer(text):
        quote = match.group(1) if match.group(1) is not None else match.group(2)
        if len(quote) < MIN_CHECKED_QUOTE:
            continue
        where = locate_quote(quote, pack_lines, engine_text, prior_reports, text)
        if where is None:
            failures.append(f"{role}: quotation not found in the evidence pack or engine output: \"{quote}\"")
        elif not where.startswith("exact in "):
            located.append({"report": role, "quote": quote, "found": where})
    return located, failures


def check_verdict(record: dict[str, Any], case: dict[str, Any], officer: str) -> list[str]:
    """The record and the decision officer must state the engine verdict verbatim."""
    failures = []
    decision = case["decision"]
    for key, expected in record["deterministic_verdict"].items():
        if decision[key] != expected:
            failures.append(f"record.json deterministic_verdict.{key} differs from the current engine")
    decision_text = " ".join(section(officer, "Decision").split())
    for key in ("recommendation", "pilot_status", "production_status"):
        if decision[key] not in decision_text:
            failures.append(f"decision-officer ## Decision does not state {key} verbatim: {decision[key]!r}")
    rules_text = " ".join(section(officer, "Rules Applied").split())
    for rule in decision["rules_applied"]:
        if rule["id"] not in rules_text or rule["outcome"] not in rules_text:
            failures.append(f"decision-officer ## Rules Applied omits {rule['id']}: {rule['outcome']!r}")
    return failures


def check_separation(skeptic: str, case: dict[str, Any]) -> list[str]:
    """Missing evidence must never be presented as a contradiction."""
    contradictions = section(skeptic, "Contradictions Found")
    sentences = re.split(r"(?<=[.;])\s+", " ".join(contradictions.split()))
    flagged = {mid for sentence in sentences if not ABSENCE_DISCLAIMER.search(sentence)
               for mid in MISSING_ID.findall(sentence)}
    failures = [f"skeptic lists missing evidence {mid} under Contradictions Found" for mid in sorted(flagged)]
    contradicting = {e["evidence_id"] for c in case["claims"] for e in c["evidence"] if e["effect"] == "contradicts"}
    for line in contradictions.splitlines():
        cited = set(EVIDENCE_ID.findall(line))
        if re.search(r"contradicting evidence", line, re.IGNORECASE) and cited and not cited & contradicting:
            failures.append(f"skeptic cites no 'contradicts' evidence as contradicting: {line.strip()}")
    return failures


def verify_run(run_dir: Path) -> dict[str, Any]:
    failures: list[str] = []
    case = evaluate_case({})
    record = json.loads((run_dir / "record.json").read_text(encoding="utf-8"))
    if (run_dir / "evaluate_case.json").read_text(encoding="utf-8") != serialize(case):
        failures.append("evaluate_case.json differs from a fresh engine run (evidence, ledger, or engine changed)")
    if record != build_record(run_dir):
        failures.append("record.json differs from a rebuild from the saved reports and current engine")
    if "NON-FINAL" not in record.get("status", ""):
        failures.append("record is not marked NON-FINAL")
    if case["integrity"]["status"] != "PASS":
        failures.append(f"engine integrity is {case['integrity']['status']}")

    register = {item["evidence_id"] for item in case["evidence_register"]}
    missing_ids = {item["id"] for item in case["missing_evidence"]}
    sources = load_sources()
    pack_lines = [" ".join(lines) for lines in sources.values()] + [line for lines in sources.values() for line in lines]
    engine_text = engine_strings(case)
    reports = {role: path.read_text(encoding="utf-8") for _, role, _, path in agent_steps(run_dir)}
    report_lines = {path.name: normalize_markdown(path.read_text(encoding="utf-8")).splitlines()
                    for _, _, _, path in agent_steps(run_dir)}

    cited_total, cited_failures, non_exact = 0, 0, []
    for position, (role, text) in enumerate(reports.items()):
        prior = [normalize_markdown(earlier) for earlier in list(reports.values())[:position]]
        earlier_lines = {name: lines for name, lines in list(report_lines.items())[:position]}
        unknown = sorted(set(EVIDENCE_ID.findall(text)) - register) + sorted(set(MISSING_ID.findall(text)) - missing_ids)
        failures += [f"{role}: unknown ID {identifier}" for identifier in unknown]
        count, problems = check_cited_quotes(role, normalize_markdown(text), sources, earlier_lines)
        cited_total += count
        cited_failures += len(problems)
        failures += problems
        located, problems = check_all_quotes(role, normalize_markdown(text), pack_lines, engine_text, prior)
        non_exact += located
        failures += problems
        if "## Obstacles Encountered" not in text:
            failures.append(f"{role}: report has no Obstacles Encountered section")

    failures += [f"evidence {ref['evidence_id']}: {ref['verbatim_check']}" for ref in record["evidence_references"]
                 if ref["verbatim_check"] != "PASS"]
    failures += check_verdict(record, case, reports["decision-officer"])
    failures += check_separation(reports["skeptic"], case)
    if not re.search(r"\b(APPROVE|APPROVE WITH CONDITIONS|DO NOT APPROVE)\b", section(reports["claim-auditor"], "Approval Status")):
        failures.append("claim-auditor report has no Approval Status verdict")

    return {
        "run_id": run_dir.name,
        "result": "FAIL" if failures else "PASS",
        "checks": [
            "evaluate_case.json is byte-identical to a fresh engine run",
            "record.json rebuilds identically from the saved reports",
            "engine integrity is PASS",
            "every E-/M- ID in every report exists in the register",
            "every \"quote\" (file.md:Lx-Ly) in every report is verbatim at those lines",
            "every other quotation is found in the evidence pack or engine output",
            "every evidence reference verifies verbatim against data/",
            "decision officer states the engine recommendation, pilot status, production status, and rules verbatim",
            "skeptic never lists missing evidence as a contradiction",
            "claim auditor gives an approval status",
        ],
        "line_cited_quotes_verified": cited_total - cited_failures,
        "line_cited_quotes_checked": cited_total,
        "evidence_references_verified": sum(1 for ref in record["evidence_references"] if ref["verbatim_check"] == "PASS"),
        "evidence_references_checked": len(record["evidence_references"]),
        "quotations_not_exact_but_located": non_exact,
        "failures": failures,
    }


def verify(run_dirs: list[Path]) -> int:
    if not run_dirs:
        print("FAIL — no run records found under runs/")
        return 1
    exit_code = 0
    for run_dir in run_dirs:
        result = verify_run(run_dir)
        (run_dir / "verification.json").write_text(serialize(result), encoding="utf-8")
        print(f"{result['result']} — {run_dir.name}: {result['line_cited_quotes_checked']} line-cited quotes, "
              f"{result['evidence_references_verified']}/{result['evidence_references_checked']} evidence references verified, "
              f"{len(result['quotations_not_exact_but_located'])} shortened/re-cased labels located, "
              f"{len(result['failures'])} failure(s)")
        for failure in result["failures"]:
            print(f"- {failure}")
        exit_code |= result["result"] != "PASS"
    return exit_code


def main(argv: list[str]) -> int:
    if not argv or argv[0] not in {"build", "verify"}:
        print(__doc__)
        return 2
    targets = [Path(arg).resolve() for arg in argv[1:]]
    if argv[0] == "build":
        return build(targets[0]) if len(targets) == 1 else 2
    return verify(targets or sorted(p for p in RUNS_DIR.glob("*") if (p / "record.json").is_file()))


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
