# Kompyla — Manual Testing Checklist

A pre-release smoke test. Run top to bottom; each step has one **Expect** line so you know pass/fail without guessing. With a Groq key this takes under 15 minutes.

This is a QA runbook, not a feature reference — for what each command/view does, see `howto.md`.

> Tick `- [ ]` as you go. If any **Expect** fails, stop and file it before continuing.

---

## 1. Install from zero

- [ ] `git clone https://github.com/Damien220/Kompyla.git && cd Kompyla`
- [ ] `python -m venv .venv && source .venv/bin/activate`
- [ ] `pip install -e ".[dev]"`
  - **Expect:** install completes with no dependency-resolution errors.
- [ ] `kompyla --help`
  - **Expect:** the command table lists `init, compile, status, search, fetch, query, lint, gaps, export, slides, chart, serve, schedule, crossref, feedback, synth, add-youtube`.
- [ ] `pytest`
  - **Expect:** full suite passes (no network/LLM needed), ~70 tests, 0 failures.
- [ ] (optional) `ruff check kompyla/ && mypy --config-file mypy.ini kompyla/`
  - **Expect:** ruff reports no errors; mypy completes (advisory).

---

## 2. Get a free LLM key working (Groq)

Groq's free tier needs no credit card and is the fastest option for a smoke test. Get a key at [console.groq.com](https://console.groq.com).

- [ ] Create `.env` in the repo root with exactly:

  ```env
  GROQ_API_KEY=gsk_your_key_here
  KOMPYLA_LLM_PROVIDER=groq
  KOMPYLA_LLM_MODEL=llama-3.3-70b-versatile
  ```

- [ ] `chmod 600 .env` (silences the group/other-readable warning)
- [ ] Verify what the app resolves:

  ```bash
  python -c "from kompyla.config import KompylaConfig, load_env_once; load_env_once(); c=KompylaConfig.load(); print(c.llm.provider, c.llm.model)"
  ```

  - **Expect:** prints `groq llama-3.3-70b-versatile`.

---

## 3. CLI pipeline end-to-end (throwaway KB)

Runs the whole retrieve → compile → query → maintain → export chain on a disposable KB.

- [ ] `kompyla init "solid state batteries" --path ./qa_kb`
  - **Expect:** `KB initialised at .../qa_kb` with non-zero page types, entity categories, and seed queries.
- [ ] `cd qa_kb`
- [ ] Add a source. Most reliable (no search API key needed):

  ```bash
  kompyla fetch https://en.wikipedia.org/wiki/Solid-state_battery
  ```

  - **Expect:** `Saved → raw/web/...md`. (Re-running the same URL prints `Already in raw/ ... skipped`.)
  - Alternative (exercises the orchestrator; web uses the keyless DDG fallback and can be flaky):
    `kompyla search "solid state battery electrolyte" --sources web --max 3 --no-filter`
    → **Expect:** a summary table with `Saved to raw/ ≥ 1`.

- [ ] `kompyla status`
  - **Expect:** `Raw docs (total) ≥ 1` and `Pending compilation ≥ 1`.
- [ ] `kompyla compile` (run it from root directory and not from the kb directory)
  - **Expect:** `Done. N page(s) written.` with `N ≥ 1`; `index/index.md` mentioned.
- [ ] `kompyla status`
  - **Expect:** `Wiki pages ≥ 1`, `Pending compilation 0`, an `Avg confidence` percentage.
- [ ] `kompyla query "What is a solid-state battery?"` --kb qa_kb (pointing at the kb dir using --kb argument)
  - **Expect:** a coherent, cited natural-language answer (not an error, not empty).
- [ ] `kompyla lint`
  - **Expect:** a lint report path is printed and the report renders (broken links / stale / low-confidence / orphan sections).
- [ ] `kompyla gaps --no-llm`
  - **Expect:** prints a `Broken-link gaps` count instantly (deterministic, no LLM). `kompyla gaps` (with LLM) additionally lists topic-gap queries.
