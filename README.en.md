<p align="center">
  <img src="docs/assets/curadoria-en.svg" width="100%" alt="Game localization into Brazilian Portuguese. A messenger names the traitor just as the line cuts off.">
</p>

<p align="center">
  <a href="https://github.com/Daniel-Leite-hub/curadoria-editorial-game-localization/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/Daniel-Leite-hub/curadoria-editorial-game-localization/ci.yml?branch=main&amp;label=tests" alt="Tests and demos on main"></a>
  <a href="scripts/curadoria.py"><img src="https://img.shields.io/badge/Python-3.10%2B-3776ab?logo=python&amp;logoColor=white" alt="Python 3.10 or later"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-65549b" alt="MIT license"></a>
</p>

<p align="center">
  <strong><a href="https://daniel-leite-hub.github.io/curadoria-editorial-game-localization/?lang=en">Try the interactive demo</a></strong> &nbsp;·&nbsp;
  <a href="#how-the-149-tests-run">149 tests</a> &nbsp;·&nbsp;
  <a href="README.md" lang="pt-BR">Português (BR)</a>
</p>

**Translate game dialogue into Brazilian Portuguese without losing the character’s voice.** This Codex skill brings together the scene, the glossary and what each character knows at that point in the story. Codex coordinates peer review. The Python tools check engine commands and save proposals in SQLite while keeping approved lines available for export.

**New in v7.5.0** · [Optional GPT + Gemini, solo by default](references/dupla.md) · [Full translations](references/integral.md) · [Read-aloud review for each revision](references/revisao.md) · [Two-stage MQM audit](references/red_team.md)

Solo mode remains the default. To add an independent translation, ask Codex to **review this block with GPT and Gemini in parallel**. This requires a signed-in Antigravity CLI and permission to send the selected lines to Google. Inspect the local preview first. Codex compares the drafts locally and keeps the external response out of the catalog.

Can the messenger name the traitor before he runs out of breath? Translate the entire line first, including the interruption. If a timing check flags the result, take the full text into the game and discuss any cuts after seeing the scene.

## An ambush in six lines

> **Messenger** — Eu vi as cartas ontem! Quem nos traiu foi o chanceler—

The messenger gets cut off as he names the traitor. Start with “The chancellor betrayed us” and the player learns the answer too soon. “The one who betrayed us was the chancellor—” saves the reveal for the interruption.

In the [sample scene](demo/scene_brief_demo.json), Japanese guides meaning and tone. English provides a second reading. Here are three choices the reviewers made in Brazilian Portuguese.

| Draft → proposal | Why change it? |
| --- | --- |
| **102 · Guard**<br>Certamente! → **Sim!** | The Japanese reply *はい。* is brief. Following the English *Why, certainly!* would make the guard sound oddly formal in the middle of an ambush. |
| **103 · Aldric**<br>Espada da Manhã → **Espada da Aurora** | The name matches the glossary. The color tags still wrap the full name. |
| **104 · Bram**<br>equipe seu `{weapon}` → **empunhe `{weapon}`** | The game could insert *escudo* (shield) or *espada* (sword). Dropping the possessive avoids guessing the item’s grammatical gender. |

Line 106 stays open until someone checks the scene for visual clues about the guard’s gender. [Read all six decisions and notes](demo/sublote_aprovado_demo.json).

## Try the review workflow

