import io
import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
load_dotenv()

import requests
from bs4 import BeautifulSoup
from google import genai
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parent.parent
INCIDENTS_FILE = ROOT / "incidents" / "pack.json"
OUTPUT_DIR = ROOT / "output"

GAP_TAXONOMY = [
    "Change management",
    "Testing & validation",
    "Configuration management",
    "Architecture / blast radius",
    "Capacity & load",
    "Detection & observability",
    "Incident response & recovery",
    "Communication",
]

SYSTEM_PROMPT = f"""You are a senior SRE post-incident analyst.
Analyze ONLY the provided postmortem text. Never invent facts, timestamps, metrics, or quotes.
If a detail is not in the provided text, write "Not specified in provided source".

Allowed Process Gap categories:
{json.dumps(GAP_TAXONOMY, indent=2)}

Return clean Markdown with these exact sections:
1. ## Summary (what failed, when, duration, who was affected)
2. ## Timeline (chronological trigger -> detection -> mitigation -> recovery with timestamps from text)
3. ## 5-Why Analysis (Why 1 through Why 5; each step MUST include a short quote or section reference from the text, and stop at a systemic/process/design cause—not human error)
4. ## Process Gaps (list each gap with its exact category from the allowed list and why it applies)
5. ## CAPA Table (Markdown table with columns: ID | Type (Corrective/Preventive) | Action | Gap Addressed | Owner Role | Priority | Verification)
6. ## What If This Hit Us? (impact on a SaaS product depending on this provider + 3 concrete preventive actions)
"""


def fetch_source_text(item: dict) -> str:
    # Allow optional local file fallback in incidents/
    local_txt = ROOT / "incidents" / f"{item['id']}.txt"
    local_pdf = ROOT / "incidents" / f"{item['id']}.pdf"
    if local_txt.exists():
        return local_txt.read_text(encoding="utf-8")
    if local_pdf.exists():
        reader = PdfReader(str(local_pdf))
        return "\n".join(page.extract_text() or "" for page in reader.pages)

    headers = {"User-Agent": "Mozilla/5.0 (compatible; SRE-Analyzer/1.0)"}
    resp = requests.get(item["url"], headers=headers, timeout=20)
    resp.raise_for_status()

    content_type = resp.headers.get("Content-Type", "").lower()
    if "pdf" in content_type or item["url"].lower().endswith(".pdf"):
        reader = PdfReader(io.BytesIO(resp.content))
        return "\n".join(page.extract_text() or "" for page in reader.pages)

    soup = BeautifulSoup(resp.text, "html.parser")
    for tag in soup(["script", "style", "nav", "footer", "header"]):
        tag.decompose()
    lines = [line.strip() for line in soup.get_text("\n").splitlines() if line.strip()]
    return "\n".join(lines)
def analyze_incident(client: genai.Client, item: dict) -> str:
    raw_text = fetch_source_text(item)
    if len(raw_text) < 200:
        raise ValueError(
            f"Fetched too little text ({len(raw_text)} chars) from {item['url']}. "
            f"Save report text to incidents/{item['id']}.txt and retry."
        )

    # Cap context length to keep latency and token usage predictable
    bounded_text = raw_text[:45000]
    auto_meta = not item.get("provider") or item.get("provider") == "Auto-detected from report"

    if auto_meta:
        prompt = (
            "Start your response with these exact 4 lines extracted from the report text:\n"
            "# Incident Analysis: <Provider Name> — <Short Incident Title>\n\n"
            "- **Date:** <YYYY-MM-DD from report>\n"
            f"- **Source:** {item['url']}\n\n"
            "Then output the rest of the sections.\n\n"
            f"Official Report Text:\n{bounded_text}"
        )
    else:
        prompt = (
            f"Incident Metadata: {json.dumps(item)}\n\n"
            f"Official Report Text:\n{bounded_text}"
        )

    response = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=prompt,
        config={
            "system_instruction": SYSTEM_PROMPT,
            "thinking_config": {"thinking_level": "LOW"},
            "max_output_tokens": 2500,
        },
    )

    body = response.text or ""
    if auto_meta:
        return body

    header = (
        f"# Incident Analysis: {item['provider']} — {item['title']}\n\n"
        f"- **Date:** {item['date']}\n"
        f"- **Source:** {item['url']}\n\n"
    )
    return header + body

def build_cross_summary(client: genai.Client, reports: dict[str, str]) -> str:
    combined = "\n\n---\n\n".join(
        f"### Report: {inc_id}\n{content[:10000]}" for inc_id, content in reports.items()
    )
    prompt = (
        "Compare these three incident analyses. Identify:\n"
        "1. Which Process Gap categories repeat across incidents and what that indicates about industry reliability.\n"
        "2. Key architectural lessons (blast radius, rollout safety, vendor/endpoint dependencies).\n\n"
        + combined
    )
    response = client.models.generate_content(
        model="gemini-3.8-flash",
        contents=prompt,
        config={"thinking_config": {"thinking_level": "LOW"}},
    )
    return "# Cross-Incident Summary\n\n" + (response.text or "")

def main() -> None:
    if not os.environ.get("GEMINI_API_KEY"):
        print("Error: GEMINI_API_KEY is not set.", file=sys.stderr)
        sys.exit(1)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    items = json.loads(INCIDENTS_FILE.read_text(encoding="utf-8"))
    target_id = sys.argv[1] if len(sys.argv) > 1 else None

    client = genai.Client()
    generated: dict[str, str] = {}

    for item in items:
        if target_id and item["id"] != target_id:
            continue
        print(f"Analyzing {item['id']}...")
        md = analyze_incident(client, item)
        out_path = OUTPUT_DIR / f"{item['id']}.md"
        out_path.write_text(md, encoding="utf-8")
        generated[item["id"]] = md
        print(f"Saved -> {out_path}")

    if not target_id and len(generated) == len(items):
        summary_md = build_cross_summary(client, generated)
        summary_path = OUTPUT_DIR / "cross-incident-summary.md"
        summary_path.write_text(summary_md, encoding="utf-8")
        print(f"Saved -> {summary_path}")


if __name__ == "__main__":
    main()