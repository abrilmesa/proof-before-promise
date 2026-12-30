#!/usr/bin/env python3
"""Dependency-free STDIO MCP server for the ProofBeforePromise engine.

Every tool is read-only and deterministic: it recomputes the assessment from
``data/`` and ``ledger/`` through ``engine.py`` and never writes anything.
Missing evidence is reported from the missing-evidence register; it is never
inferred or invented.

Protocol: newline-delimited JSON-RPC 2.0 on stdin/stdout. Only protocol
messages go to stdout; diagnostics go to stderr. Unknown tools and invalid
arguments are JSON-RPC errors (-32602); a valid call that finds nothing (for
example an unknown claim ID) is a tool result with ``isError: true``.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any, Callable

sys.path.insert(0, str(Path(__file__).resolve().parent))

import engine  # noqa: E402
from engine import build_report, load_sources, verify_citation  # noqa: E402

SERVER_NAME = "proof-before-promise"
SERVER_VERSION = "1.1.0"
SUPPORTED_PROTOCOL_VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")
MAX_CITED_LINES = 20
READ_ONLY = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}

INVALID_REQUEST, METHOD_NOT_FOUND, INVALID_PARAMS, INTERNAL_ERROR, PARSE_ERROR = -32600, -32601, -32602, -32603, -32700

ID_PATTERNS = {
    "claim_id": "^[Cc]-[0-9]{2}$",
    "evidence_id": "^[Ee]-[0-9]{3}$",
    "control_id": "^[Pp]-[0-9]{2}$",
    "condition_id": "^[Aa]-[0-9]{2}$",
}
SATISFIED = {
    "type": "array",
    "items": {"type": "string", "pattern": ID_PATTERNS["condition_id"]},
    "description": "Condition IDs a human has confirmed as met, e.g. [\"A-02\", \"A-04\"]. Read-only what-if; nothing is stored.",
}


class ToolInputError(ValueError):
    """Raised for an unknown tool or arguments that violate the tool's input schema."""


# --------------------------------------------------------------------------- tool catalogue


def tool(name: str, title: str, description: str, properties: dict[str, Any] | None = None,
         required: list[str] | None = None) -> dict[str, Any]:
    """Build one read-only tool definition."""
    return {
        "name": name,
        "title": title,
        "description": description,
        "inputSchema": {
            "type": "object",
            "properties": properties or {},
            "required": required or [],
            "additionalProperties": False,
        },
        "annotations": {"title": title, **READ_ONLY},
    }


