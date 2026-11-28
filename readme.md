# SRE Incident Analysis Tool

CLI tool and Streamlit dashboard that turns official post-incident reports into structured SRE analyses (Summary, Timeline, 5-Why chain, Process Gaps, CAPA table, and SaaS impact) plus a cross-incident summary. Configured for Set A (AWS, Cloudflare, CrowdStrike).

## Quick Start

1. `pip install -r requirements.txt`
2. Add `GEMINI_API_KEY=your_key_here` to `.env` (or export it in your shell)
3. `py src/analyze.py` *(or `py src/analyze.py <incident-id>` for one incident; `py -m streamlit run src/app.py` for the UI)*

## Design Choices

* **Grounded extraction:** System prompt forces every 5-Why step to cite quotes/sections from the report and forbids guessing missing timestamps or facts.
* **Fixed taxonomy:** Process gaps map strictly to the 8 predefined SRE categories.
* **Local fallback:** Fetches live URLs (HTML/PDF), or reads from `incidents/<id>.txt` / `.pdf` if a site blocks scraping.
* **URL-only live UI:** Streamlit sidebar accepts a single postmortem URL and generates a report on the fly.
