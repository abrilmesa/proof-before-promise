import json
import unittest

from mcp_server import call_tool, handle, tool_definitions


class MCPServerTests(unittest.TestCase):
    def test_exposes_three_tools(self):
        # Phase 3A: the original three tools stay first and unchanged; seven
        # read-only tools were added. The exact list is still asserted.
        self.assertEqual(
            [tool["name"] for tool in tool_definitions()],
            ["evaluate_case", "get_claim", "list_evidence", "list_claims", "get_evidence",
             "verify_citation", "list_missing_evidence", "list_policy_controls", "get_decision",
             "check_integrity"],
        )

    def test_initialize_advertises_tools(self):
        response = handle({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
        self.assertEqual(response["result"]["serverInfo"]["name"], "proof-before-promise")
        self.assertIn("tools", response["result"]["capabilities"])

    def test_notification_has_no_response(self):
        self.assertIsNone(handle({"jsonrpc": "2.0", "method": "notifications/initialized"}))

    def test_get_claim_returns_cited_record(self):
        result = call_tool("get_claim", {"claim_id": "c-03"})
        payload = result["structuredContent"]
        self.assertEqual(payload["claim_id"], "C-03")
        self.assertTrue(payload["evidence"]["quote"])

    def test_unknown_claim_is_error(self):
        self.assertTrue(call_tool("get_claim", {"claim_id": "C-99"})["isError"])

    def test_evaluate_case_text_is_valid_json(self):
        result = call_tool("evaluate_case")
        parsed = json.loads(result["content"][0]["text"])
        self.assertEqual(parsed["meta"]["case_id"], "PBP-2026-001")


if __name__ == "__main__":
    unittest.main()
