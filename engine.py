"""Deterministic evidence evaluation for the ProofBeforePromise demo case.

Inputs are the evidence pack (``data/*.md``) and the analyst ledger
(``ledger/*.json``). The engine never trusts a stated conclusion:

* every quotation is verified verbatim at its cited lines;
* claim statuses are derived from evidence effects (``classify_claim``);
* policy-control outcomes are derived from findings (``assess_control``);
* the recommendation and pilot/production gates come from explicit decision
  rules R-01 to R-06 (``evaluate_decision``).

Output depends only on those inputs, so reruns are byte-identical.
"""

from __future__ import annotations

import copy
import hashlib
import json
from collections import Counter
from pathlib import Path
from typing import Any, Iterable


ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
LEDGER_DIR = ROOT / "ledger"
LEDGER_FILES = ("sources", "evidence", "claims", "missing_evidence", "policy_controls", "conditions")

STATUSES = ("Supported", "Partially supported", "Unsupported", "Contradicted", "Missing information")
CLAIM_EFFECTS = {"supports", "partially_supports", "weakens", "contradicts", "context"}
CONTROL_OUTCOMES = ("PASS", "PARTIAL", "FAIL", "MISSING")
CONTROL_EFFECTS = {"meets", "partially_meets", "conflicts"}
ABSENCE_TYPES = {"documented_absence", "not_supplied", "not_in_record"}
PHASES = ("before_pilot", "before_production")
CONDITION_REQUIRED_FIELDS = ("owner", "evidence_required", "acceptance_criterion", "deadline")

# Evidence IDs cited by the reviewer perspectives; each must exist in the register.
ADVOCATE_EVIDENCE = ["E-003", "E-005", "E-006", "E-011"]
SKEPTIC_EVIDENCE = ["E-001", "E-009", "E-013"]

DECISION_RULES = [
    {"id": "R-01", "rule": "If any citation or ledger reference fails integrity checks, no recommendation is issued."},
    {"id": "R-02", "rule": "Every condition must name an owner, required evidence, an acceptance criterion, and a deadline; otherwise REJECT (internal_policy.md L14)."},
    {"id": "R-03", "rule": "Every policy control that is not PASS must be closed by at least one condition; otherwise REJECT."},
    {"id": "R-04", "rule": "APPROVE only if every control is PASS, no Critical claim is Contradicted or Unsupported, and no conditions remain; otherwise APPROVE WITH CONDITIONS."},
    {"id": "R-05", "rule": "The pilot may start only after every before_pilot condition is satisfied (the data-use addendum and the retention gate)."},
    {"id": "R-06", "rule": "Production requires every condition to be satisfied and still needs accountable human approval; the engine never authorizes production itself."},
]


# --------------------------------------------------------------------------- loading


def normalize_markdown(text: str) -> str:
    """Remove Markdown bold markers so quotes match the rendered wording."""
    return text.replace("**", "")


def load_sources(data_dir: Path = DATA_DIR) -> dict[str, list[str]]:
    """Read every evidence document as a list of normalized lines."""
    return {
        path.name: normalize_markdown(path.read_text(encoding="utf-8")).splitlines()
        for path in sorted(data_dir.glob("*.md"))
    }


def evidence_digest(data_dir: Path = DATA_DIR) -> str:
    """Return a SHA-256 digest over the evidence pack's file names and bytes."""
    return _digest(sorted(data_dir.glob("*.md")))


def ledger_digest(ledger_dir: Path = LEDGER_DIR) -> str:
    """Return a SHA-256 digest over the analyst ledger files."""
    return _digest(sorted(ledger_dir.glob("*.json")))


def _digest(paths: Iterable[Path]) -> str:
    digest = hashlib.sha256()
    for path in paths:
        digest.update(path.name.encode("utf-8") + b"\0")
        digest.update(path.read_bytes() + b"\0")
    return digest.hexdigest()


