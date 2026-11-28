# AI Log

## Key Prompts Used

1. **CLI & Project Setup:** Asked AI to scaffold `src/analyze.py` to read `incidents/pack.json`, fetch HTML/PDF text, and save Markdown reports in `output/`.
2. **Postmortem Extraction Rules:** Built a strict system prompt requiring a Summary, Timeline, 5-Why chain backed by report quotes, Process Gap mapping, CAPA table, and SaaS impact.
3. **Cross-Incident Summary & UI:** Prompted AI to compare the three Set A reports for recurring failure patterns, and added a minimal Streamlit viewer (`src/app.py`) with a live URL input.
