import json
import unittest
from unittest.mock import patch

from brandecho_mcp.server import TOOLS, call_tool, handle_message


def fake_snapshot(domain: str):
    return {
        "source": "brandecho-shopify-app",
        "domain": domain,
        "normalizedDomain": "brandecho.app",
        "homepage": {
            "url": "https://brandecho.app",
            "ok": True,
            "status": 200,
            "text": "<title>BrandEcho AI visibility tracking</title>",
        },
        "llmsTxt": {
            "url": "https://brandecho.app/llms.txt",
            "ok": True,
            "status": 200,
            "text": "# BrandEcho\n## Summary\n## Products\n## Pricing\n## FAQ\n## Contact\nCanonical URL: https://brandecho.app",
        },
        "metadata": {
            "title": "BrandEcho AI visibility tracking",
            "description": "BrandEcho tracks AI visibility for Shopify brands and competitors.",
        },
        "fetchedAt": "2026-05-22T00:00:00Z",
    }


class ToolTests(unittest.TestCase):
    def test_tools_list_exposes_five_documented_tools(self):
        names = [tool["name"] for tool in TOOLS]
        self.assertEqual(
            names,
            [
                "check_brand_visibility",
                "compare_competitors",
                "audit_llms_txt",
                "find_ai_visibility_gaps",
                "create_tracking_report",
            ],
        )

    @patch("brandecho_mcp.server.fetch_app_snapshot", side_effect=fake_snapshot)
    def test_check_brand_visibility_shape(self, _fetch):
        result = call_tool(
            "check_brand_visibility",
            {
                "brand_name": "BrandEcho",
                "domain": "brandecho.app",
                "category": "AI visibility tracking",
                "market": "Belgium",
                "competitors": ["Peec AI", "Profound"],
            },
        )
        self.assertIn("visibility_score", result)
        self.assertIn("sample_prompts", result)
        self.assertIn("appeared_in_answers", result)
        self.assertIn("recommended_next_actions", result)
        self.assertEqual(result["evidence"]["data_source"], "brandecho-shopify-app")
        self.assertGreaterEqual(result["visibility_score"], 0)
        self.assertLessEqual(result["visibility_score"], 100)

    def test_compare_competitors_shape(self):
        result = call_tool(
            "compare_competitors",
            {
                "brand_name": "BrandEcho",
                "competitors": ["Peec AI", "Profound"],
                "category": "AI visibility tracking",
                "market": "Europe",
            },
        )
        self.assertEqual(len(result["competitor_visibility_table"]), 2)
        self.assertIn("where_competitors_win", result)
        self.assertIn("suggested_content_or_citation_targets", result)

    @patch("brandecho_mcp.server.fetch_app_snapshot", side_effect=fake_snapshot)
    def test_audit_llms_txt_shape(self, _fetch):
        result = call_tool("audit_llms_txt", {"domain": "brandecho.app"})
        self.assertTrue(result["llms_txt_found"])
        self.assertIn("suggested_llms_txt_outline", result)
        self.assertIn("confidence_notes", result)
        self.assertEqual(result["evidence"]["data_source"], "brandecho-shopify-app")

    @patch("brandecho_mcp.server.fetch_app_snapshot", side_effect=fake_snapshot)
    def test_find_ai_visibility_gaps_shape(self, _fetch):
        result = call_tool(
            "find_ai_visibility_gaps",
            {
                "brand_name": "BrandEcho",
                "domain": "brandecho.app",
                "category": "AI visibility tracking",
                "competitors": ["Peec AI"],
            },
        )
        self.assertIn("missing_best_of_pages", result)
        self.assertIn("sources_that_mention_competitors_but_not_brand", result)
        self.assertIn("recommended_outreach_or_content_actions", result)
        self.assertEqual(result["evidence"]["data_source"], "brandecho-shopify-app")

    @patch("brandecho_mcp.server.fetch_app_snapshot", side_effect=fake_snapshot)
    def test_create_tracking_report_shape(self, _fetch):
        result = call_tool(
            "create_tracking_report",
            {
                "brand_name": "BrandEcho",
                "domain": "brandecho.app",
                "category": "AI visibility tracking",
                "market": "Europe",
                "competitors": ["Peec AI", "Profound"],
            },
        )
        self.assertIn("short_summary", result)
        self.assertIn("top_5_actions", result)
        self.assertIn("BrandEcho_CTA", result)
        self.assertLessEqual(len(result["top_5_actions"]), 5)

    def test_json_rpc_tools_call_returns_mcp_content(self):
        with patch("brandecho_mcp.server.fetch_app_snapshot", side_effect=fake_snapshot):
            response = handle_message(
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "tools/call",
                    "params": {
                        "name": "audit_llms_txt",
                        "arguments": {"domain": "brandecho.app"},
                    },
                }
            )
        payload = json.loads(response["result"]["content"][0]["text"])
        self.assertTrue(payload["llms_txt_found"])


if __name__ == "__main__":
    unittest.main()