def load_ledger(ledger_dir: Path = LEDGER_DIR) -> dict[str, Any]:
    """Load every ledger file into one dictionary keyed by file stem."""
    ledger: dict[str, Any] = {}
    for name in LEDGER_FILES:
        payload = json.loads((ledger_dir / f"{name}.json").read_text(encoding="utf-8"))
        ledger[name] = payload
    return {
        "sources": ledger["sources"]["sources"],
        "evidence": {item["id"]: item for item in ledger["evidence"]["evidence"]},
        "claims": ledger["claims"]["claims"],
        "missing_evidence": ledger["missing_evidence"]["missing_evidence"],
        "controls": ledger["policy_controls"]["controls"],
        "conditional_approval_basis": ledger["policy_controls"]["conditional_approval_basis"],
        "conditions": ledger["conditions"]["conditions"],
    }


def citation_fields(item: dict[str, Any]) -> dict[str, Any]:
    """Return only the location and quote of a citation."""
    return {key: item[key] for key in ("file", "line_start", "line_end", "quote")}


def resolve_claims(ledger: dict[str, Any]) -> list[dict[str, Any]]:
    """Embed full citations into each claim so it can be verified on its own."""
    resolved = []
    for claim in ledger["claims"]:
        evidence = []
        for ref in claim["evidence"]:
            registered = ledger["evidence"].get(ref["evidence_id"], {})
            evidence.append({
                "evidence_id": ref["evidence_id"],
                **{key: registered.get(key) for key in ("file", "line_start", "line_end", "quote")},
                "effect": ref["effect"],
            })
        resolved.append({
            **claim,
            "claim_source": {**claim["claim_source"], "quote": claim["claim"]},
            "evidence": evidence,
        })
    return resolved


LEDGER = load_ledger()
CLAIMS: list[dict[str, Any]] = resolve_claims(LEDGER)
CONDITIONS: list[dict[str, Any]] = LEDGER["conditions"]


# --------------------------------------------------------------------------- citations


def format_source(citation: dict[str, Any]) -> str:
    """Render a citation as the human-readable ``file:Lstart-Lend`` label."""
    return f"{citation['file']}:L{citation['line_start']}-L{citation['line_end']}"


def verify_citation(citation: dict[str, Any], sources: dict[str, list[str]]) -> str | None:
    """Return ``None`` when the quote is verbatim at the cited lines, else a reason."""
    file_name, quote = citation.get("file"), str(citation.get("quote") or "")
    start, end = citation.get("line_start"), citation.get("line_end")
    if file_name not in sources:
        return f"unknown evidence file {file_name!r}"
    if not quote.strip():
        return "empty quote"
    lines = sources[file_name]
    if not (isinstance(start, int) and isinstance(end, int) and 1 <= start <= end <= len(lines)):
        return f"line range L{start}-L{end} is outside {file_name} (1-{len(lines)})"
    span_lines = lines[start - 1:end]
    span = " ".join(span_lines)
    position = span.find(quote)
    if position < 0:
        return "quote is not verbatim within the cited lines"
    first_line_end = len(span_lines[0])
    last_line_start = len(span) - len(span_lines[-1])
    if position > first_line_end or position + len(quote) < last_line_start:
        return "cited line range is wider than the quote"
    return None


def iter_citations(claims: list[dict[str, Any]], ledger: dict[str, Any]) -> list[tuple[str, str, dict[str, Any]]]:
    """List ``(context, label, citation)`` for every quotation the report relies on."""
    citations: list[tuple[str, str, dict[str, Any]]] = []
    for claim in claims:
        citations.append((claim["id"], "claim_source", claim["claim_source"]))
        for item in claim["evidence"]:
            citations.append((claim["id"], item["evidence_id"], item))
    for evidence_id, item in ledger["evidence"].items():
        citations.append(("evidence register", evidence_id, item))
    for control in ledger["controls"]:
        citations.append((control["id"], "requirement", control["requirement"]))
    citations.append(("decision", "conditional_approval_basis", ledger["conditional_approval_basis"]))
    return citations


# --------------------------------------------------------------------------- integrity


