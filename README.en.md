<p align="center">
  <img src="docs/assets/banner-en.png" alt="Editorial Game Localization Pipeline (JA + EN → PT-BR)" width="100%">
</p>

<p align="center">
  <a href="https://github.com/Daniel-Leite-hub/curadoria-editorial-game-localization/actions/workflows/ci.yml"><img src="https://github.com/Daniel-Leite-hub/curadoria-editorial-game-localization/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="https://daniel-leite-hub.github.io/curadoria-editorial-game-localization/"><img src="https://img.shields.io/badge/Live_Demo-GitHub_Pages-0ea5e9?logo=githubpages&logoColor=white" alt="Live Demo"></a>
  <a href="scripts/"><img src="https://img.shields.io/badge/Python-3.10%2B%20(stdlib%20only)-3776AB?logo=python&logoColor=white" alt="Python 3.10+"></a>
  <a href="scripts/tests/test_curadoria.py"><img src="https://img.shields.io/badge/Tests-69%20Passing-2ea44f" alt="69 Tests"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-blue.svg" alt="MIT License"></a>
  <a href="references/red_team.md"><img src="https://img.shields.io/badge/Methodology-ISO%2017100%20%2F%20MQM-purple" alt="ISO 17100 / MQM"></a>
</p>

> 🌐 **Language:** [**Português (BR)**](README.md) | English
> 🚀 **Zero setup required:** [**Launch the Interactive Browser Demo (GitHub Pages) ↗**](https://daniel-leite-hub.github.io/curadoria-editorial-game-localization/)

---

## In 15 Seconds: What Does This Project Do?

Translating large narrative games (**50,000+ dialogue lines**) with LLMs routinely breaks in production: procedural code variables cause grammatical bugs at runtime (`"Equipe seu {weapon}"`), distinct characters lose their voices over dozens of hours, and massive glossaries burn context tokens.

This repository is a **deterministic context-engineering and QA automation tool built in pure Python + SQLite** that prevents those failures before any line reaches the game's database:

* **~4,250 lines of zero-dependency Python (`stdlib`)** — runs anywhere with zero `pip install`.
* **69 automated regression tests** running continuously on **GitHub Actions** (Python 3.10, 3.12, and 3.13).
* **~40% fewer context tokens** per scene via dynamic pruning of inactive cast members and MT drafts.
* **Deterministic Hard Gate** blocking corrupted tags, procedural variable gender collisions (`{weapon}`), subtitle CPS violations, and terminology drift.

---

## Technical Pillars & Capabilities

| Domain | What the System Delivers | Stack & Practices |
| :--- | :--- | :--- |
| **Backend & Data Engineering** | Modular CLI over SQLite with automatic schema migration, atomic file replacement (`os.replace`), rolling timestamped backups, **SHA-256** audit trails, and SQL injection hardening (`?mode=ro` + strict identifier regex). | `Python 3.10+`, `SQLite`, `CLI`, `Atomic I/O`, `SHA-256` |
| **Quality & DevOps (CI/CD)** | **69 unit and end-to-end CLI integration tests**, 1-command isolated demo pipeline, and multi-version continuous integration on GitHub Actions. | `unittest`, `GitHub Actions`, `Deterministic QA`, `Regression` |
| **Applied AI & Context Engineering** | Dynamic context pruning (*Scene Spotlight*), pre/post-LLM deterministic guardrails, *Context Rot* detection, and cross-model auditing (**ISO 17100 / MQM**). | `LLMs`, `Context Engineering`, `Guardrails`, `MQM` |
| **Architecture & Documentation** | Versioned JSON/SQLite contracts, role-based *Progressive Disclosure* docs, quality benchmarks, and bilingual documentation (`PT-BR` / `EN`). | `JSON Schemas`, `Clean Docs`, `GitHub Pages` |

---

## Before vs. After Showcase (Real In-Game Impact)

| Phenomenon | Sovereign `JA` | Structural `EN` | Generic LLM / MT Output | Pipeline Output (`PT-BR`) | Rule Enforced |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Procedural Variable Shielding** | `{weapon}を構えろ！` | *"Ready your `{weapon}`!"* | *"Equipe **seu** `{weapon}`!"* *(breaks if feminine)* | **"Empunhe `{weapon}`!"** | **Hard Gate (Zero-Contraction)** — blocks determiners before `{weapon}`. |
| **EN Ennoblement / Divergence** | `はい。` *(soldier under ambush)* | *"Why, certainly!"* | *"Certamente, meu senhor!"* | **"Sim!"** | **P0 (`ja_en_divergence_watch`)** — `JA` overrides `EN` inflation. |
| **Beat Alignment (`—`)** | `裏切り者は宰相――` | *"The traitor is the chancellor—"* | *"O chanceler foi quem nos traiu—"* | **"Quem nos traiu foi o chanceler—"** | **Criterion 1 & 2 (End-Focus)** — secret lands on the exact cut. |
| **Spoken Brazilian Portuguese** | `その手紙、見たか？—昨日見たぞ。` | *"Did you see that letter? —I saw it yesterday."* | *"Você viu esta carta? —Eu a vi ontem."* | **"Viu essa carta aí? —Vi ontem."** | **Criterion 6 & 9** — null object `[ø]` + binary deixis (`esse` + `aí`). |
| **CJK Compound Trap** | `気持ちは分かりますが…` | *"I understand how you feel..."* | *(False glossary alert for `気 => Ki`)* | **Zero false positive** *(only pins `気` in `気を集中しろ`)* | **`exclude_compounds`** (`["気持ち", "元気", ...]`). |

---

## Demo in Action (No Installation Needed)

Below is the real 8-stage execution of [`demo/run_demo.py`](demo/run_demo.py) — showing the **Hard Gate deterministically blocking intentional bugs (`exit 1`)** before approving the curated sub-batch (`exit 0`), persisting to SQLite, and running the global canon audit:

<p align="center">
  <img src="docs/assets/demo-preview-en.png" alt="Real 8-stage end-to-end demo execution in SQLite" width="100%">
</p>

<details>
<summary><strong>📄 Click to view full terminal output (<code>python -B demo/run_demo.py</code>)</strong></summary>

```text
▶ 1. Scene Spotlight Extraction (--strip-draft + address_matrix pruning + _pins + voice_exemplars)
  • Active cast: ['aldric', 'bram'] (out of 5 in master glossary)
  • Pruned address_matrix relations: 3
  • Aldric voice_exemplars (skipping micro-line 'Sim.'): [1, 2]
  • Line 103: _pins = ['暁の剣 => Espada da Aurora (F,S)', '気 => Ki (M,S)']
  • Line 104 ('気持ち'): zero false positive on '気 => Ki'!
  • Line 105: _pins = ['[LEITMOTIV] 必ず迎えに行く => Eu vou te buscar, custe o que custar.']

▶ 2. Pass 1 Scene Brief Validation (validate-brief)
  ✔ Valid brief ('SCN_01_EMBOSCADA'): 2 interlocution axes, 2 arcs, turning point at line 101, 1 JA×EN divergence tracked.

▶ 3. Hard Gate Blocking Defective Sub-batch
  [HARD GATE ERRO] ID '103': Control tag mismatch — Expected: ['<color=red>', '</color>'], Got: []
  [HARD GATE ERRO] ID '103': Forbidden stage direction detected: '*suspiro*'
  [HARD GATE ERRO] ID '104': Gender/number collision risk before procedural token ('seu {weapon}')
  ✔ Deterministic block confirmed (exit code != 0).

▶ 4–6. Curated Sub-batch Validation, SQLite Persistence & Block Closure (--require-full-stamp)
  ✔ Validation passed: 6/6 items, 0 errors, 0 Soft Gate warnings.
  ✔ Persisted to SQLite (direct=5, pending_ingame=1).
  ✔ Expansion vs. text_en: median 0.972x, p90 1.048x (n=6).

▶ 7–8. Global Canon Audit (audit-canon) & In-Game LQA Export (export-lqa)
  ✔ 8 approved lines audited: 0 canon drift, 0 modified SHA-256 source hashes.
  ✔ 1 visual LQA check exported to 'lqa_pendentes.json' and 'roteiro_lqa.md'.
✅ End-to-end demo completed successfully!
```

</details>

### Run Locally in 1 Minute

Requires **Python 3.10+** only — zero `pip install` needed.

```bash
# 1. Run the 8-stage end-to-end demo on an isolated temporary copy
python -B demo/run_demo.py

# 2. Run the full 69-test regression suite
python -B -m unittest discover -s scripts/tests -v
```

---

## Technical Deep Dive: Problems Solved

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

## Repository Structure

Designed with **True Progressive Disclosure** so AI agents load only the exact documentation required by their role (Orchestrator, Curator, or Red Team Auditor):

```text
├── SKILL.md                          # Core orchestration protocol, P0–C12 index, 2-pass cycle
├── README.md / README.en.md          # Main documentation (PT-BR / EN)
├── LICENSE                           # MIT License
├── docs/
│   ├── index.html                    # Interactive GitHub Pages showcase (PT-BR / EN)
│   └── assets/                       # Banners, Social Preview (1280×640), and demo captures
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

## Author

**Daniel Leite** — Systems Analysis & Development Student (IFPI) • Brazil.
Building lightweight automation tools, game localization pipelines (`Python`/`SQLite`), native apps (`Rust`/`Kotlin`), and web software (`TypeScript`).

[![LinkedIn](https://img.shields.io/badge/LinkedIn-Daniel%20Leite-0A66C2?style=for-the-badge&logo=linkedin&logoColor=white)](https://www.linkedin.com/in/danielnunesleitedev/)
[![GitHub](https://img.shields.io/badge/GitHub-Daniel--Leite--hub-181717?style=for-the-badge&logo=github&logoColor=white)](https://github.com/Daniel-Leite-hub)
[![Interactive Demo](https://img.shields.io/badge/Live_Demo-GitHub_Pages-0ea5e9?style=for-the-badge&logo=githubpages&logoColor=white)](https://daniel-leite-hub.github.io/curadoria-editorial-game-localization/)

---

## License

Released under the [MIT License](LICENSE).
