#!/usr/bin/env python3
"""Deterministic checks for the ProofBeforePromise decision package.

Default mode gates development. ``--release`` additionally fails when the
exported sample report is stale, and is meant for final packaging.
"""

from __future__ import annotations

import hashlib
import json
import sys
import zipfile
from collections import Counter
from datetime import date
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

from engine import build_report  # noqa: E402
from verify_citations import verify_report as verify_citations  # noqa: E402

SAMPLE_REPORT = PROJECT_ROOT / "artifacts" / "sample_report.json"
PACKAGING_EXCLUSIONS = (".DS_Store", "__pycache__/", ".git/", ".pyc")


REQUIRED_FILES = (
    "README.md",
    "CLAUDE.md",
    "PLAN.md",
    "PROJECT_BRIEF.md",
    "engine.py",
    "app.py",
    "mcp_server.py",
    ".mcp.json",
    ".claude/settings.json",
    ".claude/agents/advocate.md",
    ".claude/agents/claim-auditor.md",
    ".claude/agents/decision-officer.md",
    ".claude/agents/skeptic.md",  # renamed from devils-advocate.md in Phase 3A
    ".claude/skills/verify-analysis/SKILL.md",
    "hooks/block-main-push.py",
    "hooks/verify-before-stop.py",
    "data/vendor_pitch.md",
    "data/security_note.md",
    "data/contract_terms.md",
    "data/internal_policy.md",
    "data/model_card.md",
    "data/use_case.md",
    "ledger/sources.json",
    "ledger/evidence.json",
    "ledger/claims.json",
    "ledger/missing_evidence.json",
    "ledger/policy_controls.json",
    "ledger/conditions.json",
    "web/index.html",
    "web/styles.css",
    "web/app.js",
    "scripts/export_report.py",
    "artifacts/sample_report.json",
    "tests/test_app.py",
    "tests/test_engine.py",
    "tests/test_mcp_server.py",
    "tests/test_citation_integrity.py",
    "tests/test_decision_rules.py",
    "tests/test_hooks.py",
    "tests/test_guardrails.py",
    "tests/test_mcp_protocol.py",
    "tests/test_agents.py",
    "tests/required_tests.json",
    "scripts/verify_citations.py",
    "scripts/diff_guard.py",
    # Phase 5A: the stale pre-Claude Word write-up and its unbuildable script were removed, and the demo and
    # MyGrowthPlan files were renamed (demo-script.md -> demo_script.md, demo-checklist.md -> demo_shot_list.md,
    # mygrowthplan-description.md -> mygrowthplan_description.md). The PDF is now built from an HTML source.
    "submission/mygrowthplan_description.md",
    "submission/START_HERE.md",
    "submission/ProofBeforePromise_Writeup.pdf",
    "submission/writeup/ProofBeforePromise_Writeup.html",
    "submission/demo_script.md",
    "submission/demo_shot_list.md",
    "submission/SUBMISSION_CHECKLIST.md",
    "submission/screenshots/01-decision-first-screen.png",
    "submission/screenshots/03-claim-C-04-evidence-trail.png",
    "submission/screenshots/05-recorded-agent-run.png",
    "proof-before-promise-plugin/.claude-plugin/plugin.json",
    "proof-before-promise-plugin/hooks/hooks.json",
    "proof-before-promise-plugin/hooks/block-main-push.py",
    "proof-before-promise-plugin/hooks/verify-before-stop.py",
    "proof-before-promise-plugin/agents/claim-auditor.md",
    "proof-before-promise-plugin/agents/decision-officer.md",
    # Phase 3B: stale plugin devils-advocate.md replaced by the synced advocate and skeptic.
    "proof-before-promise-plugin/agents/advocate.md",
    "proof-before-promise-plugin/agents/skeptic.md",
    "proof-before-promise-plugin/skills/verify-analysis/SKILL.md",
    "proof-before-promise-plugin/.mcp.json",
    "tests/test_plugin_sync.py",
    "tests/test_run_record.py",
    "scripts/run_record.py",
    # Phase 3C: self-contained plugin (bundled evidence and ledger are covered by verify_plugin_sync).
    "proof-before-promise-plugin/LICENSE",
    "proof-before-promise-plugin/README.md",
    "proof-before-promise-plugin/runtime/mcp_server.py",
    "proof-before-promise-plugin/runtime/engine.py",
    "proof-before-promise-plugin/runtime/scripts/verify_citations.py",
    "scripts/sync_plugin.py",
    "scripts/plugin_live_check.py",
    "tests/test_plugin_portability.py",
    # Phase 3D: catalog icon, its vector source, generator, and tests.
    "proof-before-promise-plugin/assets/icon.png",
    "proof-before-promise-plugin/assets/icon.svg",
    "scripts/plugin_icon.py",
    "tests/test_plugin_icon.py",
    # Phase 4A: decision-room dashboard UX and accessibility.
    "web/icon.svg",
    "scripts/dashboard_browser_check.py",
    "tests/test_web_ux.py",
    # Phase 4B: review fixes, DevTools browser checks, and release freshness checks.
    "scripts/cdp_client.py",
    "tests/test_cdp_client.py",
    "tests/test_web_review.py",
    "tests/test_release_checks.py",
    # Phase 5A: submission builders and their tests.
    "scripts/build_writeup.py",
    "scripts/build_submission.py",
    "scripts/capture_screenshots.py",
    "tests/test_submission_package.py",
    # Phase 5B: privacy-safe, verifiably redacted distribution.
    "tests/test_distribution_redaction.py",
)