def reference_problems(claims: list[dict[str, Any]], ledger: dict[str, Any], data_files: set[str]) -> list[tuple[str, str, str]]:
    """Return ``(context, reference, reason)`` for every broken ledger reference."""
    problems: list[tuple[str, str, str]] = []
    evidence = ledger["evidence"]
    missing_ids = {item["id"] for item in ledger["missing_evidence"]}
    control_ids = {item["id"] for item in ledger["controls"]}
    condition_ids = {item["id"] for item in ledger["conditions"]}
    claim_ids = {item["id"] for item in claims}

    if set(ledger["sources"]) != data_files:
        problems.append(("sources", "sources.json", "does not list exactly the files in data/"))
    for claim in claims:
        for item in claim["evidence"]:
            registered = evidence.get(item["evidence_id"])
            if registered is None:
                problems.append((claim["id"], item["evidence_id"], "unknown evidence ID"))
            elif citation_fields(registered) != citation_fields(item):
                problems.append((claim["id"], item["evidence_id"], "citation does not match the evidence register"))
            if item.get("effect") not in CLAIM_EFFECTS:
                problems.append((claim["id"], item["evidence_id"], f"invalid effect {item.get('effect')!r}"))
        for ref in claim.get("missing_evidence", []):
            if ref not in missing_ids:
                problems.append((claim["id"], ref, "unknown missing-evidence ID"))
    for control in ledger["controls"]:
        if not control["findings"] and not control["gaps"]:
            problems.append((control["id"], "findings", "control has no findings and no gaps"))
        for finding in control["findings"]:
            if finding["evidence_id"] not in evidence:
                problems.append((control["id"], finding["evidence_id"], "unknown evidence ID"))
            if finding.get("effect") not in CONTROL_EFFECTS:
                problems.append((control["id"], finding["evidence_id"], f"invalid effect {finding.get('effect')!r}"))
        for ref in control["gaps"]:
            if ref not in missing_ids:
                problems.append((control["id"], ref, "unknown missing-evidence ID"))
    for entry in ledger["missing_evidence"]:
        problems.extend(missing_entry_problems(entry, evidence, claim_ids, control_ids, condition_ids))
    for condition in ledger["conditions"]:
        for ref in condition.get("closes_controls", []):
            if ref not in control_ids:
                problems.append((condition["id"], ref, "unknown control ID"))
        for ref in condition.get("addresses_missing", []):
            if ref not in missing_ids:
                problems.append((condition["id"], ref, "unknown missing-evidence ID"))
    for evidence_id in ADVOCATE_EVIDENCE + SKEPTIC_EVIDENCE:
        if evidence_id not in evidence:
            problems.append(("perspectives", evidence_id, "unknown evidence ID"))
    return problems


def missing_entry_problems(entry: dict[str, Any], evidence: dict[str, Any], claim_ids: set[str],
                           control_ids: set[str], condition_ids: set[str]) -> list[tuple[str, str, str]]:
    """Check one missing-evidence entry's type, citations, and cross-references."""
    problems: list[tuple[str, str, str]] = []
    entry_id, absence = entry["id"], entry.get("absence_type")
    if absence not in ABSENCE_TYPES:
        problems.append((entry_id, "absence_type", f"invalid absence type {absence!r}"))
    if absence in {"documented_absence", "not_supplied"} and not entry["evidence_ids"]:
        problems.append((entry_id, "evidence_ids", f"{absence} must cite the statement of absence"))
    if absence == "not_in_record" and entry["evidence_ids"]:
        problems.append((entry_id, "evidence_ids", "not_in_record cannot cite evidence"))
    for ref in entry["evidence_ids"]:
        if ref not in evidence:
            problems.append((entry_id, ref, "unknown evidence ID"))
    for ref in entry["related_claims"]:
        if ref not in claim_ids:
            problems.append((entry_id, ref, "unknown claim ID"))
    for ref in entry["related_controls"]:
        if ref not in control_ids:
            problems.append((entry_id, ref, "unknown control ID"))
    if entry["gate"] is not None and entry["gate"] not in condition_ids:
        problems.append((entry_id, entry["gate"], "unknown condition ID"))
    for field in ("artifact", "why_it_matters", "owner", "requested_evidence", "impact"):
        if not str(entry.get(field) or "").strip():
            problems.append((entry_id, field, f"missing {field}"))
    return problems


