# Kompyla — How-to Guide

Kompyla turns raw documents (web pages, arXiv papers, GitHub repos, RSS feeds, YouTube transcripts) into a structured, searchable, self-maintaining wiki. This guide covers everything from first run to production deployment.

There are two ways to use Kompyla:

- **The standalone app** (§§1–14, 16–17) — CLI and Streamlit UI are equivalent, every UI action maps to a CLI command, and both use Kompyla's own configured LLM provider.
- **The Agent Skill** (§15) — lets a coding agent (Claude Code, Cursor, Codex) drive an *existing* KB from inside its own session, using the agent's model instead of a separate provider key. It covers a smaller set of operations than the standalone app.

---

## Table of contents

1. [Before you start — pick an LLM provider](#1-before-you-start--pick-an-llm-provider)
2. [Local installation](#2-local-installation)
3. [Docker deployment](#3-docker-deployment)
4. [Explore the bundled example KB](#4-explore-the-bundled-example-kb)
5. [Create your first knowledge base](#5-create-your-first-knowledge-base)
6. [Retrieve — fetch sources](#6-retrieve--fetch-sources)
7. [Compile — turn raw docs into wiki pages](#7-compile--turn-raw-docs-into-wiki-pages)
8. [Browse and search the wiki](#8-browse-and-search-the-wiki)
9. [Ask questions](#9-ask-questions)
10. [Maintain — keep the KB healthy](#10-maintain--keep-the-kb-healthy)
11. [Export — share your knowledge](#11-export--share-your-knowledge)
12. [Stats — KB metrics at a glance](#12-stats--kb-metrics-at-a-glance)
13. [Advanced — training data and cross-referencing](#13-advanced--training-data-and-cross-referencing)
14. [Automate — scheduled research cycles](#14-automate--scheduled-research-cycles)
15. [Use Kompyla as an Agent Skill](#15-use-kompyla-as-an-agent-skill)
16. [Tips for faster runs](#16-tips-for-faster-runs)
17. [Troubleshooting](#17-troubleshooting)

---

## 1. Before you start — pick an LLM provider

Every operation that modifies the KB (init, compile, Q&A, gap detection) requires a working LLM. Browsing, searching, and exporting already-compiled content work without one.

| Provider | Cost | Setup |
|---|---|---|
| **Groq** (recommended for testing) | Free tier | Get a key at [console.groq.com](https://console.groq.com) — no credit card |
| **Ollama** | Free, fully offline | Install from [ollama.com](https://ollama.com), then `ollama pull llama3.2` |
| **Gemini** | Free tier available | Set `GEMINI_API_KEY` |
| **Anthropic** | Paid | Set `ANTHROPIC_API_KEY` |
| **OpenAI** | Paid | Set `OPENAI_API_KEY` |

The fastest way to start is Groq — free and significantly faster than most alternatives.

```bash
export GROQ_API_KEY=gsk_...
# Kompyla auto-detects the provider from whichever key is set
```

Or put keys in a `.env` file at the project root (never commit this):

```env
GROQ_API_KEY=gsk_...
KOMPYLA_LLM_PROVIDER=groq
KOMPYLA_LLM_MODEL=llama-3.3-70b-versatile
```

> **API key security:** Keys are stored as `SecretStr` internally and never appear in logs, `repr()` output, or exception tracebacks. For local (non-Docker) runs, if `.env` is readable by group/other, Kompyla prints a one-time `UserWarning` — run `chmod 600 .env` to silence it. Inside Docker, `.env` is read by Docker Compose on the host and injected as real container env vars; the file itself is never mounted into the container, so this check doesn't apply there.

---

## 2. Local installation

```bash
# From source
git clone https://github.com/damien220/kompyla.git
cd kompyla
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

# Or from PyPI
pip install kompyla
```

Optional extras:

```bash
pip install -e ".[pdf]"      # PDF export via WeasyPrint
pip install -e ".[search]"   # Exa and SerpAPI search backends
```

Verify:

```bash
kompyla --help
```

### Launch the Streamlit UI (local)

```bash
# From any directory containing a KB (or use --kb to point elsewhere)
kompyla serve
kompyla serve --kb ./my_kb
kompyla serve --kb ./my_kb --port 8080 --host 0.0.0.0
```

The UI opens at `http://localhost:8501` by default.

---

## 3. Docker deployment

Docker is the recommended way to run Kompyla in production or share it with a team. The image bundles all dependencies including WeasyPrint for PDF export.

### Prerequisites

- Docker Desktop (Mac/Windows) or Docker Engine + Compose plugin (Linux)
- A `.env` file with at least one LLM provider key (see §1)

### Quick start

```bash
# Clone the repo (needed for docker-compose.yml and .env.example)
git clone https://github.com/damien220/kompyla.git
cd kompyla

# Copy the env template and fill in your API key(s)
cp .env.example .env
# Edit .env — at minimum set one of:
#   GROQ_API_KEY, GEMINI_API_KEY, ANTHROPIC_API_KEY, OPENAI_API_KEY
# Optionally set: KOMPYLA_LLM_PROVIDER, KOMPYLA_LLM_MODEL

# Build and start the UI
docker compose up          # foreground — logs visible
docker compose up -d       # detached — runs in background
```

The UI is available at `http://localhost:8501`.

> **Important:** always use `docker compose up`, not Docker Desktop's GUI **Run** button. The GUI skips the port mapping and the container will be unreachable.

### Configuration

All settings are passed via environment variables. `docker-compose.yml` reads them from `.env` automatically.

| Variable | Default | Description |
|---|---|---|
| `KOMPYLA_KB` | `/kb` | Path inside the container to the active KB |
| `KOMPYLA_KB_PATH` | `./my_kb` | Host directory mounted to `/kb` |
| `KOMPYLA_PORT` | `8501` | Host port for the Streamlit UI |
| `KOMPYLA_LLM_PROVIDER` | auto-detected | `ollama \| anthropic \| openai \| gemini \| groq` |
| `KOMPYLA_LLM_MODEL` | provider default | Model name override |
| `ANTHROPIC_API_KEY` | — | Anthropic Claude API key |
| `OPENAI_API_KEY` | — | OpenAI API key |
| `GEMINI_API_KEY` | — | Google Gemini API key |
| `GROQ_API_KEY` | — | Groq API key |
| `OLLAMA_BASE_URL` | `http://ollama:11434` | Ollama endpoint (within Docker network) |
| `SERPER_API_KEY` | — | Google Search via Serper |
| `BRAVE_API_KEY` | — | Brave Search API |
| `EXA_API_KEY` | — | Exa neural search (requires `kompyla[search]`, already in the image) |
| `SERPAPI_API_KEY` | — | SerpAPI multi-engine search (requires `kompyla[search]`, already in the image) |
| `GITHUB_TOKEN` | — | GitHub API token (raises rate limit) |

### Mounting your KB

Your KB lives on the **host** and is mounted into the container. The KB uses relative paths in its database, so it can be moved or shared freely.

```bash
# Set the KB path in .env or inline:
KOMPYLA_KB_PATH=/data/my_research_kb docker compose up -d

# Or in .env:
KOMPYLA_KB_PATH=/data/my_research_kb
```

The first time you point at an empty directory, the UI shows a **First-run setup** screen where you type your research domain and let the LLM generate the schema.

### Compose profiles

`docker-compose.yml` defines one always-on service (`kompyla-ui`) plus four optional profiles:

#### `--profile ollama` — bundled offline LLM

```bash
docker compose --profile ollama up
```

Starts an `ollama/ollama` container alongside the UI. The two are on the same Docker network; the UI reaches Ollama at `http://ollama:11434` automatically.

After starting, pull a model:

```bash
docker compose exec ollama ollama pull llama3.2
```

Set in `.env`:

```env
OLLAMA_BASE_URL=http://ollama:11434
KOMPYLA_LLM_PROVIDER=ollama
KOMPYLA_LLM_MODEL=llama3.2
```

#### `--profile scheduler` — background research daemon

```bash
docker compose --profile scheduler up -d
```

Runs a second container that executes the full research cycle (retrieve → compile → lint → gaps) on the configured interval. The schedule is stored in `kompyla.yaml` inside the KB. Configure it via the UI's **Maintain → Schedule** tab or:

```bash
docker compose --profile cli run --rm cli schedule --enable --interval 24
```

#### `--profile cli` — one-shot CLI commands

```bash
# Run any kompyla command against the mounted KB.
# The cli service's entrypoint is already `kompyla` — don't repeat it in the command,
# and --profile cli is required even though the service is also named explicitly.
docker compose --profile cli run --rm cli status
docker compose --profile cli run --rm cli compile
docker compose --profile cli run --rm cli query "What are the key findings?"
docker compose --profile cli run --rm cli export "Page Title" -f html
```

The `cli` service uses the same image and mounts the same KB directory; only the entry point differs.

#### `--profile example` — demo KB (no setup needed)

```bash
docker compose --profile example up kompyla-example
```

Serves the bundled **Python Packaging** demo KB at `http://localhost:8501`. No `.env` file or KB directory required for browsing. The example index is pre-built inside the image and uses relative paths so the `/build → /app` move during the multi-stage build is transparent.

> Name the service explicitly (`kompyla-example`) — `kompyla-ui` has no profile guard of its own, so it starts by default alongside any profile you activate. Without naming a service, both containers would try to bind host port 8501.

Add an LLM key to `.env` if you also want to ask questions against the demo KB.

### Building the image

```bash
# Build with all extras (pdf + search backends)
docker compose build

# Or directly:
docker build -t kompyla:latest .
```

The build runs `examples/python-packaging/init_index.py` to pre-populate the demo KB index. No network access is required at build time beyond downloading Python packages.

### Useful Docker commands

```bash
# Check what provider the container sees
docker compose exec kompyla-ui python -c "
from kompyla.config import KompylaConfig
cfg = KompylaConfig.load()
print('provider:', cfg.llm.provider)
print('model:', cfg.llm.model)
"

# Follow logs
docker compose logs -f kompyla-ui

# Stop everything
docker compose down

# Stop and wipe volumes (ollama models)
docker compose down -v
```

---

## 4. Explore the bundled example KB

Kompyla ships with a pre-built **Python Packaging** knowledge base under `examples/python-packaging/`. It demonstrates what compiled wiki pages look like without needing to run the full pipeline.

### Via Docker (zero setup)

```bash
docker compose --profile example up kompyla-example
# Open http://localhost:8501
```

### Via CLI (local install)

```bash
# One-time: build the SQLite index from the pre-written wiki pages
python examples/python-packaging/init_index.py

# Then browse or query:
kompyla serve --kb examples/python-packaging
kompyla status --kb examples/python-packaging
kompyla query "How do I publish a package to PyPI?" --kb examples/python-packaging
```

The example contains 4 compiled wiki pages (pyproject.toml, Virtual Environments, Publishing to PyPI, pip and Dependencies) and 1 raw source document.

---

## 5. Create your first knowledge base

### Via the UI

```bash
kompyla serve --kb ./my_kb
```

If the KB doesn't exist yet, the UI shows a **First-run setup** screen. Type your research domain (e.g. `electric vehicles`) and click **Initialise KB**. The LLM generates the schema and the app reloads.

### Via the CLI

```bash
kompyla init "electric vehicles" --path ./ev_kb
cd ev_kb
```

What gets created:

```
ev_kb/
├── kompyla.yaml         Domain config
├── index/
│   ├── schema.yaml      LLM-generated schema (page types, entities, seed queries)
│   └── meta.db          SQLite metadata index (paths stored as relative)
├── raw/                 Empty — filled by Retrieve
├── wiki/                Empty — filled by Compile
└── outputs/             Empty — filled by Export
```

The schema is the backbone: it defines what topics to search for and how to structure compiled pages.

---

## 6. Retrieve — fetch sources

Kompyla pulls from **web search, arXiv, GitHub, RSS feeds, and YouTube transcripts**. All fetched documents land in `raw/` as markdown files.

### UI — Retrieve tab

Open the sidebar and click **Retrieve**. Two sub-tabs:

#### Fetch URL

Paste any URL (web page or YouTube video) and click **Fetch**. Kompyla:
- Auto-detects YouTube links and fetches the transcript instead of HTML
- Checks for duplicates via SHA-256 content hash — re-fetching the same page is a no-op
- Saves to `raw/web/` or `raw/youtube/` and updates the metadata index

#### Search Sources

Runs the **retrieval orchestrator** — the same engine as `kompyla search`.

1. Enter a query, or leave blank to use the schema's seed queries
2. Select sources (web, arxiv, github, rss, youtube)
3. Adjust **Max results per source** (default 5)
4. Optionally check **Skip relevance filter** to accept everything without LLM scoring
5. Click **Search**

Post-run summary:

| Metric | Meaning |
|---|---|
| Fetched | Total documents returned by all connectors |
| After dedup | Unique documents (content-hash dedup applied) |
| Accepted | Passed the relevance filter (or all, if filter skipped) |
| Saved | Actually written to `raw/` |

### CLI equivalents

```bash
# Use schema seed queries across all enabled sources
kompyla search

# Custom query, specific sources
kompyla search "solid-state batteries" --sources web,arxiv

# Fetch a single URL
kompyla fetch https://example.com/article

# Fetch a YouTube transcript
kompyla add-youtube https://www.youtube.com/watch?v=...
```

---

## 7. Compile — turn raw docs into wiki pages

Compilation transforms raw content into structured, interlinked wiki pages via the LLM.

- **New topic** → a new wiki page is created
- **Existing topic** → a second LLM pass merges the new information into the existing page

### UI — Compile tab

The tab shows how many documents are pending. Click **Compile all pending**. A progress bar and status line update per document. When done, `index/index.md` is rebuilt automatically.

### CLI

```bash
kompyla compile
```

```
Compiling 3 document(s) using llama-3.3-70b-versatile...
  solid_state_batteries_abc12345.md → wiki/solid_state_batteries.md
  ev_market_overview_def67890.md → wiki/ev_market_overview.md
Done. 3 page(s) written. Index updated at index/index.md
```

### What a wiki page looks like

```yaml
---
title: Solid-State Batteries
type: technology
confidence: 0.82
sources:
  - raw/arxiv/solid_state_batteries_abc12345.md
created: "2026-01-15"
updated: "2026-05-29"
tags: [batteries, energy-storage]
---

# Solid-State Batteries

## Summary

...2–4 sentence factual summary...

## Overview

...structured content with [[WikiLinks]] to related pages...
```

The `confidence` score (0–1) reflects how well-supported the content is by its sources. Pages below the threshold (default 0.6) appear in Maintain → Lint.

---

## 8. Browse and search the wiki

### Browse tab

Filter pages by **page type** and **minimum confidence**, then select a page from the dropdown to read it. Three metrics are shown per page: confidence, type, and last updated date.

### Search tab

Full-text search across all wiki pages. Enter a query and the first 20 matching pages appear as expandable cards, each showing the matching context snippet followed by the first 2000 characters of the page.

### CLI

```bash
kompyla status        # KB summary: page count, raw doc count, avg confidence
```

---

## 9. Ask questions

The **Ask tab** queries the wiki in natural language. The LLM reads relevant pages and composes a cited answer.

1. Type your question
2. Optionally check **Save answer back to wiki as synthesis page** — useful for capturing derived knowledge
3. Click **Ask**

### CLI

```bash
kompyla query "What is the current energy density of solid-state batteries?"
kompyla query "What is the current energy density of solid-state batteries?" --save
```

---

## 10. Maintain — keep the KB healthy

As the KB grows, pages go stale, links break, and gaps appear. The **Maintain tab** has four sub-tabs.

### Lint

Runs four deterministic checks:

| Check | What it finds |
|---|---|
| Broken links | `[[WikiLinks]]` pointing to pages that don't exist |
| Low-confidence pages | Pages below the confidence threshold (default 0.6) |
| Stale pages | Pages not updated within the stale window (default 180 days) |
| Orphan pages | Pages no other page links to |

Results are shown as sortable tables. A full markdown report is saved to `outputs/`.

**CLI:** `kompyla lint`

### Gaps

Detects missing knowledge — topics the KB should cover but doesn't.

Two methods:
- **Broken-link gaps** — deterministic: every `[[WikiLink]]` pointing nowhere becomes a search query
- **LLM topic gaps** — the model looks at the schema and existing pages and suggests missing topics

Check **Skip LLM topic suggestions** for the fast deterministic-only version.

After detection, check **Auto-fill detected gaps** and click **Fill gaps via retrieval** to immediately run the orchestrator on all gap queries.

**CLI:** `kompyla gaps` / `kompyla gaps --no-llm` / `kompyla gaps --auto-fill`

### Feedback

Record qualitative signals about page quality.

**Add sub-tab:** select a page, choose a signal (`excellent`, `wrong`, `outdated`, `unclear`), add an optional note.

**View sub-tab:** lists all recorded feedback (page, signal, note, date) — the most recent 50 rows.

**Apply sub-tab:** converts signals into confidence score adjustments:

| Signal | Confidence delta |
|---|---|
| excellent | +10% |
| unclear | −5% |
| outdated | −10% |
| wrong | −20% |

Pages that drop below 50% are flagged for re-research.

**CLI:** `kompyla feedback "Page Title" --signal wrong --note "outdated stats"` / `kompyla feedback --list` / `kompyla feedback --apply`

### Schedule

Configure a periodic research cycle (retrieve → compile → lint → gaps).

- Toggle **Enable scheduled runs** and set the **interval in hours**
- Click **Save schedule** to persist
- Click **Run now** to trigger immediately and see a summary

**CLI:** `kompyla schedule --enable --interval 24` / `kompyla schedule --run-now` / `kompyla schedule --daemon` / `kompyla schedule --status`

---

## 11. Export — share your knowledge

The **Export tab** has three sub-tabs.

### Page export

**Single page:**
1. Select the page from the dropdown
2. Choose a format: `html`, `md`, `docx`, `pptx`, `pdf`, `marp`
3. Click **Export** — a download button appears immediately

**Entire KB** (check **Export entire KB**):
- `html` — single HTML file with all pages linked in a navigation table
- `md` — single markdown bundle with all pages concatenated

> PDF export requires WeasyPrint: `pip install "kompyla[pdf]"` — already included in the Docker image.

**CLI:** `kompyla export "Page Title" -f html` / `kompyla export --all -f md`

### Slides

Generates a [Marp](https://marp.app) markdown slide deck from any wiki page. H2 headings become slide boundaries.

1. Select a page
2. Optionally check **Show HTML preview inline**
3. Click **Generate Marp slides** — downloads a `.marp.md` file

**CLI:** `kompyla slides "Page Title"` / `kompyla slides "Page Title" --html`

### Charts

Click **Regenerate charts** to build three PNG charts from KB metadata:
- **Confidence histogram** — distribution of page confidence scores
- **Pages by type** — breakdown by page type
- **Raw docs by source** — documents per source type

The PNGs are written to `outputs/charts/` and shown inline. The same charts appear in the **Stats** view (§12).

**CLI:** `kompyla chart` — regenerates the same three PNGs under `outputs/charts/` (prints their paths; says `No data to chart yet` on an empty KB).

---

## 12. Stats — KB metrics at a glance

The **Stats tab** is a read-only dashboard — no LLM required, safe to open on any KB.

Four headline metrics across the top:

| Metric | Meaning |
|---|---|
| Wiki pages | Compiled pages in `wiki/` |
| Raw docs | Total documents in `raw/` |
| Pending | Raw docs not yet compiled |
| Avg confidence | Mean confidence across all pages |

Below them are the three KB charts (confidence histogram, pages by type, raw docs by source) — the same PNGs produced by the Export → Charts tab and `kompyla chart`. Click **Refresh charts** to regenerate them from current metadata; they are read from `outputs/charts/`.

### CLI equivalents

```bash
kompyla status        # the four headline metrics as a text table
kompyla chart         # (re)generate the PNG charts under outputs/charts/
```

`kompyla status` also breaks raw docs down by source type — see §8.

---

## 13. Advanced — training data and cross-referencing

### Synth Q&A

Generates a JSONL file of `(prompt, completion)` pairs for LLM fine-tuning from high-confidence wiki pages.

1. Set **Min confidence** (default 0.7)
2. Set **Q&A pairs per page** (default 3)
3. Click **Generate training data** — downloads `training_data.jsonl`

**CLI:** `kompyla synth --min-conf 0.7 --pairs 3 --out training.jsonl`

### Crossref

Finds shared topics between this KB and a second KB on a different domain using Jaccard similarity on page terms.

1. Enter the path to the second KB
2. Set the similarity threshold (default 0.15 — lower finds more, weaker connections)
3. Optionally check **Annotate connections with LLM notes**
4. Click **Find connections**

A markdown report is saved to `outputs/` and offered as a download.

**CLI:** `kompyla crossref --kb-target /path/to/other/kb --threshold 0.15`

---

## 14. Automate — scheduled research cycles

### Via the UI

Go to **Maintain → Schedule**, toggle it on, set the interval, and click **Save schedule**. Use **Run now** to test immediately.

### Via Docker (recommended for production)

```bash
# Start the scheduler as a background service alongside the UI
docker compose --profile scheduler up -d

# Or scheduler only (if UI is running separately)
KOMPYLA_KB_PATH=./my_kb docker compose --profile scheduler up -d scheduler
```

### Via the CLI daemon

```bash
kompyla schedule --enable --interval 24
# Blocks indefinitely — run in a tmux session or as a systemd unit
kompyla schedule --daemon
```

---

## 15. Use Kompyla as an Agent Skill

If you're already working inside a coding agent session (Claude Code, Cursor, Codex, or any other Agent Skills-compatible host) and want it to build or maintain a KB without leaving that session or configuring a separate LLM key, Kompyla ships `skills/kompyla-research/` — a plain [Agent Skill](https://agentskills.io).

This is a different workflow from §§1–14: the host agent's own model does the reasoning (compiling sources into pages, merging, suggesting gaps, answering questions), while a bundled script does only the deterministic file/index/link work — retrieval and dedup, the SQLite index, page rendering, keyword ranking. The script never imports `kompyla.llm` and needs no LLM API key of its own. Pages it writes are byte-identical to `kompyla compile` output, so a KB can be worked on from both the standalone app and the skill interchangeably.

### Install

```bash
mkdir -p ~/.claude/skills
cp -r skills/kompyla-research ~/.claude/skills/
pip install kompyla   # the script imports kompyla in-process — must be importable
```

Other agent hosts use their own skills directory; the folder itself is a portable, installer-agnostic package.

### Requirements

- **An existing KB.** The skill never creates one — scaffold it first with the standalone CLI (needs its own configured LLM provider, see §1):
  ```bash
  kompyla init "electric vehicles" --path ./ev_kb
  ```
  The bundled `examples/python-packaging` KB also works as a quick test target.
- Retrieval-source keys (`SERPER_API_KEY`, `GITHUB_TOKEN`, …) are only needed for the ingest operation, exactly as for the standalone CLI.

### The five operations

Once installed, just ask the agent host to work on your KB — it drives `scripts/kompyla_skill.py <subcommand> --kb <path>` itself, following the instructions in `SKILL.md`:

| Operation | What happens |
|---|---|
| **Ingest** | `retrieve` fetches and dedups sources into `raw/` — same connectors as `kompyla search`, but with no relevance filter (the host agent reviews results manually before compiling) |
| **Compile** | `pending` lists raw docs → the agent turns each into page JSON → `existing-page` checks whether to merge → `write-page` renders, indexes, and links it |
| **Query** | `ask-context` returns ranked page excerpts → the agent answers with `[[Page Title]]` citations → `save-answer` optionally files the answer as a synthesis page |
| **Lint** | `lint` runs the same deterministic health checks as `kompyla lint` (broken links, stale pages, orphans, low confidence) |
| **Gaps** | `gaps` returns broken-link queries directly, plus schema/page context the agent uses to suggest missing topics |

The exact command syntax and JSON contracts are documented in [`skills/kompyla-research/SKILL.md`](../skills/kompyla-research/SKILL.md) — that file is the operational reference the agent host actually follows; this section is just the orientation for a human setting it up.

### What it doesn't cover

Creating a KB, the scheduler, and the DOCX/PPTX/Marp/PDF/chart exporters stay in the standalone app only — for those, drop back to the CLI or UI (§§2–14).

---

## 16. Tips for faster runs

**Switch to Groq** — the fastest provider by a wide margin, and free. Set `GROQ_API_KEY` and `KOMPYLA_LLM_PROVIDER=groq`. Default model: `llama-3.3-70b-versatile`.

**Skip the relevance filter for trusted sources** — the filter makes one LLM call per document. Disable for curated sources:

```yaml
# ~/.kompyla/config.yaml
retrieval:
  use_relevance_filter: false
```

Or check **Skip relevance filter** in Retrieve → Search Sources, or pass `--no-filter` to `kompyla search` for a one-off run.

**Reduce `max_per_source`** — fewer documents per query means fewer compile calls. Start with 3 when prototyping.

**Use `--no-llm` for gap detection** — `kompyla gaps --no-llm` runs only the deterministic broken-link check, which is instant.

**Run lint before gaps** — broken links found by lint become gap queries automatically.

---

## 17. Troubleshooting

### "No LLM provider configured" / provider defaults to Ollama when it shouldn't

Kompyla auto-detects the provider from whichever API key is set. To override completely, set both variables:

```bash
export KOMPYLA_LLM_PROVIDER=groq
export KOMPYLA_LLM_MODEL=llama-3.3-70b-versatile
```

Verify what the app sees:

```bash
# Local — call load_env_once() first, or KompylaConfig.load() won't see keys
# that live only in a `.env` file (it reads os.environ, nothing else).
python -c "from kompyla.config import KompylaConfig, load_env_once; load_env_once(); c=KompylaConfig.load(); print(c.llm.provider, c.llm.model)"

# Docker
docker compose exec kompyla-ui python -c "
from kompyla.config import KompylaConfig
cfg = KompylaConfig.load()
print('provider:', cfg.llm.provider)
print('model:', cfg.llm.model)
"
```

### Docker: "localhost refused to connect"

Use `docker compose up`, not Docker Desktop's GUI **Run** button. The GUI skips port mapping:

```bash
docker compose up -d       # correct
docker compose ps          # verify it's running and port is mapped
```

### Docker: UI starts but shows "No KB found"

The KB directory on the host is not mounted or doesn't exist yet. Check:

```bash
echo $KOMPYLA_KB_PATH          # should be set to a real path
ls "${KOMPYLA_KB_PATH:-./my_kb}"  # should exist
docker compose ps              # confirm the volume is mounted
```

If the directory is empty, the UI shows a **First-run setup** screen — that is expected. Type your domain and click **Initialise KB**.

### Docker: `docker compose run --rm cli ...` fails with "no such service" or a Typer error about an unknown command

Two common causes:
1. **Missing `--profile cli`** — the `cli` service is profile-gated; pass `--profile cli` even when you also name the service explicitly: `docker compose --profile cli run --rm cli status`.
2. **Repeating `kompyla` in the command** — the `cli` service's entrypoint is already `kompyla`, so `docker compose --profile cli run --rm cli kompyla status` runs `kompyla kompyla status` and fails. Drop the leading `kompyla`.

### Docker: LLM provider not detected inside the container

Confirm the `.env` file is in the same directory as `docker-compose.yml` and keys are set:

```bash
docker compose exec kompyla-ui env | grep -E "GROQ|ANTHROPIC|OPENAI|GEMINI|KOMPYLA_LLM"
```

### YouTube transcript fetch fails

Transcripts must be enabled on the video. If disabled, the UI shows a warning. Try a different video, or use a different language code (`youtube_languages` in `config.yaml`).

### PDF export: "PDFExportNotAvailable"

WeasyPrint is not installed (local only — the Docker image includes it). Install the optional extra:

```bash
pip install "kompyla[pdf]"
```

WeasyPrint requires system libraries on Linux:

```bash
sudo apt install libcairo2 libpango-1.0-0 libpangocairo-1.0-0
```

### Compile produces empty or skipped pages

If a raw document has no meaningful content (empty file, extraction failure), `compile_document` returns `None` and skips it. Check the raw file:

```bash
kompyla status   # shows pending count
cat raw/<filename>.md   # inspect the raw content
```

If the file is empty, re-fetch the URL or use a different source.

### Confidence scores are low for all pages

Usually means thin or off-topic source material. Try:
1. Fetching more sources on the topic
2. Re-compiling — the LLM merge pass incorporates new evidence into existing pages
3. Using a more specific search query

---

For architecture internals, extending the Streamlit UI, or contributing a new LLM provider or source connector, see **README.md**'s Architecture and Contributing sections.
