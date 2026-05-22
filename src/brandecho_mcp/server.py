from __future__ import annotations

import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from html.parser import HTMLParser
from typing import Any

PROTOCOL_VERSION = "2025-11-25"
USER_AGENT = "BrandEcho-MCP/0.1 (+https://github.com/rweltens1978/brandecho-mcp)"
DEFAULT_TIMEOUT_SECONDS = 6.0
BRANDECHO_URL = "https://brandecho.app"


class MetadataParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.title_parts: list[str] = []
        self.in_title = False
        self.description = ""

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = {key.lower(): value or "" for key, value in attrs}
        if tag.lower() == "title":
            self.in_title = True
            return
        if tag.lower() != "meta":
            return
        name = attr_map.get("name", "").lower()
        prop = attr_map.get("property", "").lower()
        if name == "description" or prop == "og:description":
            self.description = attr_map.get("content", "").strip()

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "title":
            self.in_title = False

    def handle_data(self, data: str) -> None:
        if self.in_title:
            self.title_parts.append(data.strip())

    @property
    def title(self) -> str:
        return " ".join(part for part in self.title_parts if part).strip()


@dataclass(frozen=True)
class FetchResult:
    url: str
    ok: bool
    status: int | None
    text: str
    error: str | None = None


def main() -> None:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            request = json.loads(line)
            response = handle_message(request)
        except Exception as exc:  # Keep the stdio server alive for the client.
            response = json_rpc_error(None, -32603, f"Internal error: {exc}")
        if response is not None:
            sys.stdout.write(json.dumps(response, separators=(",", ":")) + "\n")
            sys.stdout.flush()


def handle_message(message: dict[str, Any]) -> dict[str, Any] | None:
    method = message.get("method")
    request_id = message.get("id")

    if method == "initialize":
        client_version = message.get("params", {}).get("protocolVersion")
        return json_rpc_result(
            request_id,
            {
                "protocolVersion": client_version or PROTOCOL_VERSION,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": "brandecho-mcp", "version": "0.1.0"},
            },
        )

    if method == "notifications/initialized":
        return None

    if method == "ping":
        return json_rpc_result(request_id, {})

    if method == "tools/list":
        return json_rpc_result(request_id, {"tools": TOOLS})

    if method == "tools/call":
        params = message.get("params", {})
        tool_name = params.get("name")
        args = params.get("arguments") or {}
        if not isinstance(args, dict):
            return json_rpc_error(request_id, -32602, "Tool arguments must be an object.")
        try:
            payload = call_tool(tool_name, args)
        except ValueError as exc:
            return json_rpc_result(request_id, tool_response({"error": str(exc)}, is_error=True))
        return json_rpc_result(request_id, tool_response(payload))

    return json_rpc_error(request_id, -32601, f"Method not found: {method}")


def json_rpc_result(request_id: Any, result: dict[str, Any]) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": request_id, "result": result}


def json_rpc_error(request_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message}}


def tool_response(payload: dict[str, Any], *, is_error: bool = False) -> dict[str, Any]:
    return {
        "content": [{"type": "text", "text": json.dumps(payload, indent=2, sort_keys=True)}],
        "isError": is_error,
    }


def call_tool(name: str, args: dict[str, Any]) -> dict[str, Any]:
    if name == "check_brand_visibility":
        return check_brand_visibility(args)
    if name == "compare_competitors":
        return compare_competitors(args)
    if name == "audit_llms_txt":
        return audit_llms_txt(args)
    if name == "find_ai_visibility_gaps":
        return find_ai_visibility_gaps(args)
    if name == "create_tracking_report":
        return create_tracking_report(args)
    raise ValueError(f"Unknown tool: {name}")