def tool_definitions() -> list[dict[str, Any]]:
    return [
        tool("evaluate_case", "Evaluate case",
             "Return the complete, deterministic decision package for the fictional TalentSignal case: claims, evidence register, missing evidence, policy controls, decision, integrity, limitations.",
             {"satisfied_conditions": SATISFIED}),
        tool("get_claim", "Get claim",
             "Return one vendor claim with its verbatim source, derived status, every cited evidence item, and its missing-evidence entries.",
             {"claim_id": {"type": "string", "pattern": ID_PATTERNS["claim_id"], "description": "Stable ID such as C-03"}},
             ["claim_id"]),
        tool("list_evidence", "List evidence",
             "List the evidence register (E-001…): verbatim quote, file and lines, authoring party, and which claims, controls, and missing-evidence entries use each item.",
             {"party": {"type": "string", "enum": ["vendor", "buyer"], "description": "Filter by authoring party."}}),
        tool("list_claims", "List claims",
             "Summarize every material claim: verbatim wording, derived status, materiality, confidence, and evidence IDs.",
             {"status": {"type": "string", "enum": list(engine.STATUSES)},
              "materiality": {"type": "string", "enum": ["Critical", "High", "Medium", "Low"]}}),
        tool("get_evidence", "Get evidence",
             "Return one evidence item with the exact source lines it cites, its verbatim-verification result, and everything that relies on it.",
             {"evidence_id": {"type": "string", "pattern": ID_PATTERNS["evidence_id"], "description": "Stable ID such as E-009"}},
             ["evidence_id"]),
        tool("verify_citation", "Verify citation",
             "Check whether a quote appears verbatim (ignoring Markdown bold) starting on line_start and ending on line_end of a file in the evidence pack. Use before citing anything.",
             {"file": {"type": "string", "minLength": 1, "description": "Evidence file name, e.g. contract_terms.md"},
              "line_start": {"type": "integer", "minimum": 1},
              "line_end": {"type": "integer", "minimum": 1},
              "quote": {"type": "string", "minLength": 1}},
             ["file", "line_start", "line_end", "quote"]),
        tool("list_missing_evidence", "List missing evidence",
             "List evidence the decision needs but the record does not provide, with absence type, owner, requested evidence, impact, and gate. Absence of evidence is never proof that a claim is false.",
             {"absence_type": {"type": "string", "enum": sorted(engine.ABSENCE_TYPES)},
              "claim_id": {"type": "string", "pattern": ID_PATTERNS["claim_id"]}}),
        tool("list_policy_controls", "List policy controls",
             "List buyer-policy controls P-01…P-08 with verbatim requirement, findings, gaps, derived outcome (PASS/PARTIAL/FAIL/MISSING), and closing conditions.",
             {"outcome": {"type": "string", "enum": list(engine.CONTROL_OUTCOMES)},
              "control_id": {"type": "string", "pattern": ID_PATTERNS["control_id"]}}),
        tool("get_decision", "Get decision",
             "Return the recommendation, pilot and production gates, conditions, decision rules R-01…R-06, and which rules fired. Optionally simulate which conditions are satisfied (read-only).",
             {"satisfied_conditions": SATISFIED}),
        tool("check_integrity", "Check integrity",
             "Run the engine's citation and ledger-reference checks and the independent citation checker, and report both results with evidence fingerprints."),
    ]


# --------------------------------------------------------------------------- argument validation


def schema_errors(value: Any, schema: dict[str, Any], path: str) -> list[str]:
    """Validate the small JSON Schema subset used by the tool definitions."""
    kind = schema.get("type")
    checks = {
        "object": isinstance(value, dict),
        "array": isinstance(value, list),
        "string": isinstance(value, str),
        "integer": isinstance(value, int) and not isinstance(value, bool),
    }
    if kind in checks and not checks[kind]:
        return [f"{path} must be of type {kind}"]
    errors: list[str] = []
    if kind == "object":
        properties = schema.get("properties", {})
        errors += [f"{path}.{name} is required" for name in schema.get("required", []) if name not in value]
        if schema.get("additionalProperties") is False:
            errors += [f"{path}.{name} is not an allowed argument" for name in sorted(value) if name not in properties]
        for name, sub in properties.items():
            if name in value:
                errors += schema_errors(value[name], sub, f"{path}.{name}")
    if kind == "array":
        for index, item in enumerate(value):
            errors += schema_errors(item, schema.get("items", {}), f"{path}[{index}]")
    if kind == "string":
        if "enum" in schema and value not in schema["enum"]:
            errors.append(f"{path} must be one of {schema['enum']}")
        if "pattern" in schema and not re.match(schema["pattern"], value):
            errors.append(f"{path} does not match {schema['pattern']}")
        if len(value) < schema.get("minLength", 0):
            errors.append(f"{path} must not be empty")
    if kind == "integer" and value < schema.get("minimum", value):
        errors.append(f"{path} must be >= {schema['minimum']}")
    return errors


def validated_arguments(name: str, arguments: Any) -> dict[str, Any]:
    """Return arguments after checking the tool exists and the schema is satisfied."""
    definition = next((item for item in tool_definitions() if item["name"] == name), None)
    if definition is None:
        raise ToolInputError(f"Unknown tool: {name or '(missing)'}")
    arguments = {} if arguments is None else arguments
    errors = schema_errors(arguments, definition["inputSchema"], "arguments")
    if errors:
        raise ToolInputError(f"Invalid arguments for {name}: " + "; ".join(errors))
    return arguments


