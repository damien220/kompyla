# kompyla-research — Kompyla as an Agent Skill

`kompyla-research` is an [Agent Skill](https://agentskills.io) that exposes
Kompyla's research-KB engine — retrieve, compile, query, lint, gaps — inside
Claude Code, Cursor, Codex or any other skills-compatible agent. It is a *thin*
wrapper: `scripts/kompyla_skill.py` performs only the deterministic work
(multi-source retrieval and dedup, the SQLite metadata index, page rendering and
frontmatter, broken-link analysis, keyword ranking) by importing the `kompyla`
package in-process, while every LLM-judgement step — compiling a source into
page JSON, merging pages, suggesting topic gaps, answering questions — is done
by the host agent's own model, per the instructions in `SKILL.md`. The script
never imports `kompyla.llm`, so **the skill needs no LLM API key of its own**,
unlike the standalone app with its five configurable providers.

## Install

The Agent Skills spec distributes a skill as a plain folder, so installing is a
copy:

```bash
# Claude Code (user-level); Cursor/Codex/others use their own skills directory
mkdir -p ~/.claude/skills
cp -r skills/kompyla-research ~/.claude/skills/

# the script imports kompyla in-process, so the package must be importable
pip install kompyla
```

Third-party installers (e.g. `npx add-skill <repo-url>`) copy the same folder
and work too; nothing in the skill depends on a particular installer.

## Requirements

- Python 3.11+ with the `kompyla` package importable.
- **An existing Kompyla knowledge base.** This skill never creates one —
  scaffold it first with the standalone CLI: `kompyla init "<domain>" --path
  ./my_kb` (that step needs the CLI's own configured LLM provider). The
  `examples/python-packaging` KB in this repo works as a test target.
- No API key for the skill itself. Retrieval-source keys (`SERPER_API_KEY`,
  `GITHUB_TOKEN`, …) are only needed for the `retrieve` operation, exactly as
  for the CLI.

## What it does not cover

Creating a KB (`kompyla init`), the scheduler, the Streamlit UI, and the
DOCX/PPTX/Marp/PDF/chart exporters stay in the standalone app — run `kompyla
--help` for those.