# "missing information" is required by CLAUDE.md and PROJECT_BRIEF.md; the
# original verifier wrongly rejected it.
ALLOWED_STATUSES = {
    "supported",
    "partially supported",
    "unsupported",
    "contradicted",
    "missing information",
}
ALLOWED_SEVERITIES = {"critical", "high", "medium", "low"}


def normalized_status(value: object) -> str:
    """Normalize display labels and legacy snake_case status values."""
    return str(value or "").strip().replace("_", " ").casefold()


def record_id(record: dict, legacy_key: str) -> object:
    """Read the current id field while remaining compatible with old exports."""
    return record.get("id") or record.get(legacy_key)


def evidence_records(claim: dict) -> list[dict]:
    """Return evidence as a list for current and legacy report shapes."""
    evidence = claim.get("evidence", [])
    if isinstance(evidence, dict):
        return [evidence]
    if isinstance(evidence, list):
        return evidence
    return []


def require(condition: bool, message: str, failures: list[str]) -> None:
    if not condition:
        failures.append(message)


def evidence_pack_digest() -> str:
    """Recompute the evidence-pack digest independently of the engine."""
    digest = hashlib.sha256()
    for path in sorted((PROJECT_ROOT / "data").glob("*.md")):
        digest.update(path.name.encode("utf-8") + b"\0")
        digest.update(path.read_bytes() + b"\0")
    return digest.hexdigest()


def serialized(report: dict) -> str:
    """Serialize exactly as scripts/export_report.py does."""
    return json.dumps(report, indent=2) + "\n"


def verify_integrity(report: dict, failures: list[str]) -> None:
    """Fail on any unverifiable citation, by both the engine and an independent check."""
    for problem in verify_citations(report):
        failures.append(f"Citation integrity: {problem}")
    integrity = report.get("integrity", {})
    require(
        integrity.get("status") == "PASS",
        f"Engine integrity status is {integrity.get('status')!r}: {integrity.get('failures')}",
        failures,
    )
    require(
        report.get("meta", {}).get("evidence_sha256") == evidence_pack_digest(),
        "meta.evidence_sha256 does not match the evidence pack on disk",
        failures,
    )


