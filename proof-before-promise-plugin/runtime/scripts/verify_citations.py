#!/usr/bin/env python3
"""Independently verify every citation in a ProofBeforePromise report.

This checker intentionally does not reuse ``engine.verify_citation``: it reads
the evidence pack itself and applies the same rule from scratch, so a defect
in the engine cannot silently approve its own citations.

Usage:
    python3 scripts/verify_citations.py                 # verify the live engine output
    python3 scripts/verify_citations.py report.json     # verify an exported report
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = PROJECT_ROOT / "data"
SOURCE_LABEL = re.compile(r"^(?P<file>[^/\\:]+\.md):L(?P<start>\d+)-L(?P<end>\d+)$")


def read_evidence_lines(file_name: str, data_dir: Path = DATA_DIR) -> list[str] | None:
    """Return normalized lines for a bundled evidence file, or None if not allowed."""
    allowed = {path.name for path in data_dir.glob("*.md")}
    if file_name not in allowed:
        return None
    text = (data_dir / file_name).read_text(encoding="utf-8")
    return text.replace("**", "").splitlines()


def citation_location(citation: dict[str, Any]) -> tuple[str, int, int] | None:
    """Read file and line range from structured fields or a ``file:Ls-Le`` label."""
    if {"file", "line_start", "line_end"} <= citation.keys():
        start, end = citation["line_start"], citation["line_end"]
        if isinstance(start, int) and isinstance(end, int):
            return str(citation["file"]), start, end
        return None
    match = SOURCE_LABEL.match(str(citation.get("source", "")))
    if not match:
        return None
    return match["file"], int(match["start"]), int(match["end"])


def citation_problem(citation: dict[str, Any], data_dir: Path = DATA_DIR) -> str | None:
    """Explain why a citation fails verification, or return None when it passes."""
    location = citation_location(citation)
    if location is None:
        return f"unparseable citation location {citation.get('source')!r}"
    file_name, start, end = location
    if "source" in citation and citation["source"] != f"{file_name}:L{start}-L{end}":
        return f"source label {citation['source']!r} disagrees with structured location"
    lines = read_evidence_lines(file_name, data_dir)
    if lines is None:
        return f"{file_name!r} is not a bundled evidence file"
    if not 1 <= start <= end <= len(lines):
        return f"L{start}-L{end} is outside {file_name}, which has {len(lines)} lines"
    quote = str(citation.get("quote", ""))
    if not quote.strip():
        return "quote is empty"
    cited = lines[start - 1:end]
    joined = " ".join(cited)
    offset = joined.find(quote)
    if offset < 0:
        return f"quote not found verbatim in {file_name}:L{start}-L{end}"
    if offset > len(cited[0]) or offset + len(quote) < len(joined) - len(cited[-1]):
        return "line range is wider than the quoted text"
    return None


def report_citations(report: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    """Collect every quotation in the report with a readable label.

    Covers claim sources, claim evidence, the evidence register, policy-control
    requirements and findings, missing-evidence statements, and the policy
    basis for conditional approval.
    """
    collected: list[tuple[str, dict[str, Any]]] = []
    for claim in report.get("claims", []):
        claim_id = claim.get("id") or claim.get("claim_id") or "unknown claim"
        if claim.get("claim_source"):
            collected.append((f"{claim_id} claim_source", claim["claim_source"]))
        evidence = claim.get("evidence") or []
        for index, item in enumerate(evidence if isinstance(evidence, list) else [evidence], start=1):
            label = item.get("evidence_id") or f"evidence #{index}"
            collected.append((f"{claim_id} {label}", item))
    for item in report.get("evidence_register", []):
        collected.append((f"register {item.get('evidence_id')}", item))
    for control in report.get("policy_controls", []):
        collected.append((f"{control.get('id')} requirement", control.get("requirement") or {}))
        for item in control.get("findings", []):
            collected.append((f"{control.get('id')} {item.get('evidence_id')}", item))
    for entry in report.get("missing_evidence", []):
        for item in entry.get("citations", []):
            collected.append((f"{entry.get('id')} {item.get('evidence_id')}", item))
    basis = report.get("decision", {}).get("policy_basis")
    if basis:
        collected.append(("decision policy_basis", basis))
    return collected


def citation_key(citation: dict[str, Any]) -> tuple[Any, ...]:
    """Identify a citation by its location and quotation."""
    return tuple(citation.get(field) for field in ("file", "line_start", "line_end", "source", "quote"))


def conflicting_evidence_ids(citations: list[tuple[str, dict[str, Any]]]) -> list[str]:
    """Return evidence IDs that appear with more than one distinct citation."""
    variants: dict[str, set[tuple[Any, ...]]] = {}
    for _, item in citations:
        if "evidence_id" in item:
            variants.setdefault(item["evidence_id"], set()).add(citation_key(item))
    return sorted(eid for eid, keys in variants.items() if len(keys) > 1)


def verify_report(report: dict[str, Any], data_dir: Path = DATA_DIR) -> list[str]:
    """Return one failure message per invalid citation; empty means all verified."""
    failures: list[str] = []
    citations = report_citations(report)
    if not citations:
        failures.append("report contains no citations")
    for label, citation in citations:
        problem = citation_problem(citation, data_dir)
        if problem:
            failures.append(f"{label}: {problem}")
    for claim in report.get("claims", []):
        source = claim.get("claim_source")
        if source and claim.get("claim") != source.get("quote"):
            failures.append(f"{claim.get('id')}: claim text is not the verbatim vendor wording")
    conflicts = conflicting_evidence_ids(citations)
    if conflicts:
        failures.append(f"duplicate evidence IDs with conflicting citations: {', '.join(conflicts)}")
    return failures


def load_report(argv: list[str]) -> dict[str, Any]:
    """Load the report named on the command line, or build it from the engine."""
    if argv:
        return json.loads(Path(argv[0]).read_text(encoding="utf-8"))
    sys.path.insert(0, str(PROJECT_ROOT))
    from engine import build_report  # noqa: E402

    return build_report()


def main(argv: list[str]) -> int:
    report = load_report(argv)
    failures = verify_report(report)
    total = len(report_citations(report))
    if failures:
        print(f"FAIL — {len(failures)} of {total} citations failed verbatim verification:")
        for failure in failures:
            print(f"- {failure}")
        return 1
    print(f"PASS — all {total} citations are verbatim at their cited lines.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