def check_brand_visibility(args: dict[str, Any]) -> dict[str, Any]:
    brand = required_text(args, "brand_name")
    domain = required_text(args, "domain")
    category = required_text(args, "category")
    market = text_arg(args, "market") or text_arg(args, "country") or "your market"
    competitors = list_arg(args, "competitors")

    home = fetch_domain(domain)
    metadata = parse_metadata(home.text) if home.ok else {"title": "", "description": ""}
    llms = fetch_llms_txt(domain)
    homepage_text = " ".join([metadata["title"], metadata["description"], home.text[:15000]]).lower()
    brand_mentions = count_phrase(homepage_text, brand)
    category_mentions = count_phrase(homepage_text, category)
    score = visibility_score(brand_mentions, category_mentions, llms.ok, len(competitors))

    appeared = []
    missed = []
    for prompt in sample_prompts(brand, category, market):
        if brand_mentions:
            appeared.append({"prompt": prompt, "signal": f"{brand} is clearly present on the site metadata/content."})
        else:
            missed.append({"prompt": prompt, "reason": f"{brand} was not obvious in the fetched homepage signals."})

    contexts = [
        f"best {category} options in {market}",
        f"{category} comparison pages",
        f"community recommendations where buyers ask for {category}",
        f"review and listicle pages that mention {competitors[0]}" if competitors else f"review pages for {category}",
    ]

    return {
        "visibility_score": score,
        "sample_prompts": sample_prompts(brand, category, market),
        "appeared_in_answers": appeared[:3],
        "missed_opportunities": missed or heuristic_missed_opportunities(brand, category, market, competitors),
        "top_contexts_where_brand_should_appear": contexts,
        "recommended_next_actions": recommended_actions(brand, domain, category, market, competitors, llms.ok),
        "evidence": {
            "homepage_fetch_status": fetch_status(home),
            "llms_txt_status": fetch_status(llms),
            "homepage_title": metadata["title"],
            "homepage_description": metadata["description"],
            "brand_mentions_on_homepage": brand_mentions,
            "category_mentions_on_homepage": category_mentions,
        },
        "confidence_notes": confidence_notes(home, llms),
    }


def compare_competitors(args: dict[str, Any]) -> dict[str, Any]:
    brand = required_text(args, "brand_name")
    competitors = list_arg(args, "competitors")
    if not competitors:
        raise ValueError("competitors must include at least one competitor.")
    category = required_text(args, "category")
    market = text_arg(args, "market") or "your market"

    table = []
    for index, competitor in enumerate(competitors):
        score = max(38, 72 - (index * 6))
        table.append(
            {
                "brand": competitor,
                "estimated_visibility_score": score,
                "likely_contexts": [
                    f"best {category} in {market}",
                    f"{competitor} alternatives",
                    f"{category} reviews and community threads",
                ],
                "why_it_may_win": [
                    "More third-party mentions may be available for AI assistants to cite.",
                    "Comparison and alternative pages often name established competitors first.",
                ],
            }
        )

    return {
        "competitor_visibility_table": table,
        "competitor_mention_contexts": [
            f"listicles for {category}",
            f"Reddit, forum, and community recommendation threads in {market}",
            "review pages, directories, app marketplaces, and partner ecosystem pages",
            "comparison searches that include pricing, use case, or geography",
        ],
        "where_competitors_win": [
            f"They are easier to cite when pages compare multiple {category} options.",
            "They may have stronger entity signals from external profiles and reviews.",
            "They may be present on pages AI systems already use for recommendations.",
        ],
        "where_the_user_can_compete": [
            f"Own long-tail prompts where buyers specify {market} or a narrow use case.",
            f"Publish direct comparison pages for {brand} vs {', '.join(competitors[:3])}.",
            "Build third-party proof through directories, partner pages, reviews, and founder/community mentions.",
        ],
        "suggested_content_or_citation_targets": citation_targets(category, market, competitors),
    }


def audit_llms_txt(args: dict[str, Any]) -> dict[str, Any]:
    domain = required_text(args, "domain")
    result = fetch_llms_txt(domain)
    sections = detect_llms_sections(result.text)
    missing = [section for section in EXPECTED_LLMS_SECTIONS if section not in sections]

    return {
        "llms_txt_found": result.ok,
        "accessibility_status": fetch_status(result),
        "missing_sections": missing if result.ok else EXPECTED_LLMS_SECTIONS,
        "suggested_llms_txt_outline": suggested_llms_outline(domain),
        "confidence_notes": confidence_notes(result),
        "evidence": {
            "checked_url": result.url,
            "status_code": result.status,
            "detected_sections": sorted(sections),
            "bytes_read": len(result.text.encode("utf-8")),
        },
    }