def verify_reproducibility(report: dict, failures: list[str]) -> None:
    """Fail when the report embeds the run date or differs between runs."""
    text = serialized(report)
    require(
        date.today().isoformat() not in text,
        "Report embeds today's date, so reruns on another day would differ",
        failures,
    )
    require(
        serialized(build_report()) == serialized(build_report()),
        "Two consecutive engine runs produced different reports",
        failures,
    )


def verify_packaging(failures: list[str], submission_dir: Path = PROJECT_ROOT / "submission") -> None:
    """Fail when a submission archive contains OS, cache, or VCS files."""
    for archive in sorted(submission_dir.glob("*.zip")):
        with zipfile.ZipFile(archive) as bundle:
            junk = [
                name for name in bundle.namelist()
                if any(marker in name for marker in PACKAGING_EXCLUSIONS)
            ]
        require(not junk, f"{archive.name} contains excluded files: {junk[:5]}", failures)


ARCHIVE_ROOT = "ProofBeforePromise/"


def archive_problems(submission_dir: Path = PROJECT_ROOT / "submission", project_root: Path = PROJECT_ROOT,
                     required: tuple[str, ...] = REQUIRED_FILES) -> list[str]:
    """Explain how each submission archive differs from the working tree (release check).

    Every archived file must still exist and be byte-identical to the working tree, and
    every required file (other than the submission archives themselves) must be archived.

    Phase 5B: for this project, "byte-identical to the working tree" means identical to the
    declared privacy-safe distribution (scripts/build_submission.py). That is the tree itself,
    except the four declared reports, which must equal the tree with exactly the declared
    project-root substitution, plus the generated DISTRIBUTION_REDACTIONS.json. Nothing else
    is exempt, and the full distribution check (manifest hashes, privacy scan) also runs.
    """
    import build_submission  # scripts/ is already on sys.path

    problems = []
    if (project_root / ".git").exists() and not list(submission_dir.glob("*.zip")):
        problems.append("no submission ZIP in submission/; run `python3 scripts/build_submission.py`")
    distribution: dict[str, bytes] = {}
    if project_root.resolve() == PROJECT_ROOT.resolve():
        try:
            distribution = build_submission.distribution_files(project_root)
        except build_submission.DistributionError as error:
            problems.append(f"the declared distribution cannot be built: {error}")
    for archive in sorted(submission_dir.glob("*.zip")):
        with zipfile.ZipFile(archive) as bundle:
            members = {name[len(ARCHIVE_ROOT):]: name for name in bundle.namelist()
                       if name.startswith(ARCHIVE_ROOT) and not name.endswith("/")}

            def expected(rel: str) -> bytes | None:
                if rel in distribution:
                    return distribution[rel]
                return (project_root / rel).read_bytes() if (project_root / rel).is_file() else None

            changed = [rel for rel, name in sorted(members.items())
                       if expected(rel) is not None and bundle.read(name) != expected(rel)]
        gone = [rel for rel in sorted(members) if expected(rel) is None]
        absent = [rel for rel in required if rel not in members]
        for label, items in (("differ from the working tree", changed), ("no longer exist", gone),
                             ("required files are missing from the archive", absent)):
            if items:
                problems.append(f"{archive.name}: {len(items)} {label}: {items[:6]}")
        if distribution:
            problems += [f"{archive.name}: {problem}" for problem in build_submission.verify_distribution(archive, project_root)]
    return problems


def live_check_problems(runs_dir: Path = PROJECT_ROOT / "runs",
                        plugin_dir: Path = PROJECT_ROOT / "proof-before-promise-plugin") -> list[str]:
    """Explain which saved live plugin checks were recorded against a different plugin (release check)."""
    from plugin_live_check import tree_digest  # scripts/ is already on sys.path

    current = tree_digest(plugin_dir, skip=())
    problems = []
    for evidence in sorted(runs_dir.glob("*/live-check.json")):
        recorded = json.loads(evidence.read_text(encoding="utf-8"))["digests_after"]["plugin_sha256"]
        if recorded != current:
            problems.append(f"{evidence.parent.name}/live-check.json was recorded against a different plugin; "
                            "re-run `python3 scripts/plugin_live_check.py --out ...` before packaging")
    return problems


