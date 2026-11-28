import os
import re
from urllib.parse import urlparse

import streamlit as st
from dotenv import load_dotenv
from google import genai

from analyze import GAP_TAXONOMY, OUTPUT_DIR, analyze_incident

load_dotenv()

st.set_page_config(page_title="SRE Post-Incident Analyzer", layout="wide")
st.title("SRE Post-Incident Analysis Dashboard")

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
report_files = sorted(OUTPUT_DIR.glob("*.md"))

col1, col2, col3 = st.columns(3)
col1.metric("Analyzed Reports", len([f for f in report_files if f.stem != "cross-incident-summary"]))
col2.metric("Cross-Incident Summary", "Ready" if (OUTPUT_DIR / "cross-incident-summary.md").exists() else "Pending")
col3.metric("Taxonomy Categories", len(GAP_TAXONOMY))

st.divider()


def slug_from_url(raw_url: str) -> str:
    parsed = urlparse(raw_url.strip())
    host = parsed.netloc.replace("www.", "").split(".")[0] or "incident"
    tail = [part for part in parsed.path.split("/") if part]
    suffix = tail[-1] if tail else "report"
    clean = re.sub(r"[^a-zA-Z0-9_-]+", "-", f"{host}-{suffix}").strip("-").lower()
    return clean[:50] or "custom-incident"


with st.sidebar:
    st.header("1. Browse Reports")
    options = [f.stem for f in report_files]
    selected = st.selectbox("Select generated report", options) if options else None

    st.divider()
    st.header("2. Analyze New Incident (Live)")
    url = st.text_input("Official PIR URL", placeholder="https://...")
    run_btn = st.button("Run Analysis", type="primary", use_container_width=True)

if run_btn:
    if not os.environ.get("GEMINI_API_KEY"):
        st.error("GEMINI_API_KEY is missing. Add it to .env or your environment variables.")
    elif not url.strip():
        st.warning("Enter an Official PIR URL.")
    else:
        slug = slug_from_url(url)
        item = {
            "id": slug,
            "provider": "Auto-detected from report",
            "title": "Post-Incident Analysis",
            "date": "See report summary",
            "url": url.strip(),
        }
        with st.spinner("Fetching and analyzing postmortem..."):
            try:
                client = genai.Client()
                md = analyze_incident(client, item)
                out_path = OUTPUT_DIR / f"{slug}.md"
                out_path.write_text(md, encoding="utf-8")
                st.success(f"Saved report to {out_path.name}")
                st.rerun()
            except Exception as exc:
                st.error(f"Analysis failed: {exc}")

if selected:
    report_path = OUTPUT_DIR / f"{selected}.md"
    if report_path.exists():
        st.markdown(report_path.read_text(encoding="utf-8"))
else:
    st.info("No reports found in output/ yet. Run `py src/analyze.py` or analyze a URL from the sidebar.")