def check_integrity(claims: list[dict[str, Any]], data_dir: Path = DATA_DIR,
                    ledger: dict[str, Any] | None = None) -> dict[str, Any]:
    """Verify every quotation and every ledger cross-reference."""
    ledger = LEDGER if ledger is None else ledger
    sources = load_sources(data_dir)
    failures: list[dict[str, str]] = []
    seen: set[tuple[Any, ...]] = set()
    citation_failures = 0
    for context, label, citation in iter_citations(claims, ledger):
        key = (label, *(citation.get(field) for field in ("file", "line_start", "line_end", "quote")))
        if key in seen:
            continue
        seen.add(key)
        reason = verify_citation(citation, sources)
        if reason:
            citation_failures += 1
            failures.append({"context": context, "citation": label, "reason": reason})
    for claim in claims:
        if claim["claim"] != claim["claim_source"].get("quote"):
            failures.append({"context": claim["id"], "citation": "claim_source", "reason": "claim text is not the verbatim vendor wording"})
    for context, reference, reason in reference_problems(claims, ledger, set(sources)):
        failures.append({"context": context, "citation": reference, "reason": reason})
    return {
        "status": "FAIL" if failures else "PASS",
        "rule": "Quotes must appear verbatim (ignoring Markdown bold) and start and end on the cited lines; every ledger reference must resolve.",
        "citations_checked": len(seen),
        "citations_verified": len(seen) - citation_failures,
        "failures": failures,
        "evidence_sha256": evidence_digest(data_dir),
        "ledger_sha256": ledger_digest(),
    }


# --------------------------------------------------------------------------- classification


def classify_claim(effects: Iterable[str]) -> str:
    """Derive a claim status from its evidence effects.

    Contradicted:        any evidence directly contradicts the claim.
    Supported:           support only, with nothing weakening or qualifying it.
    Partially supported: some (partial) support alongside weakening evidence.
    Unsupported:         the record addresses the claim but offers no support.
    Missing information: the record contains no evidence about the claim at all.
    """
    effects = list(effects)
    if "contradicts" in effects:
        return "Contradicted"
    affirming = {"supports", "partially_supports"} & set(effects)
    if affirming == {"supports"} and not {"weakens", "partially_supports"} & set(effects):
        return "Supported"
    if affirming:
        return "Partially supported"
    if effects:
        return "Unsupported"
    return "Missing information"


def assess_control(findings: Iterable[str], gaps: Iterable[str]) -> str:
    """Derive a policy-control outcome from finding effects and open gaps.

    FAIL:    a supplied statement shows the requirement is not met.
    PASS:    the requirement is met with no partial findings and no open gaps.
    PARTIAL: some evidence meets the requirement, but it is incomplete.
    MISSING: the record offers nothing either way; only gaps remain.
    """
    findings, gaps = list(findings), list(gaps)
    if "conflicts" in findings:
        return "FAIL"
    if "meets" in findings and "partially_meets" not in findings and not gaps:
        return "PASS"
    if {"meets", "partially_meets"} & set(findings):
        return "PARTIAL"
    return "MISSING"


# --------------------------------------------------------------------------- decision


def condition_defects(conditions: list[dict[str, Any]]) -> list[str]:
    """R-02: list conditions lacking an owner, evidence, acceptance criterion, or deadline."""
    defects = []
    for condition in conditions:
        for field in CONDITION_REQUIRED_FIELDS:
            if not str(condition.get(field) or "").strip():
                defects.append(f"{condition.get('id', '?')} has no {field}")
        if condition.get("phase") not in PHASES:
            defects.append(f"{condition.get('id', '?')} has invalid phase {condition.get('phase')!r}")
    return defects


def unclosed_controls(controls: list[dict[str, Any]], conditions: list[dict[str, Any]]) -> list[str]:
    """R-03: list non-PASS controls that no condition closes."""
    closed = {ref for condition in conditions for ref in condition.get("closes_controls", [])}
    return [c["id"] for c in controls if c["outcome"] != "PASS" and c["id"] not in closed]