# --------------------------------------------------------------------------- helpers


def report_for(arguments: dict[str, Any]) -> dict[str, Any]:
    """Build the report, translating unknown condition IDs into an input error."""
    try:
        return build_report(satisfied=[s.upper() for s in arguments.get("satisfied_conditions", [])])
    except ValueError as exc:
        raise ToolInputError(str(exc)) from exc


def _claim_id(claim: dict[str, Any]) -> str:
    return str(claim.get("claim_id") or claim.get("id") or "").upper()


def _evidence_records(claim: dict[str, Any]) -> list[dict[str, Any]]:
    evidence = claim.get("evidence") or []
    return [evidence] if isinstance(evidence, dict) else list(evidence)


def evidence_usage(report: dict[str, Any]) -> dict[str, dict[str, list[Any]]]:
    """Map each evidence ID to the claims, controls, and missing entries that cite it."""
    usage: dict[str, dict[str, list[Any]]] = {
        item["evidence_id"]: {"claims": [], "controls": [], "missing_evidence": []} for item in report["evidence_register"]
    }
    for claim in report["claims"]:
        for item in claim["evidence"]:
            usage[item["evidence_id"]]["claims"].append({"id": claim["id"], "effect": item["effect"]})
    for control in report["policy_controls"]:
        for item in control["findings"]:
            usage[item["evidence_id"]]["controls"].append({"id": control["id"], "effect": item["effect"]})
    for entry in report["missing_evidence"]:
        for evidence_id in entry["evidence_ids"]:
            usage[evidence_id]["missing_evidence"].append(entry["id"])
    return usage


def not_found(kind: str, wanted: str, known: list[str]) -> dict[str, Any]:
    return {
        "content": [{"type": "text", "text": f"Unknown {kind}: {wanted}. Known IDs: {', '.join(known)}"}],
        "isError": True,
    }


# --------------------------------------------------------------------------- tool implementations


def evaluate_case(arguments: dict[str, Any]) -> dict[str, Any]:
    return report_for(arguments)


def get_claim(arguments: dict[str, Any]) -> dict[str, Any]:
    report = build_report()
    claim_id = arguments["claim_id"].upper()
    claim = next((item for item in report["claims"] if _claim_id(item) == claim_id), None)
    if claim is None:
        return not_found("claim_id", claim_id, [c["id"] for c in report["claims"]])
    records = _evidence_records(claim)
    missing = [entry for entry in report["missing_evidence"] if entry["id"] in claim.get("missing_evidence", [])]
    return {
        **claim,
        "claim_id": claim_id,
        "evidence": records[0] if records else {"source": "", "quote": "", "effect": ""},
        "all_evidence": records,
        "missing_evidence_entries": missing,
    }


def list_evidence(arguments: dict[str, Any]) -> dict[str, Any]:
    report = build_report()
    usage = evidence_usage(report)
    items = [
        {**item, "used_by": usage[item["evidence_id"]]}
        for item in report["evidence_register"]
        if "party" not in arguments or item["party"] == arguments["party"]
    ]
    return {"count": len(items), "evidence": items}


def list_claims(arguments: dict[str, Any]) -> dict[str, Any]:
    claims = [
        {
            "id": claim["id"], "claim": claim["claim"], "claim_source": claim["claim_source"]["source"],
            "category": claim["category"], "status": claim["status"], "materiality": claim["materiality"],
            "confidence": claim["confidence"], "evidence_ids": [e["evidence_id"] for e in claim["evidence"]],
            "missing_evidence": claim.get("missing_evidence", []),
        }
        for claim in build_report()["claims"]
        if arguments.get("status", claim["status"]) == claim["status"]
        and arguments.get("materiality", claim["materiality"]) == claim["materiality"]
    ]
    return {"count": len(claims), "claims": claims}