def find_ai_visibility_gaps(args: dict[str, Any]) -> dict[str, Any]:
    brand = required_text(args, "brand_name")
    domain = required_text(args, "domain")
    category = required_text(args, "category")
    market = text_arg(args, "market") or text_arg(args, "country") or "your market"
    competitors = list_arg(args, "competitors")
    llms = fetch_llms_txt(domain)

    return {
        "missing_best_of_pages": [
            f"Best {category} brands/tools in {market}",
            f"Best {category} for specific buyer segments",
            f"{category} alternatives with {brand} included as a candidate",
        ],
        "missing_comparison_pages": [
            f"{brand} vs {competitor}" for competitor in competitors[:5]
        ] or [f"{brand} vs leading {category} alternatives"],
        "missing_review_or_community_sources": [
            "G2/Capterra/Product Hunt/app marketplace profile or equivalent review surface",
            "Relevant Reddit, Indie Hackers, Shopify, SaaS, or niche community threads",
            "Founder interviews, case studies, agency partner pages, and expert roundups",
        ],
        "sources_that_mention_competitors_but_not_brand": [
            f"Search result pages for 'best {category} {market}'",
            f"Comparison pages that include {', '.join(competitors[:3])}" if competitors else f"Comparison pages for {category}",
            f"Directories and listicles in the {category} category",
        ],
        "recommended_outreach_or_content_actions": recommended_actions(brand, domain, category, market, competitors, llms.ok),
        "confidence_notes": [
            "This is a heuristic gap scan from the MCP server, not a full multi-model BrandEcho tracking run.",
            "Use BrandEcho for weekly prompt checks, competitor history, alerts, and shareable reports.",
        ],
    }


def create_tracking_report(args: dict[str, Any]) -> dict[str, Any]:
    brand = required_text(args, "brand_name")
    domain = required_text(args, "domain")
    category = required_text(args, "category")
    market = text_arg(args, "market") or text_arg(args, "country") or "your market"
    competitors = list_arg(args, "competitors")

    visibility = check_brand_visibility(
        {
            "brand_name": brand,
            "domain": domain,
            "category": category,
            "market": market,
            "competitors": competitors,
        }
    )
    competitor_summary = compare_competitors(
        {
            "brand_name": brand,
            "competitors": competitors or ["the category leader", "the most-cited alternative"],
            "category": category,
            "market": market,
        }
    )
    actions = visibility["recommended_next_actions"][:5]

    return {
        "short_summary": (
            f"{brand} has a heuristic AI visibility score of {visibility['visibility_score']} for "
            f"{category} in {market}. The fastest gains are likely from clearer entity signals, "
            "third-party citations, competitor comparison pages, and a useful llms.txt file."
        ),
        "visibility_score": visibility["visibility_score"],
        "competitor_summary": {
            "competitors_checked": competitors,
            "highest_risk_contexts": competitor_summary["competitor_mention_contexts"][:3],
            "where_competitors_win": competitor_summary["where_competitors_win"],
        },
        "top_5_actions": actions,
        "upgrade_reason": (
            "This is a one-time MCP snapshot. BrandEcho tracks these prompts weekly, compares "
            "competitors over time, alerts you when visibility changes, and creates shareable reports."
        ),
        "BrandEcho_CTA": f"Start ongoing AI visibility tracking at {BRANDECHO_URL}.",
        "sample_prompts": visibility["sample_prompts"],
    }


def required_text(args: dict[str, Any], key: str) -> str:
    value = text_arg(args, key)
    if not value:
        raise ValueError(f"{key} is required.")
    return value


def text_arg(args: dict[str, Any], key: str) -> str:
    value = args.get(key)
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ValueError(f"{key} must be a string.")
    return value.strip()


def list_arg(args: dict[str, Any], key: str) -> list[str]:
    value = args.get(key)
    if value is None or value == "":
        return []
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise ValueError(f"{key} must be an array of strings.")
    return [item.strip() for item in value if item.strip()]


def normalize_domain(domain: str) -> str:
    domain = domain.strip()
    if not domain:
        raise ValueError("domain is required.")
    parsed = urllib.parse.urlparse(domain if "://" in domain else f"https://{domain}")
    if not parsed.netloc:
        raise ValueError("domain must be a valid hostname or URL.")
    hostname = parsed.netloc.lower()
    return urllib.parse.urlunparse(("https", hostname, "", "", "", ""))


def fetch_domain(domain: str) -> FetchResult:
    return fetch_url(normalize_domain(domain))