def evaluate_decision(claims: list[dict[str, Any]], controls: list[dict[str, Any]],
                      conditions: list[dict[str, Any]], integrity_status: str,
                      satisfied: Iterable[str] = ()) -> dict[str, Any]:
    """Apply decision rules R-01 to R-06 and return the recommendation and gates."""
    satisfied = sorted(set(satisfied))
    known = {condition["id"] for condition in conditions}
    unknown = [ref for ref in satisfied if ref not in known]
    if unknown:
        raise ValueError(f"Unknown condition IDs marked satisfied: {unknown}")

    applied = []
    defects = condition_defects(conditions)
    unclosed = unclosed_controls(controls, conditions)
    critical_gaps = [c["id"] for c in claims if c["materiality"] == "Critical" and c["status"] in {"Contradicted", "Unsupported"}]

    if integrity_status != "PASS":
        recommendation = "NO RECOMMENDATION — EVIDENCE INTEGRITY FAILURE"
        applied.append({"id": "R-01", "outcome": "triggered: integrity checks failed"})
    elif defects:
        recommendation = "REJECT"
        applied.append({"id": "R-02", "outcome": "triggered: " + "; ".join(defects)})
    elif unclosed:
        recommendation = "REJECT"
        applied.append({"id": "R-03", "outcome": "triggered: no condition closes " + ", ".join(unclosed)})
    elif all(c["outcome"] == "PASS" for c in controls) and not critical_gaps and not conditions:
        recommendation = "APPROVE"
        applied.append({"id": "R-04", "outcome": "all controls PASS and no conditions remain"})
    else:
        recommendation = "APPROVE WITH CONDITIONS"
        applied.append({"id": "R-04", "outcome": f"{sum(c['outcome'] != 'PASS' for c in controls)} controls not PASS; {len(critical_gaps)} critical claim gaps"})

    approvable = recommendation in {"APPROVE", "APPROVE WITH CONDITIONS"}
    pilot_blockers = [c["id"] for c in conditions if c["phase"] == "before_pilot" and c["id"] not in satisfied]
    production_blockers = [c["id"] for c in conditions if c["id"] not in satisfied]
    pilot_may_start = approvable and not pilot_blockers
    production_gates_cleared = approvable and not production_blockers
    if approvable:
        applied.append({"id": "R-05", "outcome": "pilot may start" if pilot_may_start else "pilot blocked by " + ", ".join(pilot_blockers)})
        applied.append({"id": "R-06", "outcome": "all gates satisfied; awaiting accountable human approval" if production_gates_cleared else "production blocked by " + ", ".join(production_blockers)})

    return {
        "recommendation": recommendation,
        "satisfied_conditions": satisfied,
        "pilot_may_start": pilot_may_start,
        "pilot_blocked_by": pilot_blockers if approvable else [],
        "pilot_status": pilot_status(approvable, pilot_blockers),
        "production_gates_cleared": production_gates_cleared,
        "production_blocked_by": production_blockers if approvable else [],
        "production_status": production_status(approvable, production_blockers),
        "rules": DECISION_RULES,
        "rules_applied": applied,
    }


def pilot_status(approvable: bool, blockers: list[str]) -> str:
    """Describe whether the shadow-mode pilot may start."""
    if not approvable:
        return "Not authorized — no approvable recommendation."
    if blockers:
        return f"Pilot must not start until {', '.join(blockers)} {'is' if len(blockers) == 1 else 'are'} satisfied."
    return "Pre-pilot gates satisfied — the shadow-mode pilot may start."


def production_status(approvable: bool, blockers: list[str]) -> str:
    """Describe whether production use remains blocked."""
    if not approvable:
        return "Not authorized — no approvable recommendation."
    if blockers:
        return f"Production blocked until {', '.join(blockers)} {'is' if len(blockers) == 1 else 'are'} satisfied."
    return "All conditions satisfied — production still requires accountable human approval."


# --------------------------------------------------------------------------- report assembly


def with_source(item: dict[str, Any]) -> dict[str, Any]:
    """Attach a ``file:Ls-Le`` label to a citation-bearing record."""
    return {**item, "source": format_source(item)}


def report_claim(claim: dict[str, Any]) -> dict[str, Any]:
    """Return a report-ready claim with derived status, labels, and severity alias."""
    return {
        **claim,
        "status": classify_claim(item["effect"] for item in claim["evidence"]),
        "severity": claim["materiality"],
        "claim_source": with_source(claim["claim_source"]),
        "evidence": [with_source(item) for item in claim["evidence"]],
    }


