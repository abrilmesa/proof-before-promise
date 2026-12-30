"""Protocol, traceability, determinism, and read-only tests for the MCP server."""

import hashlib
import json
import re
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import mcp_server  # noqa: E402
from engine import LEDGER  # noqa: E402
from mcp_server import call_tool, handle, respond, tool_definitions  # noqa: E402

VALID_CALLS = {
    "evaluate_case": {},
    "get_claim": {"claim_id": "C-04"},
    "list_evidence": {"party": "vendor"},
    "list_claims": {"status": "Contradicted"},
    "get_evidence": {"evidence_id": "E-009"},
    "verify_citation": {"file": "model_card.md", "line_start": 13, "line_end": 13,
                        "quote": "No independent fairness audit or external validation has been completed."},
    "list_missing_evidence": {"absence_type": "not_in_record"},
    "list_policy_controls": {"outcome": "PASS"},
    "get_decision": {"satisfied_conditions": ["A-02"]},
    "check_integrity": {},
}


def rpc(request_id, method, params=None):
    message = {"jsonrpc": "2.0", "id": request_id, "method": method}
    if params is not None:
        message["params"] = params
    return message


def call(name, arguments=None):
    return handle(rpc(1, "tools/call", {"name": name, "arguments": arguments or {}}))


def tree_digest() -> str:
    digest = hashlib.sha256()
    for path in sorted([*ROOT.glob("data/*.md"), *ROOT.glob("ledger/*.json"), ROOT / "engine.py"]):
        digest.update(path.name.encode() + path.read_bytes())
    return digest.hexdigest()


class StdioSessionTests(unittest.TestCase):
    def test_full_session_keeps_stdout_pure_json_rpc(self):
        lines = [
            rpc(1, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "0"}}),
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            rpc(2, "tools/list"),
            rpc(3, "tools/call", {"name": "get_claim", "arguments": {"claim_id": "C-01"}}),
            rpc(4, "tools/call", {"name": "no_such_tool", "arguments": {}}),
            rpc(5, "ping"),
        ]
        stdin = "\n".join(json.dumps(line) for line in lines) + "\nnot json\n"
        result = subprocess.run([sys.executable, str(ROOT / "mcp_server.py")], input=stdin,
                                capture_output=True, text=True, timeout=60, cwd=ROOT)
        responses = [json.loads(line) for line in result.stdout.splitlines()]
        self.assertTrue(all(r["jsonrpc"] == "2.0" for r in responses))
        self.assertEqual([r["id"] for r in responses], [1, 2, 3, 4, 5, None])
        self.assertEqual(responses[0]["result"]["protocolVersion"], "2025-06-18")
        self.assertEqual(len(responses[1]["result"]["tools"]), 10)
        self.assertFalse(responses[2]["result"]["isError"])
        self.assertEqual(responses[3]["error"]["code"], -32602)
        self.assertEqual(responses[5]["error"]["code"], -32700)
        self.assertIn("MCP server ready", result.stderr)

    def test_server_starts_from_any_working_directory(self):
        result = subprocess.run([sys.executable, str(ROOT / "mcp_server.py")], input=json.dumps(rpc(1, "ping")) + "\n",
                                capture_output=True, text=True, timeout=60, cwd="/")
        self.assertEqual(json.loads(result.stdout)["result"], {})


class HandshakeTests(unittest.TestCase):
    def test_initialize_negotiates_supported_version(self):
        for version in mcp_server.SUPPORTED_PROTOCOL_VERSIONS:
            result = handle(rpc(1, "initialize", {"protocolVersion": version}))["result"]
            self.assertEqual(result["protocolVersion"], version)

    def test_initialize_falls_back_to_latest_for_unknown_version(self):
        result = handle(rpc(1, "initialize", {"protocolVersion": "1999-01-01"}))["result"]
        self.assertEqual(result["protocolVersion"], mcp_server.SUPPORTED_PROTOCOL_VERSIONS[0])

    def test_initialize_declares_tools_capability_and_instructions(self):
        result = handle(rpc(1, "initialize", {}))["result"]
        self.assertEqual(result["capabilities"], {"tools": {"listChanged": False}})
        self.assertIn("verify_citation", result["instructions"])

    def test_invalid_requests_return_structured_errors(self):
        self.assertEqual(handle({"id": 1, "method": "ping"})["error"]["code"], -32600)
        self.assertEqual(handle([rpc(1, "ping")])["error"]["code"], -32600)
        self.assertEqual(handle(rpc(1, "resources/list"))["error"]["code"], -32601)
        self.assertEqual(respond("{broken")["error"]["code"], -32700)
        self.assertEqual(handle(rpc(1, "tools/call", ["get_claim"]))["error"]["code"], -32602)


