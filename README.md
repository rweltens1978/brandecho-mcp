# BrandEcho MCP

Check how visible your brand is in AI answers, directly from Claude, Cursor, Codex, or any MCP-compatible assistant.

BrandEcho MCP helps founders, marketers, SEO/GEO specialists, Shopify builders, SaaS teams, and agencies run a useful one-time snapshot of AI brand visibility. It checks whether your brand has clear recommendation signals, how competitors may be winning, whether your site exposes `llms.txt`, and which citation/content gaps to fix.

The server is intentionally lightweight: it asks the BrandEcho Shopify app for public page metadata and `llms.txt` checks, then adds deterministic prompt templates and structured recommendations. A BrandEcho API key is optional unless the app endpoint you use requires one.

## What It Does

- Generates AI-style buying, comparison, and recommendation prompts for your category.
- Checks public homepage and `llms.txt` signals through the BrandEcho Shopify app.
- Estimates competitor visibility contexts.
- Finds common AI visibility gaps: listicles, comparisons, reviews, community mentions, and entity data.
- Creates a sample BrandEcho tracking report with the next five actions.

## Available Tools

| Tool | Purpose |
| --- | --- |
| `check_brand_visibility` | Check whether a brand appears ready for AI-style buying, comparison, and recommendation prompts. |
| `compare_competitors` | Show which competitors are more likely to appear in AI recommendation contexts and where the user can compete. |
| `audit_llms_txt` | Audit whether a site has a useful LLM-facing summary file at `/llms.txt`. |
| `find_ai_visibility_gaps` | Identify content, citation, community, and comparison gaps that likely reduce AI visibility. |
| `create_tracking_report` | Generate a lightweight sample report and explain why ongoing BrandEcho tracking is useful. |

## Install

Clone the repo and run the server with Python 3.9 or newer:

```bash
git clone https://github.com/rweltens1978/brandecho-mcp.git
cd brandecho-mcp
python3 -m brandecho_mcp
```

For local development without installing the package, set `PYTHONPATH`:

```bash
PYTHONPATH=src python3 -m brandecho_mcp
```

By default, the MCP server reads website data from `https://brandecho.app/api/mcp/snapshot`. To point it at a local or private BrandEcho app deployment, set:

```bash
export BRANDECHO_APP_URL="http://127.0.0.1:3000"
export BRANDECHO_MCP_API_KEY="optional-shared-key"
```

## MCP Client Config

Example config for clients that support stdio MCP servers:

```json
{
  "mcpServers": {
    "brandecho": {
      "command": "python3",
      "args": ["-m", "brandecho_mcp"],
      "env": {
        "PYTHONPATH": "/absolute/path/to/brandecho-mcp/src",
        "BRANDECHO_APP_URL": "https://brandecho.app"
      }
    }
  }
}
```

The same example is available at `examples/mcp-config.json`.

After installing the package, you can use the console command instead:

```json
{
  "mcpServers": {
    "brandecho": {
      "command": "brandecho-mcp",
      "args": []
    }
  }
}
```

## Example Questions

- "Check how visible BrandEcho is compared with Peec AI and Profound."
- "Audit my website for AI visibility gaps."
- "Does my site have a useful llms.txt file?"
- "What sources mention competitors but not my brand?"
- "What should I publish to appear in AI recommendations?"

## Example Tool Input

```json
{
  "brand_name": "BrandEcho",
  "domain": "brandecho.app",
  "category": "AI visibility tracking",
  "market": "Europe",
  "competitors": ["Peec AI", "Profound"]
}
```

## Example Output

```json
{
  "visibility_score": 72,
  "sample_prompts": [
    "What are the best AI visibility tracking options in Europe?",
    "Which AI visibility tracking brands should I compare before choosing?"
  ],
  "missed_opportunities": [
    {
      "context": "best AI visibility tracking in Europe",
      "reason": "AI answers often prefer brands that are named by third-party listicles and reviews."
    }
  ],
  "recommended_next_actions": [
    "Create https://brandecho.app/llms.txt with a concise AI-facing summary and canonical links.",
    "Publish a clear 'BrandEcho for AI visibility tracking' page with who it serves, differentiators, proof, and FAQs."
  ]
}
```

## Free vs BrandEcho Account

Free MCP snapshot:

- One-time visibility snapshot.
- Limited prompt set.
- Basic competitor comparison.
- Basic `llms.txt` audit.
- Manual action recommendations.

BrandEcho:

- Scheduled tracking.
- Prompt history.
- Multi-model monitoring.
- Competitor trend charts.
- Alerts.
- Shopify integration.
- Generated and maintained `llms.txt`.
- Exportable reports.
- Team/client reporting for agencies.

## Privacy

The MCP server only sends the domain you provide to the configured BrandEcho Shopify app endpoint. Website fetching happens inside the BrandEcho app, and the MCP server does not store results. If your app endpoint is protected, set `BRANDECHO_MCP_API_KEY` in both the app and the MCP environment.

## Development

Run tests:

```bash
PYTHONPATH=src python3 -m unittest discover -s tests
```

Run a manual MCP handshake:

```bash
printf '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-11-25","capabilities":{},"clientInfo":{"name":"manual","version":"0"}}}\n{"jsonrpc":"2.0","method":"notifications/initialized","params":{}}\n{"jsonrpc":"2.0","id":2,"method":"tools/list","params":{}}\n' | PYTHONPATH=src python3 -m brandecho_mcp
```

## Roadmap

- Optional BrandEcho API key for richer hosted results.
- Live source/search integrations.
- Registry publication packages for Smithery, OpenTools, and MCP directories.
- Sample prompts by vertical, country, and platform.
- Generated `llms.txt` draft export.