def report_controls(ledger: dict[str, Any]) -> list[dict[str, Any]]:
    """Return controls with derived outcomes, embedded citations, and closing conditions."""
    closing: dict[str, list[str]] = {}
    for condition in ledger["conditions"]:
        for ref in condition.get("closes_controls", []):
            closing.setdefault(ref, []).append(condition["id"])
    controls = []
    for control in ledger["controls"]:
        findings = [
            {"evidence_id": f["evidence_id"], "effect": f["effect"],
             **with_source(citation_fields(ledger["evidence"][f["evidence_id"]]))}
            for f in control["findings"] if f["evidence_id"] in ledger["evidence"]
        ]
        controls.append({
            **control,
            "requirement": with_source(control["requirement"]),
            "findings": findings,
            "outcome": assess_control([f["effect"] for f in control["findings"]], control["gaps"]),
            "closed_by": closing.get(control["id"], []),
        })
    return controls


def report_missing(ledger: dict[str, Any]) -> list[dict[str, Any]]:
    """Return missing-evidence entries with their statements of absence embedded."""
    return [
        {
            **entry,
            "citations": [
                {"evidence_id": ref, **with_source(citation_fields(ledger["evidence"][ref]))}
                for ref in entry["evidence_ids"] if ref in ledger["evidence"]
            ],
            "effect_on_claims": "Leaves related claims unverified; absence of evidence is not proof that a claim is false.",
        }
        for entry in ledger["missing_evidence"]
    ]