class ToolDiscoveryTests(unittest.TestCase):
    def test_every_tool_is_annotated_read_only_and_closed_world(self):
        for definition in tool_definitions():
            annotations = definition["annotations"]
            self.assertTrue(annotations["readOnlyHint"], definition["name"])
            self.assertFalse(annotations["destructiveHint"], definition["name"])
            self.assertTrue(annotations["idempotentHint"], definition["name"])
            self.assertFalse(annotations["openWorldHint"], definition["name"])

    def test_every_tool_has_a_strict_schema_and_a_handler(self):
        for definition in tool_definitions():
            self.assertFalse(definition["inputSchema"]["additionalProperties"], definition["name"])
            self.assertIn(definition["name"], mcp_server.HANDLERS)
            self.assertGreater(len(definition["description"]), 40)
        self.assertEqual(set(VALID_CALLS), {d["name"] for d in tool_definitions()})


class ToolCallTests(unittest.TestCase):
    def test_every_tool_succeeds_with_valid_arguments(self):
        for name, arguments in VALID_CALLS.items():
            with self.subTest(tool=name):
                result = call(name, arguments)["result"]
                self.assertFalse(result["isError"])
                self.assertIsInstance(result["structuredContent"], dict)
                self.assertEqual(json.loads(result["content"][0]["text"]), result["structuredContent"])

    def test_invalid_arguments_are_rejected_with_reasons(self):
        cases = {
            ("get_claim", json.dumps({})): "claim_id is required",
            ("get_claim", json.dumps({"claim_id": 3})): "must be of type string",
            ("get_claim", json.dumps({"claim_id": "C-1; rm"})): "does not match",
            ("get_claim", json.dumps({"claim_id": "C-01", "extra": True})): "not an allowed argument",
            ("list_claims", json.dumps({"status": "Probably fine"})): "must be one of",
            ("verify_citation", json.dumps({"file": "x.md", "line_start": 0, "line_end": 1, "quote": "q"})): "must be >= 1",
            ("get_decision", json.dumps({"satisfied_conditions": ["A-99"]})): "Unknown condition IDs",
            ("evaluate_case", json.dumps({"satisfied_conditions": "A-02"})): "must be of type array",
        }
        for (name, arguments), expected in cases.items():
            with self.subTest(tool=name, arguments=arguments):
                response = call(name, json.loads(arguments))
                self.assertEqual(response["error"]["code"], -32602)
                self.assertIn(expected, response["error"]["message"])

    def test_arguments_must_be_an_object(self):
        response = handle(rpc(1, "tools/call", {"name": "get_claim", "arguments": ["C-01"]}))
        self.assertEqual(response["error"]["code"], -32602)

    def test_unknown_tool_is_a_protocol_error(self):
        response = call("delete_evidence", {})
        self.assertEqual(response["error"]["code"], -32602)
        self.assertIn("Unknown tool", response["error"]["message"])

    def test_unknown_entities_are_tool_errors_listing_valid_ids(self):
        for name, arguments in (("get_claim", {"claim_id": "C-99"}), ("get_evidence", {"evidence_id": "E-999"}),
                                ("list_policy_controls", {"control_id": "P-99"})):
            with self.subTest(tool=name):
                result = call_tool(name, arguments)
                self.assertTrue(result["isError"])
                self.assertIn("Known IDs", result["content"][0]["text"])

    def test_internal_error_is_reported_without_crashing(self):
        with mock.patch.dict(mcp_server.HANDLERS, {"check_integrity": mock.Mock(side_effect=RuntimeError("boom"))}):
            response = respond(json.dumps(rpc(9, "tools/call", {"name": "check_integrity"})))
        self.assertEqual(response["error"]["code"], -32603)
        self.assertEqual(response["id"], 9)