def get_evidence(arguments: dict[str, Any]) -> dict[str, Any]:
    report = build_report()
    evidence_id = arguments["evidence_id"].upper()
    item = next((e for e in report["evidence_register"] if e["evidence_id"] == evidence_id), None)
    if item is None:
        return not_found("evidence_id", evidence_id, [e["evidence_id"] for e in report["evidence_register"]])
    lines = load_sources()[item["file"]]
    reason = verify_citation(item, load_sources())
    return {
        **item,
        "cited_text": [{"line": n, "text": lines[n - 1]} for n in range(item["line_start"], item["line_end"] + 1)],
        "verified": reason is None,
        "verification_problem": reason,
        "used_by": evidence_usage(report)[evidence_id],
    }


def verify_citation_tool(arguments: dict[str, Any]) -> dict[str, Any]:
    sources = load_sources()
    citation = {key: arguments[key] for key in ("file", "line_start", "line_end", "quote")}
    if citation["line_end"] - citation["line_start"] + 1 > MAX_CITED_LINES:
        reason = f"line range spans more than {MAX_CITED_LINES} lines; cite the exact lines"
    else:
        reason = verify_citation(citation, sources)
    lines = sources.get(citation["file"], [])
    start, end = citation["line_start"], min(citation["line_end"], len(lines), citation["line_start"] + MAX_CITED_LINES - 1)
    return {
        "verified": reason is None,
        "problem": reason,
        "source": f"{citation['file']}:L{citation['line_start']}-L{citation['line_end']}",
        "cited_text": [{"line": n, "text": lines[n - 1]} for n in range(start, end + 1)] if 1 <= start <= len(lines) else [],
        "known_files": sorted(sources),
        "rule": "Verbatim match (ignoring Markdown bold) that starts on line_start and ends on line_end.",
    }


def list_missing_evidence(arguments: dict[str, Any]) -> dict[str, Any]:
    claim_id = arguments.get("claim_id", "").upper()
    entries = [
        entry for entry in build_report()["missing_evidence"]
        if arguments.get("absence_type", entry["absence_type"]) == entry["absence_type"]
        and (not claim_id or claim_id in entry["related_claims"])
    ]
    return {
        "count": len(entries),
        "missing_evidence": entries,
        "note": "Entries come only from ledger/missing_evidence.json. Absence of evidence leaves a claim unverified; it never proves the claim false.",
    }


def list_policy_controls(arguments: dict[str, Any]) -> dict[str, Any]:
    controls = build_report()["policy_controls"]
    control_id = arguments.get("control_id", "").upper()
    if control_id and control_id not in {c["id"] for c in controls}:
        return not_found("control_id", control_id, [c["id"] for c in controls])
    selected = [
        c for c in controls
        if (not control_id or c["id"] == control_id) and arguments.get("outcome", c["outcome"]) == c["outcome"]
    ]
    counts: dict[str, int] = {}
    for control in controls:
        counts[control["outcome"]] = counts.get(control["outcome"], 0) + 1
    return {"count": len(selected), "outcome_counts": counts, "controls": selected}


def get_decision(arguments: dict[str, Any]) -> dict[str, Any]:
    report = report_for(arguments)
    return {**report["decision"], "integrity_status": report["integrity"]["status"], "executive_summary": report["executive_summary"]}


def check_integrity(arguments: dict[str, Any]) -> dict[str, Any]:
    sys.path.insert(0, str(Path(__file__).resolve().parent / "scripts"))
    from verify_citations import verify_report  # noqa: E402 - scripts/ is not a package

    report = build_report()
    independent = verify_report(report)
    return {
        "status": "PASS" if report["integrity"]["status"] == "PASS" and not independent else "FAIL",
        "engine": report["integrity"],
        "independent_checker": {"status": "FAIL" if independent else "PASS", "failures": independent},
    }


