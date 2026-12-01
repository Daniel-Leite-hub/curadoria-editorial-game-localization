# Editorial Game Localization Pipeline (`JA + EN → PT-BR`)

[![CI](https://github.com/Daniel-Leite-hub/curadoria-editorial-game-localization/actions/workflows/ci.yml/badge.svg)](https://github.com/Daniel-Leite-hub/curadoria-editorial-game-localization/actions/workflows/ci.yml)
[![Python 3.10+ (Stdlib Only)](https://img.shields.io/badge/Python-3.10%2B%20(stdlib%20only)-3776AB?logo=python&logoColor=white)](scripts/)
[![Tests: 69 Passing](https://img.shields.io/badge/Tests-69%20Unit%20%26%20CLI%20Tests-2ea44f)](scripts/tests/test_curadoria.py)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Methodology: ISO 17100 / MQM](https://img.shields.io/badge/Methodology-ISO%2017100%20%2F%20MQM-purple)](references/red_team.md)

> 🌐 **Language:** [**Português (BR)**](README.md) | English

A **deterministic context-engineering and sociolinguistic framework** for **two-pass direct game localization** from a **Sovereign Japanese (`JA`) + Structural English (`EN`) dyad into Brazilian Portuguese (`PT-BR`)**, designed for high-reasoning LLMs and agentic workflows.

Built with **~4,250 lines of zero-dependency Python** (`stdlib` only) and backed by **69 automated regression tests**, this project solves real-world failure modes of LLM-assisted game localization — **Post-Editese**, **Context Rot**, **Voice Drift**, **EN-pivot flattening of *yakuwarigo***, **broken procedural tokens (`{weapon}`, `{item}`)**, and **self-preference bias in QA**.

---

## Why This Exists (Problems Solved)

Most AI localization pipelines rely on naive prompting or post-editing machine-translated drafts. In narrative-heavy RPGs and visual novels (50,000+ lines), that breaks down fast:

| Failure Mode | What Goes Wrong in Standard LLM Pipelines | How This Framework Solves It |
| :--- | :--- | :--- |
| **Post-Editese & EN Contamination** | Post-editing drafts anchors syntax to clumsy MT; translating via EN inherits invented jokes (*punch-ups*) and loses *keigo*/*yakuwarigo*. | **Direct Dyad Translation (`--strip-draft`):** strips drafts & 3rd-language columns by default (~40% token savings); enforces **Principle P0** (`JA` sovereign over `EN`, logged in `ja_en_divergence_watch`). |
| **Overthinking / Lexical Ennoblement** | Deep-reasoning models "literaturize" simple soldier/youth lines into stiff bookish prose. | **Anti-Ennoblement Guardrails (P0)** + Brazilian Portuguese sociolinguistic rules (`você/te`, null objects `[ø]`, initial proclisis, `a gente`) vs. formal clitics. |
| **Context Rot / Telegraphic Drift** | Quality drops and lines get overly compressed toward the end of long scenes. | **2-Pass Cognitive Budget:** full-scene global read (~120–180 lines → `scene_brief.json`) followed by **35–50 line sub-batches** + intrinsic length-ratio drift detector. |
| **Character Voice Drift** | Over 50+ hours, distinct characters converge into the same generic voice. | **Two-Layer Few-Shot Voice Shielding:** fixed `canonical_voice_anchors` + density-filtered `voice_exemplars` from SQLite (skips micro-lines like *"Sim."*) + `address_matrix` + `current_narrative_state`. |
| **Glossary Bloat & CJK False Positives** | Massive glossaries blow up context windows; short kanji terms (e.g., `気`) misfire on common words (`気持ち`, `元気`). | **Scene Spotlight:** inline per-line `_pins`, contextual `address_matrix` pruning, `exclude_compounds` CJK filtering, and indexed `query-glossary`. |
| **Broken Tags & Runtime Gender Bugs** | Translating `"your {weapon}"` as `"seu {weapon}"` breaks grammatical gender when `{weapon}` is feminine (*Espada*). | **Deterministic Hard Gate:** validates control/tag parity (decoupling `\n` for beat alignment), blocks determiners/possessives before procedural tokens, checks CPS and font glyph atlases. |
| **Self-Preference & Hyper-Criticism in QA** | Asking the same LLM to review its own output misses flaws—or invents nitpicks that ruin natural speech. | **Doubly-Blind Red Team MQM:** cross-model audit on key scenes (~5% of corpus) with mandatory **Null Calibration** (`issues: []` if no objective defect) and Hard Gate verification (`mqm-report`). |

---

## Architecture & Pipeline

```mermaid
flowchart TD
    DB[("SQLite Catalog\n(id, original JA, text_en, ...)")] --> SP["gerenciador_spotlight.py\nextract-spotlight"]
    GM[("Master Glossary JSON\n(Characters, Terms, Leitmotivs,\nstory_state, handoff)")] --> SP

    SP -->|"strip-draft + inline _pins +\npruned address_matrix +\ndensity-filtered voice_exemplars"| DOS["dossie_cena_ativa.json\n(Asymmetric Bookending)"]

    DOS --> P1["Pass 1: Global Scene Diagnosis\nscene_brief.json + validate-brief\n(Turning Point, Arcs, JA x EN Watch)"]
    P1 --> P2["Pass 2: Direct Translation & Table Read\nSub-batches of 35-50 lines"]

    P2 --> VAL["validador_editorial.py\nHard Gate + Soft Gate\n(Tags, {vars}, CPS, Glyphs, PB Lint)"]
    VAL -->|"Rejected (exit 1)"| P2
    VAL -->|"Approved (exit 0)"| APP["apply-subbatch\nSQLite Write + rolling_translated_tail\n+ Boundary Echo Audit"]

    APP --> CLOSE["Block Closure\n--require-full-stamp\n+ Context Rot Detector"]
    CLOSE --> WB["write-back\nAtomic Merge + Timestamped Backups"]
    CLOSE -.->|"Key Scenes (~5%)"| RT["Doubly-Blind Red Team MQM\nmqm-report + Null Calibration"]
    CLOSE --> F4["Phase 4 & 6\naudit-canon (Drift/Hash) &\nexport-lqa / resolve-lqa"]
```

---

## Before vs. After Showcase

| Phenomenon | Sovereign `JA` | Structural `EN` | Generic LLM / MT Output | Pipeline Output (`PT-BR`) | Rule Enforced |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **EN Ennoblement / Divergence** | `はい。` *(soldier under ambush)* | *"Why, certainly!"* | *"Certamente, meu senhor!"* | **"Sim!"** | **P0 (`ja_en_divergence_watch`)** — `JA` overrides `EN` inflation. |
| **Procedural Variable Shielding** | `{weapon}を構えろ！` | *"Ready your `{weapon}`!"* | *"Equipe **seu** `{weapon}`!"* *(breaks if feminine)* | **"Empunhe `{weapon}`!"** | **Hard Gate (Zero-Contraction)** — blocks determiners before `{weapon}`. |
| **Beat Alignment (`—`)** | `裏切り者は宰相――` | *"The traitor is the chancellor—"* | *"O chanceler foi quem nos traiu—"* | **"Quem nos traiu foi o chanceler—"** | **Criterion 1 & 2 (End-Focus)** — secret lands on the exact cut. |
| **Spoken Brazilian Portuguese** | `その手紙、見たか？—昨日見たぞ。` | *"Did you see that letter? —I saw it yesterday."* | *"Você viu esta carta? —Eu a vi ontem."* | **"Viu essa carta aí? —Vi ontem."** | **Criterion 6 & 9** — null object `[ø]` + binary deixis (`esse` + `aí`). |
| **CJK Compound Trap** | `気持ちは分かりますが…` | *"I understand how you feel..."* | *(False glossary alert for `気 => Ki`)* | **Zero false positive** *(only pins `気` in `気を集中しろ`)* | **`exclude_compounds`** (`["気持ち", "元気", ...]`). |

---

## 1-Minute Quickstart (Executable Demo)

Requires **Python 3.8+** only — zero `pip install` needed.

### 1. Run the End-to-End Demo Pipeline
Executes an 8-stage walkthrough on a temporary copy of [`demo/catalogo_demo.sqlite`](demo/catalogo_demo.sqlite) (spotlight extraction with `_pins` & matrix pruning, brief validation, Hard Gate intentionally blocking a defective sub-batch, validated sub-batch persistence, full-stamp closure, `audit-canon`, and `export-lqa`):

```bash
python -B demo/run_demo.py
```

### 2. Run the 69-Test Regression Suite

```bash
python -B -m unittest discover -s scripts/tests -v
```

---

## Repository Structure

Designed with **True Progressive Disclosure** so AI agents load only the exact documentation required by their role (Orchestrator, Curator, or Red Team Auditor):

```text
├── SKILL.md                          # Core orchestration protocol, P0–C12 index, 2-pass cycle
├── README.md / README.en.md          # Portfolio documentation (PT-BR / EN)
├── LICENSE                           # MIT License
├── references/
│   ├── criterios_editoriais.md       # Principle P0 + 12 Canonical Linguistic & Dramatic Criteria
│   ├── tecnico_tokens.md             # Tag parity, {var} morphosyntactic shielding, CPS, glyphs
│   ├── red_team.md                   # Doubly-blind cross-model MQM protocol & Null Calibration
│   ├── schemas.md                    # JSON & SQLite contracts (brief, sub-batch, delta, dossier)
│   └── ferramental_cli.md            # Complete CLI command & flag reference
├── scripts/
│   ├── gerenciador_spotlight.py      # Spotlight extractor, brief/MQM validator, write-back, LQA (~2,380 LOC)
│   ├── validador_editorial.py        # Deterministic Hard Gate & editorial Soft Gate linter (~1,875 LOC)
│   └── tests/
│       └── test_curadoria.py         # 69 unit & end-to-end CLI regression tests (~1,180 LOC)
├── examples/                         # Validated JSON artifacts (brief, sub-batch, delta, MQM report)
└── demo/                             # Self-contained SQLite demo & 8-stage CLI walkthrough
```

---

## Core Design Highlights

* **Standalone SQLite Engine:** Works out of the box on any localization SQLite database containing `id`, `original`, and `approved_text` (plus optional `text_en`, `speaker`, `addressee`, `scene_id`, `duration_ms`, `next_ids`). Automatically migrates an immutable audit trail (`curation_history`) with NFC SHA-256 `source_hash` tracking.
* **Atomic Writes & Rolling Backups:** Every `write-back` uses atomic temp-file replacement (`os.replace`) and preserves timestamped backups in `.backups/` with canon-change protection (`--accept-canon-change` + mandatory reason).
* **SQL Injection Hardening & Read-Only Queries:** Strict SQL identifier validation (`^[A-Za-z_][A-Za-z0-9_]*$`) and SQLite read-only mode (`?mode=ro`) during inspection/extraction.
* **Three-Horizon Narrative Memory:** Combines Macro (`story_state` + per-character `current_narrative_state`), Meso (`scene_brief.json`), and Micro (`rolling_translated_tail` updated in-place on `apply-subbatch` + cross-batch boundary echo check).

---

## License

Released under the [MIT License](LICENSE).