def build_report(claims: list[dict[str, Any]] | None = None, data_dir: Path = DATA_DIR,
                 satisfied: Iterable[str] = (), ledger: dict[str, Any] | None = None,
                 conditions: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Return the complete structured analysis used by the UI, MCP server, and tests.

    ``satisfied`` lists condition IDs a human has confirmed as met, so the gate
    logic can be exercised without editing the ledger.
    """
    ledger = LEDGER if ledger is None else ledger
    claims = CLAIMS if claims is None else claims
    conditions = ledger["conditions"] if conditions is None else conditions
    integrity = check_integrity(claims, data_dir, ledger)
    report_claims = [report_claim(item) for item in claims]
    controls = report_controls(ledger)
    decision = evaluate_decision(report_claims, controls, conditions, integrity["status"], satisfied)
    status_counts = Counter(item["status"] for item in report_claims)
    claim_count = len(report_claims)

    # Deep-copy so callers (tests, the long-running MCP server) can never mutate the ledger.
    return copy.deepcopy({
        "meta": {
            "case_id": "PBP-2026-001",
            "project": "ProofBeforePromise",
            "vendor": "TalentSignal AI (fictional)",
            "use_case": "AI-assisted applicant ranking",
            "evidence_sha256": integrity["evidence_sha256"],
            "ledger_sha256": integrity["ledger_sha256"],
            "evidence_fingerprint": f"evidence {integrity['evidence_sha256'][:12]}",
            "notice": "Decision support only. The final decision remains with accountable humans.",
        },
        "integrity": integrity,
        "executive_summary": executive_summary(decision),
        "metrics": {
            "claims": claim_count,
            "claims_reviewed": claim_count,
            "evidence_coverage_pct": round(sum(1 for item in report_claims if item["evidence"]) / claim_count * 100),
            "fully_substantiated_pct": round(status_counts.get("Supported", 0) / claim_count * 100),
            "citations_verified_pct": round(integrity["citations_verified"] / integrity["citations_checked"] * 100),
            "critical_gaps": sum(
                1 for item in report_claims
                if item["materiality"] == "Critical" and item["status"] in {"Contradicted", "Unsupported"}
            ),
            "conditions_before_pilot": sum(1 for c in conditions if c.get("phase") == "before_pilot"),
            "conditions_before_production": len(conditions),
            "missing_evidence": len(ledger["missing_evidence"]),
            "status_counts": dict(status_counts),
            "control_outcomes": dict(Counter(control["outcome"] for control in controls)),
        },
        "risk_assessment": [
            {"domain": "Fairness", "level": "Critical", "score": 92, "why": "Measured group gap and no independent audit."},
            {"domain": "Privacy", "level": "High", "score": 86, "why": "Contract permits telemetry use and retention exceeds policy."},
            {"domain": "Human oversight", "level": "High", "score": 84, "why": "Applicants may be filtered without meaningful review."},
            {"domain": "Explainability", "level": "High", "score": 79, "why": "No applicant-facing explanation or appeal path."},
            {"domain": "Security", "level": "Medium", "score": 61, "why": "Controls exist, but independent assurance is incomplete."},
        ],
        "claims": report_claims,
        "evidence_register": [with_source(citation_fields(item)) | {"evidence_id": eid, "party": ledger["sources"].get(item["file"], {}).get("party")}
                              for eid, item in ledger["evidence"].items()],
        "missing_evidence": report_missing(ledger),
        "policy_controls": controls,
        "perspectives": {
            "advocate": {
                "position": "Proceed with a tightly scoped pilot",
                "argument": "The product targets a real capacity problem, documents several technical controls, preserves a recruiter override, and has an initial speed signal worth testing.",
                "strongest_evidence": ADVOCATE_EVIDENCE,
            },
            "skeptic": {
                "position": "Do not deploy in production",
                "argument": "The most important promises are absolute but contradicted by the vendor's own documents. The proposed workflow can deny meaningful review to affected applicants.",
                "strongest_evidence": SKEPTIC_EVIDENCE,
            },
            "decision_officer": {
                "position": "Approve only a reversible, non-decisional pilot — after the data-use and retention gates",
                "argument": "The advocate establishes potential value; the skeptic establishes material unresolved risk. Conditions convert those disagreements into evidence gates, and live applicant data must not flow until data use and retention are fixed.",
            },
        },
        "decision": {
            **decision,
            "permitted": "60-day shadow-mode pilot",
            "permitted_scope": "A 60-day shadow-mode pilot where rankings cannot remove or deprioritize applicants, starting only after the pre-pilot gates are satisfied.",
            "prohibited_scope": "No pilot start before the pre-pilot gates pass, no autonomous rejection, no threshold-based exclusion, and no production use until all gates pass.",
            "policy_basis": with_source(ledger["conditional_approval_basis"]),
            "conditions": conditions,
            "stop_conditions": [
                "Any statistically meaningful adverse-impact signal above the agreed threshold.",
                "Evidence that customer data was used for model improvement without explicit opt-in.",
                "A security incident affecting applicant data.",
            ],
        },
        "vendor_questions": [
            "Provide subgroup selection-rate and error-rate results for the intended job families.",
            "Define exactly what telemetry is used for model improvement and how it is de-identified.",
            "Provide the raw data and methodology behind the 40% efficiency claim.",
            "Show how an applicant can understand and challenge a ranking.",
            "Provide current independent security assurance and deletion-test evidence.",
            "State the maximum period for notifying customers of a confirmed breach.",
        ],
        "limitations": [
            "The vendor and documents are fictional; the case demonstrates the workflow, not a real procurement conclusion.",
            "Evidence quality is assessed from supplied documents only; missing documents may change the result.",
            "Citations are verified verbatim against the evidence pack; verification proves a quote exists at the cited lines, not that it was interpreted correctly.",
            "Evidence effects in the ledger are analyst judgments; the engine derives statuses from them deterministically but cannot check the judgment itself.",
            "Confidence values are reviewer-assigned heuristics, not calibrated probabilities. Risk scores are prioritization aids, not legal conclusions.",
            "Policy-control outcomes measure the buyer's internal policy only; they are not legal compliance findings.",
            "A language model can misread context or overstate certainty; accountable reviewers must approve every final decision.",
        ],
        "methodology": [
            "Extract material vendor claims verbatim and cite where each was made.",
            "Register every supporting or conflicting excerpt with a stable evidence ID and verify it verbatim at its cited lines.",
            "Derive each claim status and policy-control outcome from evidence effects using fixed rules.",
            "Record missing evidence separately, distinguishing documented absence, unsupplied documents, and silence in the record.",
            "Apply decision rules R-01 to R-06 to set the recommendation and the pilot and production gates.",
            "Require human approval of the final recommendation.",
        ],
    })


def executive_summary(decision: dict[str, Any]) -> dict[str, Any]:
    """Summarize the decision in plain language, derived from the gate outcome."""
    return {
        "recommendation": decision["recommendation"],
        "risk_level": "High",
        "headline": "Promising efficiency, but the strongest trust claims do not survive evidence review.",
        "summary": (
            "Absolute claims about fairness, data use, compliance, and applicant explainability are contradicted or unsupported. "
            f"{decision['pilot_status']} {decision['production_status']}"
        ),
    }


if __name__ == "__main__":
    print(json.dumps(build_report(), indent=2))