HANDLERS: dict[str, Callable[[dict[str, Any]], dict[str, Any]]] = {
    "evaluate_case": evaluate_case,
    "get_claim": get_claim,
    "list_evidence": list_evidence,
    "list_claims": list_claims,
    "get_evidence": get_evidence,
    "verify_citation": verify_citation_tool,
    "list_missing_evidence": list_missing_evidence,
    "list_policy_controls": list_policy_controls,
    "get_decision": get_decision,
    "check_integrity": check_integrity,
}


def call_tool(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Run a tool and wrap its payload as an MCP tool result.

    Raises ToolInputError for an unknown tool or invalid arguments.
    """
    if name not in HANDLERS:
        raise ToolInputError(f"Unknown tool: {name or '(missing)'}")
    payload = HANDLERS[name](validated_arguments(name, arguments))
    if payload.get("isError") is True and "content" in payload:
        return payload
    return {
        "content": [{"type": "text", "text": json.dumps(payload, indent=2, ensure_ascii=False)}],
        "structuredContent": payload,
        "isError": False,
    }


# --------------------------------------------------------------------------- JSON-RPC


def success(request_id: Any, result: Any) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": request_id, "result": result}


def error(request_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message}}


def negotiate_version(requested: Any) -> str:
    return requested if requested in SUPPORTED_PROTOCOL_VERSIONS else SUPPORTED_PROTOCOL_VERSIONS[0]


def handle(message: Any) -> dict[str, Any] | None:
    """Return the JSON-RPC response for one message, or None for notifications."""
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0" or not isinstance(message.get("method"), str):
        request_id = message.get("id") if isinstance(message, dict) else None
        return error(request_id, INVALID_REQUEST, "Invalid JSON-RPC 2.0 request")
    method, request_id = message["method"], message.get("id")
    if "id" not in message:
        return None
    params = message.get("params") or {}
    if method == "initialize":
        return success(request_id, {
            "protocolVersion": negotiate_version(params.get("protocolVersion")),
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": SERVER_NAME, "title": "ProofBeforePromise", "version": SERVER_VERSION},
            "instructions": (
                "Read-only, evidence-first procurement analysis for a fictional hiring-AI case. "
                "Verify quotes with verify_citation before citing them; vendor-authored evidence is an assertion, not independent proof."
            ),
        })
    if method == "ping":
        return success(request_id, {})
    if method == "tools/list":
        return success(request_id, {"tools": tool_definitions()})
    if method == "tools/call":
        if not isinstance(params, dict):
            return error(request_id, INVALID_PARAMS, "params must be an object")
        try:
            return success(request_id, call_tool(str(params.get("name") or ""), params.get("arguments")))
        except ToolInputError as exc:
            return error(request_id, INVALID_PARAMS, str(exc))
    return error(request_id, METHOD_NOT_FOUND, f"Method not found: {method}")


def respond(line: str) -> dict[str, Any] | None:
    """Parse one input line and produce a response, never raising."""
    try:
        message = json.loads(line)
    except json.JSONDecodeError as exc:
        return error(None, PARSE_ERROR, f"Parse error: {exc.msg}")
    try:
        return handle(message)
    except Exception as exc:  # keep the protocol alive and report the failure
        print(f"internal error: {type(exc).__name__}: {exc}", file=sys.stderr)
        request_id = message.get("id") if isinstance(message, dict) else None
        return error(request_id, INTERNAL_ERROR, f"Internal error: {type(exc).__name__}")


def main() -> int:
    print(f"{SERVER_NAME} {SERVER_VERSION} MCP server ready on stdio", file=sys.stderr)
    for line in sys.stdin:
        if not line.strip():
            continue
        response = respond(line)
        if response is not None:
            print(json.dumps(response, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