[Open the interactive demo in English](https://daniel-leite-hub.github.io/curadoria-editorial-game-localization/?lang=en#review) to preserve a first draft, record a read-aloud review, choose a peer reviewer and retry a batch. In the final audit, record a reading of the sources before revealing the Brazilian Portuguese text. This browser simulation keeps your edits on the page.

To run the actual CLI, use **Python 3.10 or later** from the repository root or your local skill directory. The demo uses the standard library and a temporary copy of the fictional SQLite catalog. It runs offline.

```bash
python -B demo/run_review.py
```

The [script](demo/run_review.py) simulates two authors, a Portuguese reader and an auditor. Ana writes the first block and Beto reviews it. They switch roles for the second. The script rejects self-review, retries both writes without duplicate records and checks that the scene stays open until the independent audit is complete.

> **6 of 6 lines accounted for**<br>
> 5 proposals · 1 pending visual check · 0 new approvals

## Install in Codex

Start with the [`main` branch](https://github.com/Daniel-Leite-hub/curadoria-editorial-game-localization/tree/main). Choose **Code → Download ZIP**, extract the archive and rename the folder containing `SKILL.md` to `curadoria-editorial-game-localization`.

1. If you are updating, back up the previous folder outside the skills directory.
2. Place the `curadoria-editorial-game-localization` folder in `$HOME/.codex/skills/` or `$CODEX_HOME/skills/` if you use a custom location.
3. Check that the path ends in `skills/curadoria-editorial-game-localization/SKILL.md` and start a new Codex session.

**Try this prompt**

> Use `$curadoria-editorial-game-localization` to review scene `SCN_01_EMBOSCADA` on a copy of the demo catalog. Compare lines 101 and 102 with the Japanese and explain what changes if we follow the English. Show me the Brazilian Portuguese proposals without saving or approving them.

For your own game, map the occurrence key, primary language, supporting language and source of engine commands in a [SQLite profile](profiles/entries.json). The example uses `scene_id` and `id` together so a line number can recur in another scene. Start with a copy made by `backup`, which includes committed changes in SQLite’s write-ahead log.

## From a first reading to approval

1. **Read the full scene.** Identify speakers, choices, shifts in tone and differences between sources. In `direct` mode, draft before seeing an existing translation. In `review` mode, examine the current text too. Validate the reading, check voice samples and preserve the first version with `seal`.
2. **Listen to the dialogue.** An independent reader sees only the Portuguese lines and reads them aloud to check rhythm, voice and repetition. Record this assessment before peer review.
3. **Check each revision.** For two or more blocks, the lead assigns one distinct subagent per block. Each author reviews another block after the read-aloud check. Edits require fresh reviews. Only the lead writes to SQLite. In a continuous story, verify the previous write and hand over updated context before the next translation starts.
4. **Audit every scene under protocol 7.4.** An independent auditor records a reading of the sources before receiving the translation. The Multidimensional Quality Metrics (MQM) audit checks each line for omissions, additions and changes of intent. Only legacy pivotal scenes without a separate MQM requirement qualify for an explicit waiver.
5. **Approve within the authorized scope.** A decision can be a proposal or a documented question. Check approvals separately before exporting. Route visual and audio questions to in-game linguistic quality assurance (LQA).

<details>
<summary><strong>CLI commands and migration from version 6</strong></summary>

| Task | Profile-based commands |
| --- | --- |
| Prepare a scene | `backup` → `status` → `prepare --integral` → `validate-brief` → `seal` |
| Record the read-aloud review | `oral-input` → `record-review --stage oral` |
| Validate and save one block | `check` → `apply` |
| Review and save multiple blocks | `review-block` → `record-review --stage cross` → `check-blocks` → `apply-blocks` |
| Check terminology and export in-game questions | `audit-canon`, `export-fit` and `export-lqa` |
| Prepare a blind audit and record findings | `mqm-input --sources-only` → `mqm-input --reading` → `mqm-report --record` → `review-history` |
| Check decisions and approvals separately | `close --level decisions` and `close --level approved` |

The profile-based CLI requires an authorized `approve` action and the `--approve` flag. **The classic `apply-subbatch` command writes to the approved field.** Use one writer per round. Check the [migration guide](references/operacao.md), [classic CLI](references/ferramental_cli.md) and [v6 data formats](references/schemas.md) before moving a project. Classic history and glossary files require a separate migration.

</details>

<details>
<summary><strong>Game controls and translation studios</strong></summary>

A profile can protect literal engine controls such as `@i` and `@/i` while allowing the text between them to change. Configure glyph limits and reading speed for the game. The process report flags repetition and changes in length for editorial review.

If available, `$traducao-jogos-ptbr` helps set up the project and `$ptbr-translation-studio` handles extraction, rebuilding and export checks. Both skills are optional and installed separately. The [Ar tonelico adapter](profiles/artonelico.json) requires a compatible local Studio. The demo ships with fictional data.

</details>

## How the 149 tests run

**All 149 tests passed locally for v7.5.0**, including three integrations that exercise a compatible Studio on isolated catalog copies. [GitHub Actions](https://github.com/Daniel-Leite-hub/curadoria-editorial-game-localization/actions/workflows/ci.yml) runs the suite on Python 3.10, 3.12 and 3.13. Without Studio, the suite includes 146 tests and skips three optional integrations. Both offline demos run on each version.

| Coverage | Tests |
| --- | ---: |
| [Classic CLI and editorial checks](scripts/tests/test_curadoria.py) | 72 |
| [Profiles and SQLite catalog](scripts/tests/test_codex.py) | 18 |
| [Blocks and peer review](scripts/tests/test_blocos.py) | 15 |
| [Full-scene reading and translation](scripts/tests/test_integral.py) | 13 |
| [Versioned reviews and blind audits](scripts/tests/test_revisao.py) | 8 |
| [Continuity and quality rules](scripts/tests/test_regras.py) | 9 |
| [Ar tonelico Studio integration](scripts/tests/test_studio_artonelico.py) | 3 |

```bash
python -B scripts/curadoria.py --version
python -B -m unittest discover -s scripts/tests -v
python -B demo/run_demo.py
```

The [classic demo](demo/run_demo.py) deliberately breaks a color tag and adds a possessive before a variable. It then checks the corrected batch on a temporary copy and exports the remaining visual question. To run the [three optional tests](scripts/tests/test_studio_artonelico.py), set `CURADORIA_ARTONELICO_CATALOGO` to a compatible test catalog copy and `CURADORIA_ARTONELICO_STUDIO` to the trusted Studio directory.

## Reference

The project guides and editorial examples are in Brazilian Portuguese.

| Task | Resources |
| --- | --- |
| Translate dialogue | [Voice, meaning and timing](references/criterios_editoriais.md) · [Controls, variables and layout](references/tecnico_tokens.md) |
| Coordinate authors | [Skill instructions](SKILL.md) · [Peer review and narrative order](references/blocos.md) |
| Audit quality | [MQM protocol](references/red_team.md) · [Sample findings](examples/parecer_mqm_exemplo.json) |
| Integrate another game | [Profiles, formats and commands](references/operacao.md) · [Codex configuration](agents/openai.yaml) |

---

**[Daniel Leite](https://github.com/Daniel-Leite-hub)** · Systems Analysis and Development, IFPI · Piauí, Brazil<br>
[LinkedIn](https://www.linkedin.com/in/danielnunesleitedev/) · [MIT license](LICENSE)
