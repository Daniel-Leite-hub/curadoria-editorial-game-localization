<p align="center">
  <img src="docs/assets/curadoria-en.svg" width="100%" alt="Game localization into Brazilian Portuguese. A messenger names the traitor just as the line cuts off.">
</p>

<p align="center">
  <a href="https://github.com/Daniel-Leite-hub/curadoria-editorial-game-localization/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/Daniel-Leite-hub/curadoria-editorial-game-localization/ci.yml?branch=main&amp;label=tests" alt="Tests and demos on main"></a>
  <a href="scripts/curadoria.py"><img src="https://img.shields.io/badge/Python-3.10%2B-3776ab?logo=python&amp;logoColor=white" alt="Python 3.10 or later"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-65549b" alt="MIT license"></a>
</p>

<p align="center">
  <strong><a href="https://github.com/Daniel-Leite-hub/curadoria-editorial-game-localization/releases/download/v7.2.0/curadoria-editorial-game-localization-v7.2.0.zip">Download the v7.2.0 skill</a></strong> &nbsp;·&nbsp;
  <strong><a href="https://daniel-leite-hub.github.io/curadoria-editorial-game-localization/?lang=en">Try the live demo</a></strong><br>
  <a href="https://github.com/Daniel-Leite-hub/curadoria-editorial-game-localization/releases/tag/v7.2.0">Release notes</a> &nbsp;·&nbsp;
  <a href="README.md" lang="pt-BR">Português (BR)</a>
</p>

**Translate game dialogue into Brazilian Portuguese without losing the character’s voice.** This Codex skill brings together the scene, the glossary and what each character knows at that point in the story. Codex coordinates peer review. The Python tools check engine commands and save proposals in SQLite while keeping approved lines available for export.

**New in v7.2.0** &nbsp; [One author per block](references/blocos.md) · [Independent MQM review](references/red_team.md) · [116 tests](#how-the-116-tests-run)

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

[Open the interactive demo in English](https://daniel-leite-hub.github.io/curadoria-editorial-game-localization/?lang=en#review) to choose reviewers, retry a batch and see what still needs an in-game check. This browser simulation keeps your edits on the page.

To run the actual CLI, use **Python 3.10 or later** from the repository root or the extracted skill directory. The demo uses the standard library and a temporary copy of the fictional SQLite catalog. It runs offline.

```bash
python -B demo/run_review.py
```

The [script](demo/run_review.py) simulates two authors. Ana writes the first block and Beto reviews it. They switch roles for the second. The script rejects self-review, retries both writes without duplicate records and checks that the plot twist receives an independent audit.

> **6 of 6 lines accounted for**<br>
> 5 proposals · 1 pending visual check · 0 new approvals

## Install in Codex

1. Download the [v7.2.0 ZIP](https://github.com/Daniel-Leite-hub/curadoria-editorial-game-localization/releases/download/v7.2.0/curadoria-editorial-game-localization-v7.2.0.zip). Use the [published SHA-256 checksum](https://github.com/Daniel-Leite-hub/curadoria-editorial-game-localization/releases/download/v7.2.0/curadoria-editorial-game-localization-v7.2.0.zip.sha256) to verify it.
2. If you are updating, back up the previous folder outside the skills directory. Extract the ZIP into `$HOME/.codex/skills/` or `$CODEX_HOME/skills/` if you use a custom location.
3. The ZIP already includes the skill folder. Check that the path ends in `skills/curadoria-editorial-game-localization/SKILL.md` and start a new Codex session.

**Try this prompt**

> Use `$curadoria-editorial-game-localization` to review scene `SCN_01_EMBOSCADA` on a copy of the demo catalog. Compare lines 101 and 102 with the Japanese and explain what changes if we follow the English. Show me the Brazilian Portuguese proposals without saving or approving them.

For your own game, map the occurrence key, primary language, supporting language and source of engine commands in a [SQLite profile](profiles/entries.json). The example uses `scene_id` and `id` together so a line number can recur in another scene. Start with a copy made by `backup`, which includes committed changes in SQLite’s write-ahead log.

## From a first reading to approval

1. **Read the scene.** Identify the speakers, choices, turning point and any differences between sources. In `direct` mode, write from the sources before seeing a draft. In `review` mode, compare the existing translation and the most recent editorial decision.
2. **Assign peer review.** For two or more blocks, the lead agent assigns one distinct subagent to each block. Each author reviews someone else’s work. Independent blocks can run in parallel. For a continuous story, the lead saves and checks the previous block and shares updated context before the next author starts translating.
3. **Validate the exact revision.** Only the lead writes to SQLite. The CLI checks coverage, reviewer identity and the version reviewed. An edited proposal needs a fresh review. Replaying the same batch returns the original receipt.
4. **Audit pivotal scenes.** Prologues, plot twists, key deaths, climaxes and epilogues require an independent Multidimensional Quality Metrics (MQM) review unless the user explicitly waives it. Record unresolved visual or audio questions for in-game linguistic quality assurance (LQA).
5. **Approve within the authorized scope.** A decision can be a proposal or a documented question. Check approvals separately before exporting.

<details>
<summary><strong>CLI commands and migration from version 6</strong></summary>

| Task | Profile-based commands |
| --- | --- |
| Prepare a scene | `backup` → `status` → `prepare` → `validate-brief` |
| Validate and save one block | `check` → `apply` |
| Review and save multiple blocks | `review-block` → `check-blocks` → `apply-blocks` |
| Check terminology and export in-game questions | `audit-canon` and `export-lqa` |
| Prepare a blind audit and record findings | `mqm-input` → `mqm-report --record` |
| Check decisions and approvals separately | `close --level decisions` and `close --level approved` |

The profile-based CLI requires an authorized `approve` action and the `--approve` flag. **The classic `apply-subbatch` command writes to the approved field.** Use one writer per round. Check the [migration guide](references/operacao.md), [classic CLI](references/ferramental_cli.md) and [v6 data formats](references/schemas.md) before moving a project. Classic history and glossary files require a separate migration.

</details>

<details>
<summary><strong>Game controls and translation studios</strong></summary>

A profile can protect literal engine controls such as `@i` and `@/i` while allowing the text between them to change. Configure glyph limits and reading speed for the game. The process report flags repetition and changes in length for editorial review.

If available, `$traducao-jogos-ptbr` helps set up the project and `$ptbr-translation-studio` handles extraction, rebuilding and export checks. Both skills are optional and separate from this ZIP. The [Ar tonelico adapter](profiles/artonelico.json) requires a compatible local Studio. The demo ships with fictional data.

</details>

## How the 116 tests run

**All 116 tests passed locally for v7.2.0**, including three integrations that exercise a compatible Studio on isolated catalog copies. [GitHub Actions](https://github.com/Daniel-Leite-hub/curadoria-editorial-game-localization/actions/workflows/ci.yml) runs the suite on Python 3.10, 3.12 and 3.13. Each run passes 113 tests and skips the three that need the local Studio. Both offline demos run on each version.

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