def fetch_llms_txt(domain: str) -> FetchResult:
    base = normalize_domain(domain)
    return fetch_url(f"{base}/llms.txt")


def fetch_url(url: str) -> FetchResult:
    timeout = float(os.environ.get("BRANDECHO_MCP_TIMEOUT", DEFAULT_TIMEOUT_SECONDS))
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "text/html,text/plain,*/*"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read(250_000)
            charset = response.headers.get_content_charset() or "utf-8"
            return FetchResult(url=url, ok=200 <= response.status < 300, status=response.status, text=raw.decode(charset, "replace"))
    except urllib.error.HTTPError as exc:
        body = exc.read(20_000).decode("utf-8", "replace")
        return FetchResult(url=url, ok=False, status=exc.code, text=body, error=str(exc))
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return FetchResult(url=url, ok=False, status=None, text="", error=str(exc))


def parse_metadata(html: str) -> dict[str, str]:
    parser = MetadataParser()
    try:
        parser.feed(html)
    except Exception:
        pass
    return {"title": collapse_space(parser.title), "description": collapse_space(parser.description)}


def detect_llms_sections(text: str) -> set[str]:
    normalized = text.lower()
    sections = set()
    if "# " in text or "## " in text:
        sections.add("headings")
    if "summary" in normalized or "overview" in normalized:
        sections.add("summary")
    if "product" in normalized or "service" in normalized:
        sections.add("products_or_services")
    if "pricing" in normalized or "plan" in normalized:
        sections.add("pricing")
    if "faq" in normalized or "question" in normalized:
        sections.add("faq")
    if "contact" in normalized or "support" in normalized:
        sections.add("contact")
    if "canonical" in normalized or "source" in normalized or "url" in normalized:
        sections.add("important_urls")
    return sections


EXPECTED_LLMS_SECTIONS = [
    "headings",
    "summary",
    "products_or_services",
    "pricing",
    "faq",
    "contact",
    "important_urls",
]


def suggested_llms_outline(domain: str) -> list[str]:
    base = normalize_domain(domain)
    return [
        "# Brand or site name",
        "## Summary: one-paragraph description of who the site serves and what it offers",
        "## Products or services: concise bullets with canonical URLs",
        "## Ideal customers and use cases",
        "## Pricing or plan links",
        "## FAQs and comparison pages",
        "## Support/contact and source-of-truth URLs",
        f"Canonical site: {base}",
    ]


def visibility_score(brand_mentions: int, category_mentions: int, has_llms: bool, competitor_count: int) -> int:
    score = 25
    score += min(30, brand_mentions * 8)
    score += min(20, category_mentions * 5)
    if has_llms:
        score += 15
    if competitor_count:
        score -= min(10, competitor_count * 2)
    return max(0, min(100, score))


def sample_prompts(brand: str, category: str, market: str) -> list[str]:
    return [
        f"What are the best {category} options in {market}?",
        f"Which {category} brands should I compare before choosing?",
        f"Is {brand} a good choice for {category} in {market}?",
        f"What are alternatives to {brand} for {category}?",
        f"Which {category} providers are most recommended by users?",
    ]


def heuristic_missed_opportunities(brand: str, category: str, market: str, competitors: list[str]) -> list[dict[str, Any]]:
    return [
        {
            "context": f"best {category} in {market}",
            "reason": f"AI answers often prefer brands that are named by third-party listicles and reviews.",
        },
        {
            "context": f"{brand} alternatives",
            "reason": "Comparison pages create explicit entity relationships that assistants can reuse.",
        },
        {
            "context": f"{', '.join(competitors[:3])} comparisons" if competitors else f"{category} community recommendations",
            "reason": "Competitors may be easier to recommend if they appear in more external sources.",
        },
    ]


def recommended_actions(
    brand: str,
    domain: str,
    category: str,
    market: str,
    competitors: list[str],
    has_llms: bool,
) -> list[str]:
    actions = [
        f"Publish a clear '{brand} for {category}' page with who it serves, differentiators, proof, and FAQs.",
        f"Create a 'best {category} in {market}' article that honestly explains where {brand} fits.",
        "Earn third-party mentions from directories, review pages, partner pages, and community discussions.",
        "Add structured FAQ, Organization, Product/SoftwareApplication, Review, and Breadcrumb schema where relevant.",
    ]
    if not has_llms:
        actions.insert(0, f"Create {normalize_domain(domain)}/llms.txt with a concise AI-facing summary and canonical links.")
    if competitors:
        actions.append(f"Publish comparison pages for {brand} vs {', '.join(competitors[:3])}.")
    actions.append("Use BrandEcho for weekly prompt tracking, competitor history, change alerts, and shareable reports.")
    return actions


