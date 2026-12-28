# Knowledge Base Sync & Support Assistant

Automated Zendesk Help Center scraper, Markdown normalizer, and incremental uploader for a Gemini File Search Store knowledge base, deployed as a scheduled daily Docker job on GitHub Actions.

## Tech Stack

- **Language & Runtime:** Python 3.13
- **AI & Vector Store:** Google Gemini API (`google-genai` SDK) + Gemini File Search Store (Free Tier)
- **Scraping & Parsing:** Zendesk Help Center API v2, `requests`, `beautifulsoup4`, `markdownify`
- **Container & Scheduler:** Docker + GitHub Actions (`ubuntu-latest`, daily cron + `workflow_dispatch`)
- **State Persistence:** Dedicated `automation-state` Git branch (`state/sync_state.json`, metadata & hashes only)
- **Testing:** `pytest` + `pytest-cov` (41 unit, integration, and edge-case tests)

## Setup

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
Copy-Item .env.sample .env
# Edit .env and set API_KEY=<your Google AI Studio Free Tier key>
```

See [MANUAL_SETUP.md](MANUAL_SETUP.md) for detailed Vietnamese step-by-step instructions (API key setup, GitHub Secrets, and AI Studio screenshot).

## Run Locally

```powershell
# Scrape and convert support articles to Markdown only (no API key needed)
python main.py --scrape-only

# Run full incremental sync (scrape -> hash delta -> upload to Gemini File Search Store)
python main.py

# Run chatbot sanity checks (YouTube video + out-of-scope hallucination check)
python main.py --sanity-check

# Run test suite with coverage
pytest -v --cov=src/optibot --cov-report=term-missing
```

## Run with Docker

```powershell
docker build -t kb-sync:local .
docker run --rm -e API_KEY=$env:API_KEY kb-sync:local
# Also compatible with explicit entrypoint argument:
docker run --rm -e API_KEY=$env:API_KEY kb-sync:local main.py
```

The container executes one full sync cycle, prints `OPTIBOT DAILY JOB SUMMARY`, and exits `0` on success (or `1` on failure).

## Daily Job & Logs

- **Workflow:** [.github/workflows/daily-job.yml](https://github.com/lyfm8/k9m4x2/blob/main/.github/workflows/daily-job.yml) (runs daily at `01:17 UTC` / `08:17 UTC+7`; GitHub Actions cron dispatch timing may vary slightly under platform load).
- **Daily Job Runs & Logs:** [GitHub Actions — OptiBot Daily Knowledge Sync](https://github.com/lyfm8/k9m4x2/actions/workflows/daily-job.yml) | Latest verified run: [#1 (`success`, 399 scanned / 399 skipped in 8.44s)](https://github.com/lyfm8/k9m4x2/actions/runs/52307722382) with downloadable `optibot-daily-logs-1` artifact.
- **Delta Sync:** Tracks SHA-256 content hashes and Gemini document names in the [`automation-state`](https://github.com/lyfm8/k9m4x2/tree/automation-state) branch so unchanged articles are skipped and updated articles upload the new version before deleting the old document.

## Chunking Strategy

Uploads pass explicit `chunking_config.white_space_config` parameters to Gemini File Search (`max_tokens_per_chunk=400`, `max_overlap_tokens=50`, configurable via `.env`). Using 400-word chunks with 50-word overlap keeps multi-step support instructions, headings, and fenced code blocks coherent across retrieval boundaries while staying within Gemini's 512-word upper bound. Gemini File Search performs server-side chunking and embedding (`gemini-embedding-001`) and does not return per-document chunk counts in API responses; logs explicitly report this rather than estimating counts.

## Assistant Sanity Check Screenshot

Verified in Google AI Studio Build connected directly to `fileSearchStores/optibotkb-3vatc4vrm8ui` (`gemini-3.5-flash-lite`, verbatim OptiBot system prompt):

![OptiBot answering "How do I add a YouTube video?" with cited Article URL](docs/screenshots/assistant-youtube-sanity-check.png)

Direct link: [docs/screenshots/assistant-youtube-sanity-check.png](https://github.com/lyfm8/k9m4x2/blob/main/docs/screenshots/assistant-youtube-sanity-check.png)