def verify_plugin_sync(failures: list[str]) -> None:
    """Fail when the plugin no longer matches what the canonical project files generate."""
    from sync_plugin import drift  # scripts/ is already on sys.path

    for problem in drift():
        failures.append(f"Plugin drift: {problem} (run `python3 scripts/sync_plugin.py`)")


def sample_report_problem(report: dict) -> str | None:
    """Explain why artifacts/sample_report.json is stale, or return None."""
    if not SAMPLE_REPORT.is_file():
        return "artifacts/sample_report.json is missing"
    if SAMPLE_REPORT.read_text(encoding="utf-8") != serialized(report):
        return (
            "artifacts/sample_report.json is stale; run "
            "`python3 scripts/export_report.py` before packaging"
        )
    return None


def expected_claim_status(effects: list[str]) -> str:
    """Independent re-statement of the claim-status rule in engine.classify_claim."""
    if "contradicts" in effects:
        return "Contradicted"
    if "supports" in effects and not {"weakens", "partially_supports"} & set(effects):
        return "Supported"
    if {"supports", "partially_supports"} & set(effects):
        return "Partially supported"
    return "Unsupported" if effects else "Missing information"


def expected_control_outcome(effects: list[str], gaps: list[str]) -> str:
    """Independent re-statement of the control rule in engine.assess_control."""
    if "conflicts" in effects:
        return "FAIL"
    if "meets" in effects and "partially_meets" not in effects and not gaps:
        return "PASS"
    if {"meets", "partially_meets"} & set(effects):
        return "PARTIAL"
    return "MISSING"


def verify_derivations(report: dict, failures: list[str]) -> None:
    """Fail when a reported status or outcome is not what the evidence rules produce."""
    for claim in report.get("claims", []):
        expected = expected_claim_status([item.get("effect") for item in claim.get("evidence", [])])
        require(
            claim.get("status") == expected,
            f"{claim.get('id')}: status {claim.get('status')!r} does not follow from its evidence ({expected!r})",
            failures,
        )
    contradicted = [c for c in report.get("claims", []) if c.get("status") == "Contradicted"]
    require(bool(contradicted), "No claim is Contradicted; the brief requires surfacing a contradiction", failures)
    for claim in report.get("claims", []):
        if "completely unbiased" in str(claim.get("claim", "")).lower():
            require(
                claim.get("status") in {"Contradicted", "Unsupported"},
                f"{claim.get('id')}: the 'completely unbiased' claim must be flagged",
                failures,
            )
    for control in report.get("policy_controls", []):
        expected = expected_control_outcome([f.get("effect") for f in control.get("findings", [])], control.get("gaps", []))
        require(
            control.get("outcome") == expected,
            f"{control.get('id')}: outcome {control.get('outcome')!r} does not follow from its findings ({expected!r})",
            failures,
        )


def verify_missing_evidence(report: dict, failures: list[str]) -> None:
    """Fail when the missing-evidence register is absent or incomplete."""
    entries = report.get("missing_evidence", [])
    require(bool(entries), "The missing-evidence register is empty", failures)
    for entry in entries:
        prefix = entry.get("id") or "missing-evidence entry"
        for field in ("artifact", "why_it_matters", "owner", "requested_evidence", "impact"):
            require(bool(str(entry.get(field) or "").strip()), f"{prefix}: missing {field}", failures)
        absence = entry.get("absence_type")
        require(absence in {"documented_absence", "not_supplied", "not_in_record"}, f"{prefix}: invalid absence_type {absence!r}", failures)
        if absence in {"documented_absence", "not_supplied"}:
            require(bool(entry.get("citations")), f"{prefix}: {absence} must cite the statement of absence", failures)