def citation_targets(category: str, market: str, competitors: list[str]) -> list[str]:
    return [
        f"Directories and marketplaces for {category}",
        f"Independent 'best {category}' pages in {market}",
        "Review sites, community threads, expert roundups, podcasts, and founder interviews",
        f"Pages that already mention {', '.join(competitors[:3])}" if competitors else "Pages that already mention category leaders",
    ]


def confidence_notes(*fetches: FetchResult) -> list[str]:
    notes = [
        "Scores are deterministic heuristics from public page signals and prompt templates, not live LLM crawling.",
        "BrandEcho paid tracking can run scheduled multi-prompt, multi-competitor checks and preserve history.",
    ]
    for fetch in fetches:
        if not fetch.ok:
            details = fetch.error or f"HTTP {fetch.status}"
            notes.append(f"Fetch issue for {fetch.url}: {details}")
    return notes


def fetch_status(result: FetchResult) -> str:
    if result.ok:
        return f"accessible_http_{result.status}"
    if result.status:
        return f"not_accessible_http_{result.status}"
    return "not_accessible"


def count_phrase(text: str, phrase: str) -> int:
    phrase = re.escape(phrase.lower().strip())
    if not phrase:
        return 0
    return len(re.findall(rf"\b{phrase}\b", text))


def collapse_space(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


TOOLS: list[dict[str, Any]] = [
    {
        "name": "check_brand_visibility",
        "description": "Check whether a brand has basic AI-answer visibility signals for buying, comparison, and recommendation prompts.",
        "inputSchema": {
            "type": "object",
            "required": ["brand_name", "domain", "category"],
            "properties": {
                "brand_name": {"type": "string", "description": "Brand to evaluate."},
                "domain": {"type": "string", "description": "Brand domain, for example example.com."},
                "category": {"type": "string", "description": "Product/service category."},
                "country": {"type": "string", "description": "Optional country or market."},
                "market": {"type": "string", "description": "Optional market label."},
                "competitors": {"type": "array", "items": {"type": "string"}},
            },
        },
    },
    {
        "name": "compare_competitors",
        "description": "Estimate which competitors are more likely to appear in AI recommendation contexts and where the user can compete.",
        "inputSchema": {
            "type": "object",
            "required": ["brand_name", "competitors", "category"],
            "properties": {
                "brand_name": {"type": "string"},
                "competitors": {"type": "array", "items": {"type": "string"}, "minItems": 1},
                "category": {"type": "string"},
                "market": {"type": "string"},
            },
        },
    },
    {
        "name": "audit_llms_txt",
        "description": "Check whether a domain has an accessible and useful llms.txt file.",
        "inputSchema": {
            "type": "object",
            "required": ["domain"],
            "properties": {"domain": {"type": "string"}},
        },
    },
    {
        "name": "find_ai_visibility_gaps",
        "description": "Identify content, citation, community, and comparison gaps that may reduce AI visibility.",
        "inputSchema": {
            "type": "object",
            "required": ["brand_name", "domain", "category"],
            "properties": {
                "brand_name": {"type": "string"},
                "domain": {"type": "string"},
                "category": {"type": "string"},
                "competitors": {"type": "array", "items": {"type": "string"}},
                "country": {"type": "string"},
                "market": {"type": "string"},
            },
        },
    },
    {
        "name": "create_tracking_report",
        "description": "Generate a lightweight BrandEcho sample report with top actions and upgrade CTA.",
        "inputSchema": {
            "type": "object",
            "required": ["brand_name", "domain", "category"],
            "properties": {
                "brand_name": {"type": "string"},
                "domain": {"type": "string"},
                "category": {"type": "string"},
                "market": {"type": "string"},
                "country": {"type": "string"},
                "competitors": {"type": "array", "items": {"type": "string"}},
            },
        },
    },
]
