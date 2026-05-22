import json
import os
import subprocess
import sys
import unittest


class McpStdioTests(unittest.TestCase):
    def test_server_handles_initialize_list_and_all_five_tool_calls(self):
        env = os.environ.copy()
        env["PYTHONPATH"] = "src"
        env["BRANDECHO_MCP_TIMEOUT"] = "0.5"
        messages = [
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-11-25",
                    "capabilities": {},
                    "clientInfo": {"name": "unittest", "version": "0"},
                },
            },
            {"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {
                    "name": "check_brand_visibility",
                    "arguments": {
                        "brand_name": "BrandEcho",
                        "domain": "localhost:1",
                        "category": "AI visibility tracking",
                        "market": "Europe",
                        "competitors": ["Peec AI", "Profound"],
                    },
                },
            },
            {
                "jsonrpc": "2.0",
                "id": 4,
                "method": "tools/call",
                "params": {
                    "name": "compare_competitors",
                    "arguments": {
                        "brand_name": "BrandEcho",
                        "category": "AI visibility tracking",
                        "market": "Europe",
                        "competitors": ["Peec AI", "Profound"],
                    },
                },
            },
            {
                "jsonrpc": "2.0",
                "id": 5,
                "method": "tools/call",
                "params": {
                    "name": "audit_llms_txt",
                    "arguments": {"domain": "localhost:1"},
                },
            },
            {
                "jsonrpc": "2.0",
                "id": 6,
                "method": "tools/call",
                "params": {
                    "name": "find_ai_visibility_gaps",
                    "arguments": {
                        "brand_name": "BrandEcho",
                        "domain": "localhost:1",
                        "category": "AI visibility tracking",
                        "competitors": ["Peec AI", "Profound"],
                    },
                },
            },
            {
                "jsonrpc": "2.0",
                "id": 7,
                "method": "tools/call",
                "params": {
                    "name": "create_tracking_report",
                    "arguments": {
                        "brand_name": "BrandEcho",
                        "domain": "localhost:1",
                        "category": "AI visibility tracking",
                        "market": "Europe",
                        "competitors": ["Peec AI", "Profound"],
                    },
                },
            },
        ]
        request_body = "\n".join(json.dumps(message) for message in messages) + "\n"
        completed = subprocess.run(
            [sys.executable, "-m", "brandecho_mcp"],
            input=request_body,
            text=True,
            capture_output=True,
            env=env,
            timeout=10,
            check=True,
        )
        responses = [json.loads(line) for line in completed.stdout.splitlines()]
        self.assertEqual([response["id"] for response in responses], [1, 2, 3, 4, 5, 6, 7])
        self.assertEqual(len(responses[1]["result"]["tools"]), 5)
        for response in responses[2:]:
            self.assertFalse(response["result"].get("isError"))
            payload = json.loads(response["result"]["content"][0]["text"])
            self.assertIsInstance(payload, dict)


if __name__ == "__main__":
    unittest.main()