class TraceabilityTests(unittest.TestCase):
    def test_evidence_register_matches_ledger_exactly(self):
        payload = call_tool("list_evidence")["structuredContent"]
        self.assertEqual([e["evidence_id"] for e in payload["evidence"]], list(LEDGER["evidence"]))
        for item in payload["evidence"]:
            self.assertEqual(item["quote"], LEDGER["evidence"][item["evidence_id"]]["quote"])

    def test_every_register_item_verifies_through_the_tool(self):
        for evidence_id, item in LEDGER["evidence"].items():
            with self.subTest(evidence_id=evidence_id):
                result = call_tool("verify_citation", {k: item[k] for k in ("file", "line_start", "line_end", "quote")})
                self.assertTrue(result["structuredContent"]["verified"])

    def test_fabricated_or_misplaced_quotes_do_not_verify(self):
        fabricated = call_tool("verify_citation", {"file": "model_card.md", "line_start": 11, "line_end": 11, "quote": "The model is unbiased."})
        misplaced = call_tool("verify_citation", {"file": "security_note.md", "line_start": 9, "line_end": 9,
                                                  "quote": "A SOC 2 Type II examination is planned, but no current report is available."})
        unknown = call_tool("verify_citation", {"file": "../engine.py", "line_start": 1, "line_end": 1, "quote": "import"})
        too_wide = call_tool("verify_citation", {"file": "model_card.md", "line_start": 1, "line_end": 21, "quote": "No independent"})
        for result in (fabricated, misplaced, unknown, too_wide):
            self.assertFalse(result["structuredContent"]["verified"])
            self.assertTrue(result["structuredContent"]["problem"])

    def test_get_evidence_returns_exact_source_lines(self):
        payload = call_tool("get_evidence", {"evidence_id": "e-016"})["structuredContent"]
        self.assertTrue(payload["verified"])
        self.assertEqual(payload["cited_text"][0]["line"], 13)
        self.assertIn(payload["quote"], payload["cited_text"][0]["text"])
        self.assertIn({"id": "P-05", "effect": "conflicts"}, payload["used_by"]["controls"])

    def test_missing_evidence_comes_only_from_the_register(self):
        payload = call_tool("list_missing_evidence")["structuredContent"]
        self.assertEqual([e["id"] for e in payload["missing_evidence"]], [e["id"] for e in LEDGER["missing_evidence"]])
        self.assertIn("never proves the claim false", payload["note"])
        by_claim = call_tool("list_missing_evidence", {"claim_id": "C-06"})["structuredContent"]
        self.assertEqual([e["id"] for e in by_claim["missing_evidence"]], ["M-08"])
        self.assertEqual(by_claim["missing_evidence"][0]["citations"], [])

    def test_claim_with_no_missing_evidence_reports_none_instead_of_inventing(self):
        payload = call_tool("get_claim", {"claim_id": "C-05"})["structuredContent"]
        self.assertEqual(payload["missing_evidence_entries"], [])

    def test_decision_tool_reflects_pre_pilot_gates(self):
        blocked = call_tool("get_decision")["structuredContent"]
        opened = call_tool("get_decision", {"satisfied_conditions": ["a-02", "A-04"]})["structuredContent"]
        self.assertEqual(blocked["pilot_blocked_by"], ["A-02", "A-04"])
        self.assertFalse(blocked["pilot_may_start"])
        self.assertTrue(opened["pilot_may_start"])
        self.assertEqual(opened["recommendation"], "APPROVE WITH CONDITIONS")
        self.assertEqual([r["id"] for r in blocked["rules"]], ["R-01", "R-02", "R-03", "R-04", "R-05", "R-06"])

    def test_policy_controls_and_integrity_tools(self):
        controls = call_tool("list_policy_controls")["structuredContent"]
        self.assertEqual(controls["outcome_counts"], {"FAIL": 7, "PASS": 1})
        single = call_tool("list_policy_controls", {"control_id": "p-06"})["structuredContent"]
        self.assertEqual([c["id"] for c in single["controls"]], ["P-06"])
        integrity = call_tool("check_integrity")["structuredContent"]
        self.assertEqual(integrity["status"], "PASS")
        self.assertEqual(integrity["independent_checker"]["failures"], [])


class DeterminismAndReadOnlyTests(unittest.TestCase):
    def test_every_tool_is_deterministic(self):
        for name, arguments in VALID_CALLS.items():
            with self.subTest(tool=name):
                first = call(name, arguments)["result"]["content"][0]["text"]
                self.assertEqual(first, call(name, arguments)["result"]["content"][0]["text"])

    def test_tools_do_not_modify_evidence_ledger_or_engine(self):
        before = tree_digest()
        for name, arguments in VALID_CALLS.items():
            call(name, arguments)
        self.assertEqual(tree_digest(), before)

    def test_server_source_contains_no_write_operations(self):
        source = (ROOT / "mcp_server.py").read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"write_text|write_bytes|open\([^)]*['\"][wa]|unlink\(|rmtree|os\.remove|subprocess", source))


if __name__ == "__main__":
    unittest.main()