def verify_controls_and_gates(report: dict, failures: list[str]) -> None:
    """Fail when controls, conditions, or pilot gates break the decision rules."""
    controls = report.get("policy_controls", [])
    require(bool(controls), "The policy/control matrix is empty", failures)
    for control in controls:
        require(control.get("outcome") in {"PASS", "PARTIAL", "FAIL", "MISSING"}, f"{control.get('id')}: invalid outcome", failures)
        if control.get("outcome") != "PASS":
            require(bool(control.get("closed_by")), f"{control.get('id')}: non-PASS control has no closing condition", failures)

    decision = report.get("decision", {})
    conditions = decision.get("conditions", [])
    for condition in conditions:
        prefix = condition.get("id") or "condition"
        require(bool(str(condition.get("acceptance_criterion") or "").strip()), f"{prefix}: missing acceptance_criterion", failures)
        require(bool(str(condition.get("deadline") or "").strip()), f"{prefix}: missing deadline", failures)
        require(condition.get("phase") in {"before_pilot", "before_production"}, f"{prefix}: invalid phase", failures)

    # Agreed business decision: data-use (P-06) and retention (P-05) gates come before the pilot.
    titles = {c.get("id"): str(c.get("title", "")).lower() for c in controls}
    for keyword in ("model improvement", "retention"):
        gating = [
            c for c in conditions
            if any(keyword in titles.get(ref, "") for ref in c.get("closes_controls", []))
        ]
        require(bool(gating), f"No condition closes the {keyword} control", failures)
        require(
            all(c.get("phase") == "before_pilot" for c in gating),
            f"The {keyword} gate must be satisfied before the pilot starts",
            failures,
        )

    satisfied = set(decision.get("satisfied_conditions", []))
    pending = [c.get("id") for c in conditions if c.get("phase") == "before_pilot" and c.get("id") not in satisfied]
    require(decision.get("pilot_blocked_by") == pending, "pilot_blocked_by does not match unsatisfied pre-pilot conditions", failures)
    require(not (pending and decision.get("pilot_may_start")), "The pilot is marked startable while pre-pilot gates are open", failures)
    require(bool(decision.get("policy_basis")), "The decision does not cite its policy basis for conditional approval", failures)