- [ ] `kompyla export "<a title from status/index>" -f md`
  - **Expect:** `Exported → outputs/<slug>.md`; the file exists and contains the page body.
- [ ] (optional) `kompyla chart`
  - **Expect:** `Generated N chart(s)` and PNGs under `outputs/charts/` (or `No data to chart yet` on a tiny KB).
- [ ] `cd ..`

---

## 4. UI smoke test

####lsof -ti:8000 | xargs kill -9

- [ ] `kompyla serve --kb ./qa_kb`
  - On WSL2 / a devcontainer / a remote server, add `--host 0.0.0.0`.
  - **Expect:** console prints `Starting Streamlit on http://localhost:8501`.
- [ ] Open `http://localhost:8501`.
  - **Expect:** the app loads with a left sidebar listing 9 views: Browse, Search, Ask, Retrieve, Compile, Maintain, Export, Stats, Advanced.
- [ ] **Retrieve** → Fetch URL: paste a URL, click **Fetch**.
  - **Expect:** a success message; the fetched/dedup/saved summary updates.
- [ ] **Compile**: click **Compile all pending**.
  - **Expect:** progress bar runs to completion; pending count drops to 0.
- [ ] **Browse**: pick a page from the dropdown.
  - **Expect:** page renders with confidence / type / updated metrics.
- [ ] **Ask**: type a question, click **Ask**.
  - **Expect:** a cited answer appears.
- [ ] **Maintain** → Lint tab → **Run lint**.
  - **Expect:** the four expandable result groups (broken links, low-confidence, stale, orphans) render.
- [ ] **Export** → Page export: select a page, format `html`, click **Export**.
  - **Expect:** a **Download** button appears.
- [ ] **Stats**: open the tab.
  - **Expect:** four headline metrics show; **Refresh charts** renders the confidence/type/source charts.
- [ ] Stop the server with `Ctrl-C`.

---

## 5. Docker smoke test

Confirms the documented container path and guards the recurring port-mapping regression.

- [ ] `cp .env.example .env` and set your `GROQ_API_KEY` (plus provider/model as in §2).
- [ ] `docker compose up` (or `docker compose up -d`)
  - **Use `docker compose up`, NOT Docker Desktop's GUI "Run" button** — the GUI skips the `8501:8501` port mapping and the UI becomes unreachable.
  - **Expect:** logs show Streamlit starting; no crash loop.
- [ ] Open `http://localhost:8501`.
  - **Expect:** the UI loads (first-run setup screen if the mounted KB is empty — that is expected).
- [ ] Confirm the container resolved the provider:

  ```bash
  docker compose exec kompyla-ui python -c "from kompyla.config import KompylaConfig; c=KompylaConfig.load(); print(c.llm.provider, c.llm.model)"
  ```

  - **Expect:** prints `groq llama-3.3-70b-versatile`.

- [ ] `docker compose down`
  - **Expect:** containers stop cleanly.

---

## 6. Known-good exit criteria

The smoke test **passes** only if all of these are true:

- [ ] `pip install -e ".[dev]"` succeeded and `pytest` was green (~70 tests).
- [ ] `kompyla --help` listed all 17 commands.
- [ ] The provider resolved to `groq` in both the local check and inside Docker.
- [ ] The CLI pipeline produced: ≥1 raw doc → ≥1 compiled wiki page → a cited `query` answer → a lint report → an exported file.
- [ ] The UI loaded at `localhost:8501` and Retrieve → Compile → Browse/Ask → Maintain → Export → Stats all worked without a traceback.
- [ ] `docker compose up` served a reachable UI at `localhost:8501` and `docker compose down` stopped cleanly.
- [ ] No unhandled exception or traceback surfaced in any terminal or the browser during the run.

Delete the throwaway KB when done: `rm -rf qa_kb`.