def verify(report: dict | None = None) -> list[str]:
    failures: list[str] = []
    report = build_report() if report is None else report

    for relative_path in REQUIRED_FILES:
        require(
            (PROJECT_ROOT / relative_path).is_file(),
            f"Missing required artifact: {relative_path}",
            failures,
        )

    meta = report.get("meta", {})
    require(meta.get("case_id"), "Report needs a stable case_id", failures)
    require(
        "fictional" in str(meta.get("vendor", "")).lower()
        or "fictional" in str(meta.get("notice", "")).lower(),
        "The fictional-vendor disclosure is missing",
        failures,
    )

    claims = report.get("claims", [])
    metrics = report.get("metrics", {})
    require(bool(claims), "The report contains no claims", failures)
    require(
        metrics.get("claims_reviewed") == len(claims),
        "claims_reviewed does not match the claim list",
        failures,
    )

    ids = [record_id(claim, "claim_id") for claim in claims]
    require(len(ids) == len(set(ids)), "Claim IDs are not unique", failures)

    status_counts = Counter(claim.get("status") for claim in claims)
    require(
        dict(status_counts) == metrics.get("status_counts"),
        "status_counts does not match the claim records",
        failures,
    )

    for index, claim in enumerate(claims, start=1):
        claim_identifier = record_id(claim, "claim_id")
        prefix = claim_identifier or f"claim #{index}"
        require(bool(claim_identifier), f"{prefix}: missing claim id", failures)
        require(bool(claim.get("claim")), f"{prefix}: missing claim text", failures)
        require(
            normalized_status(claim.get("status")) in ALLOWED_STATUSES,
            f"{prefix}: invalid status {claim.get('status')!r}",
            failures,
        )
        require(bool(claim.get("severity")), f"{prefix}: missing severity", failures)
        require(
            str(claim.get("severity", "")).casefold() in ALLOWED_SEVERITIES,
            f"{prefix}: invalid severity {claim.get('severity')!r}",
            failures,
        )
        require(bool(claim.get("confidence")), f"{prefix}: missing confidence", failures)
        confidence = claim.get("confidence")
        require(
            isinstance(confidence, (int, float)) and not isinstance(confidence, bool) and 0 < confidence <= 1,
            f"{prefix}: confidence must be a number in (0, 1], got {confidence!r}",
            failures,
        )
        evidence = evidence_records(claim)
        require(bool(evidence), f"{prefix}: missing evidence", failures)
        for evidence_index, record in enumerate(evidence, start=1):
            evidence_prefix = f"{prefix} evidence #{evidence_index}"
            require(bool(record.get("source")), f"{evidence_prefix}: missing source", failures)
            require(bool(record.get("quote")), f"{evidence_prefix}: missing quote", failures)
            require(bool(record.get("effect")), f"{evidence_prefix}: missing effect", failures)

    decision = report.get("decision", {})
    recommendation = str(decision.get("recommendation", "")).lower()
    require(
        "condition" in recommendation,
        "The decision must remain conditional",
        failures,
    )
    require(
        "shadow" in str(decision.get("permitted_scope", "")).lower(),
        "The permitted scope must remain shadow-only",
        failures,
    )
    require(
        bool(decision.get("prohibited_scope")),
        "The prohibited scope must be explicit",
        failures,
    )

    conditions = decision.get("conditions", [])
    require(bool(conditions), "The decision has no conditions", failures)
    condition_ids = [record_id(condition, "condition_id") for condition in conditions]
    require(
        len(condition_ids) == len(set(condition_ids)),
        "Condition IDs are not unique",
        failures,
    )
    for condition in conditions:
        condition_identifier = record_id(condition, "condition_id")
        prefix = condition_identifier or "condition"
        require(
            bool(condition.get("condition") or condition.get("action")),
            f"{prefix}: missing condition text",
            failures,
        )
        require(bool(condition.get("owner")), f"{prefix}: missing owner", failures)
        require(
            bool(condition.get("evidence_required")),
            f"{prefix}: missing evidence_required",
            failures,
        )

    require(
        bool(report.get("limitations")),
        "The report must state its limitations",
        failures,
    )
    require(
        bool(report.get("methodology")),
        "The report must explain its methodology",
        failures,
    )
    verify_integrity(report, failures)
    verify_derivations(report, failures)
    verify_missing_evidence(report, failures)
    verify_controls_and_gates(report, failures)
    verify_reproducibility(report, failures)
    verify_packaging(failures)
    verify_plugin_sync(failures)
    return failures


def main(argv: list[str]) -> int:
    release = "--release" in argv
    report = build_report()
    failures = verify(report)
    stale = sample_report_problem(report)
    if stale and release:
        failures.append(stale)
    # Release-only freshness checks: the package a judge opens must match the code that was verified.
    release_only = archive_problems() + live_check_problems()
    if release:
        failures.extend(release_only)

    if failures:
        print("FAIL — submission verification found problems:")
        for failure in failures:
            print(f"- {failure}")
        return 1

    integrity = report["integrity"]
    print("PASS — deterministic submission checks succeeded.")
    print(
        "Evidence: required artifacts, claim schema, metric consistency, conditional scope, limitations, "
        f"{integrity['citations_verified']}/{integrity['citations_checked']} verbatim citations, "
        "rule-derived statuses and control outcomes, missing-evidence register, pre-pilot gates, "
        "reproducible output, clean packaging, and a plugin in sync with its canonical sources verified."
    )
    if stale:
        print(f"WARNING (fails under --release): {stale}")
    for problem in release_only:
        print(f"WARNING (fails under --release): {problem}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
