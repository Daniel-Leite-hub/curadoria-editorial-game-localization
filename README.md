<p align="center">
  <img src="docs/assets/banner-pt.png" alt="Pipeline de Curadoria Editorial para Localização de Jogos (JA + EN → PT-BR)" width="100%">
</p>

<p align="center">
  <a href="https://github.com/Daniel-Leite-hub/curadoria-editorial-game-localization/actions/workflows/ci.yml"><img src="https://github.com/Daniel-Leite-hub/curadoria-editorial-game-localization/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="https://daniel-leite-hub.github.io/curadoria-editorial-game-localization/"><img src="https://img.shields.io/badge/Demo_Ao_Vivo-GitHub_Pages-0ea5e9?logo=githubpages&logoColor=white" alt="Demo Ao Vivo"></a>
  <a href="scripts/"><img src="https://img.shields.io/badge/Python-3.10%2B%20(stdlib%20puro)-3776AB?logo=python&logoColor=white" alt="Python 3.10+"></a>
  <a href="scripts/tests/test_curadoria.py"><img src="https://img.shields.io/badge/Testes-69%20Passando-2ea44f" alt="69 Testes"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/Licen%C3%A7a-MIT-blue.svg" alt="Licença MIT"></a>
  <a href="references/red_team.md"><img src="https://img.shields.io/badge/Metodologia-ISO%2017100%20%2F%20MQM-purple" alt="ISO 17100 / MQM"></a>
</p>

> 🌐 **Idioma:** Português (BR) | [**English**](README.en.md)
> 🚀 **Sem instalar nada:** [**Abra a Demo Interativa no Navegador (GitHub Pages) ↗**](https://daniel-leite-hub.github.io/curadoria-editorial-game-localization/)

---

## Em 15 Segundos: O Que Este Projeto Faz?

Traduzir jogos narrativos grandes (**50.000+ falas**) usando IA costuma falhar em produção: variáveis de código quebram a gramática dentro do jogo (`"Equipe seu {weapon}"`), personagens perdem sua personalidade ao longo das horas e glossários gigantes desperdiçam tokens.

Este projeto é uma **ferramenta de automação, engenharia de contexto e controle de qualidade (QA) em Python puro + SQLite** que resolve esses problemas de forma determinística antes que qualquer fala chegue ao banco de dados do jogo:

* **~4.250 linhas de Python puro (`stdlib`)** — zero dependências externas (`pip install` desnecessário).
* **69 testes automatizados** executando continuamente no **GitHub Actions** (Python 3.10, 3.12 e 3.13).
* **~40% menos tokens de contexto** por cena ao podar dinamicamente personagens ausentes e rascunhos de tradução automática.
* **Bloqueio determinístico (Hard Gate)** contra tags corrompidas, bugs de gênero em variáveis (`{weapon}`), excesso de caracteres por segundo (CPS) e deriva de glossário.

---

## Pilares Técnicos e Arquitetura

| Área | O que o sistema entrega na prática | Tecnologias & Conceitos |
| :--- | :--- | :--- |
| **Backend & Banco de Dados** | CLI modular com migração automática de esquema, escrita atômica (`os.replace`), backups datados, trilha de auditoria com hash **SHA-256** e proteção contra SQL injection (`?mode=ro` + regex de identificadores). | `Python 3.10+`, `SQLite`, `CLI`, `Atomic I/O`, `SHA-256` |
| **Qualidade & DevOps (CI/CD)** | Suíte de **69 testes unitários e de integração end-to-end**, demo executável em 1 comando sobre cópia temporária isolada e validação contínua multi-versão no GitHub Actions. | `unittest`, `GitHub Actions`, `QA Determinístico`, `Regressão` |
| **IA Aplicada & Engenharia de Contexto** | Controle fino de janela de contexto (*Scene Spotlight*), guardrails determinísticos pré/pós-LLM, prevenção de *Context Rot* e auditoria cruzada (Red Team **ISO 17100 / MQM**). | `LLMs`, `Context Engineering`, `Guardrails`, `MQM` |
| **Arquitetura & Documentação** | Contratos JSON versionados, separação documental por papel (*Progressive Disclosure*), comparativos de qualidade e documentação bilíngue (`PT-BR` / `EN`). | `JSON Schemas`, `Clean Docs`, `GitHub Pages` |

---

## Comparativo Antes vs. Depois (Impacto Real no Jogo)

| Fenômeno | `JA` Soberano | `EN` Estrutural | Saída Genérica de IA / MT | Saída do Pipeline (`PT-BR`) | Regra Aplicada |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Blindagem de Variável Procedural** | `{weapon}を構えろ！` | *"Ready your `{weapon}`!"* | *"Equipe **seu** `{weapon}`!"* *(quebra no feminino)* | **"Empunhe `{weapon}`!"** | **Hard Gate (Contração Zero)** — bloqueia determinantes antes de `{weapon}`. |
| **Enobrecimento / Divergência `EN`** | `はい。` *(soldado em emboscada)* | *"Why, certainly!"* | *"Certamente, meu senhor!"* | **"Sim!"** | **P0 (`ja_en_divergence_watch`)** — `JA` vence o enobrecimento do `EN`. |
| ***Beat Alignment* (`—`)** | `裏切り者は宰相――` | *"The traitor is the chancellor—"* | *"O chanceler foi quem nos traiu—"* | **"Quem nos traiu foi o chanceler—"** | **Critérios 1 e 2 (*End-Focus*)** — revelação no corte exato. |
| **Sociolinguística do PB Falado** | `その手紙、見たか？—昨日見たぞ。` | *"Did you see that letter? —I saw it yesterday."* | *"Você viu esta carta? —Eu a vi ontem."* | **"Viu essa carta aí? —Vi ontem."** | **Critérios 6 e 9** — objeto nulo `[ø]` + dêixis binária (`esse` + `aí`). |
| **Armadilha de Composto CJK** | `気持ちは分かりますが…` | *"I understand how you feel..."* | *(Falso alerta terminológico para `気 => Ki`)* | **Zero falso positivo** *(só fixa `気` em `気を集中しろ`)* | **`exclude_compounds`** (`["気持ち", "元気", ...]`). |

---

## Demo em Ação (Sem Precisar Instalar Nada)

A imagem abaixo mostra a execução real das **8 etapas** de [`demo/run_demo.py`](demo/run_demo.py) — incluindo o **Hard Gate reprovando bugs intencionais (`exit 1`)** e depois aprovando o sub-lote curado (`exit 0`) com persistência no SQLite e auditoria de cânone:

<p align="center">
  <img src="docs/assets/demo-preview.png" alt="Execução real da demo de 8 etapas em SQLite" width="100%">
</p>

<details>
<summary><strong>📄 Clique para ver a saída completa do terminal (<code>python -B demo/run_demo.py</code>)</strong></summary>

```text
========================================================================
▶ 1. Extração do Scene Spotlight (strip-draft + poda de address_matrix + _pins + voice_exemplars)
========================================================================
Scene Spotlight extraído com sucesso em '<temp>/dossie_cena_ativa.json' [Tradução Direta / --strip-draft ATIVO]:
  - Falas do Bloco: 6 (IDs 101–106; Lead-in: 3, Lead-out: 0)
  - Elenco Ativo na Cena: 2/5 personagens (com few-shot de voz: 1, relações podadas da matriz: 3)
  - Termos Casados: 2/2 termos (anotados inline com _pins em 2 fala(s))
  - Leitmotivs Ativos: 1
✔ Etapa concluída com sucesso (exit code 0).

Resumo do Dossiê:
  • Elenco ativo: ['aldric', 'bram'] (de 5 no mestre)
  • Entradas podadas da address_matrix: 3
  • Voice exemplars de Aldric (ignorando micro-fala 'Sim.'): [1, 2]
  • Linhas com _pins inline: 2
    - Linha 103: _pins = ['暁の剣 => Espada da Aurora (F,S)', '気 => Ki (M,S)']
    - Linha 104 ('気持ち'): zero falso positivo de '気 => Ki'!
    - Linha 105: _pins = ['[LEITMOTIV] 必ず迎えに行く => Eu vou te buscar, custe o que custar.']

========================================================================
▶ 2. Validação do Scene Brief da 1ª Passagem (validate-brief)
========================================================================
Scene Brief válido ('SCN_01_EMBOSCADA'): 2 eixo(s) de interlocução, 2 arco(s), turning point na linha 101, 1 divergência(s) JA×EN mapeada(s).
✔ Etapa concluída com sucesso (exit code 0).

========================================================================
▶ 3. Hard Gate barrando sub-lote defeituoso (rubrica, tag ausente e 'seu {weapon}')
========================================================================
[HARD GATE ERRO] ID '103': Divergência de tags de controle:
  Esperado (2): ['<color=red>', '</color>']
  Obtido   (0): []
[HARD GATE ERRO] ID '103': Rubrica teatral proibida pelo Critério 4 detectada: '*suspiro*'. Use emissão vocal natural ('Haa...', 'Uff...', 'Hehe').
[HARD GATE ERRO] ID '104': Risco de colisão de gênero/número antes de variável ('seu {weapon}'). Aplique a hierarquia de blindagem de tokens (references/tecnico_tokens.md).
Validação REPROVADA: 2 itens reprovados no Hard Gate, 0 erros de carga em 2 itens (0 avisos estilísticos do Soft Gate).
✔ Bloqueio determinístico confirmado (exit code != 0).

========================================================================
▶ 4–6. Validação do sub-lote curado, persistência SQLite e fechamento (--require-full-stamp)
========================================================================
Validação concluída: 6 itens analisados, 0 erros encontrados! (0 avisos estilísticos do Soft Gate)
Sub-lote persistido com sucesso no SQLite (6 registros: direct=5, pendente_verificacao_ingame=1).
[MÉTRICA] Expansão vs. 'text_en': mediana 0.972x, p90 1.048x (n=6).
✔ Etapa concluída com sucesso (exit code 0).

========================================================================
▶ 7–8. Auditoria retroativa (audit-canon) & Exportação LQA (export-lqa)
========================================================================
Auditoria Global concluída (8 linhas aprovadas examinadas): 0 desvio(s) de cânone e 0 origem(ns) alterada(s).
Exportação LQA concluída: 1 pendência(s) salva(s) em 'lqa_pendentes.json' e 'roteiro_lqa.md'.
✅ Demo executada de ponta a ponta com sucesso!
```

</details>

### Rodar Localmente em 1 Minuto

Requer apenas **Python 3.10+** — nenhuma instalação via `pip` é necessária.

```bash
# 1. Executar o walkthrough completo da demo (8 etapas em cópia temporária)
python -B demo/run_demo.py

# 2. Executar a suíte completa de 69 testes de regressão
python -B -m unittest discover -s scripts/tests -v
```

---

## Aprofundamento Técnico: Problemas Resolvidos

Pipelines comuns de localização com IA dependem de prompts genéricos ou de pós-edição de rascunhos de tradução automática. Em RPGs narrativos e Visual Novels (50.000+ falas), essa abordagem quebra rapidamente:

| Modo de Falha | O que dá errado em pipelines comuns de LLM | Como este framework resolve |
| :--- | :--- | :--- |
| **Post-Editese e Contaminação pelo `EN`** | Pós-editar rascunhos ancora a sintaxe em tradução mecânica; traduzir via inglês importa piadas inventadas (*punch-ups*) e apaga *keigo*/*yakuwarigo*. | **Tradução Direta em Díade (`--strip-draft`):** oculta rascunhos e colunas de 3º idioma por padrão (~40% menos tokens); impõe o **Princípio P0** (`JA` soberano sobre `EN`, mapeado em `ja_en_divergence_watch`). |
| ***Overthinking* / Enobrecimento Lexical** | Modelos de raciocínio profundo "literaturizam" falas simples de soldados ou jovens. | **Guardrails Anti-Enobrecimento (P0)** + regras explícitas de sociolinguística do PB (`você/te`, objeto nulo `[ø]`, próclise inicial, `a gente`) separadas do registro culto. |
| ***Context Rot* / Compressão Telegráfica** | A qualidade cai e as falas ficam telegráficas na segunda metade de cenas longas. | **Orçamento Cognitivo em 2 Passagens:** leitura global da cena (~120–180 falas → `scene_brief.json`) seguida de **sub-lotes de 35–50 falas** + detector intrínseco de compressão entre metades. |
| ***Voice Drift* (Deriva de Personalidade)** | Ao longo de 50+ horas de jogo, personagens distintos passam a falar todos igual. | **Blindagem de Voz em 2 Camadas:** `canonical_voice_anchors` fixos + `voice_exemplars` filtrados por densidade no SQLite (ignora micro-falas como *"Sim."*) + `address_matrix` + `current_narrative_state`. |
| **Glossários Gigantes e Falsos Positivos CJK** | Glossários grandes estouram a janela de contexto; kanjis curtos (ex.: `気`) disparam em palavras comuns (`気持ち`, `元気`). | **Scene Spotlight Escalável:** `_pins` inline por linha, poda contextual da `address_matrix`, filtro CJK `exclude_compounds` e busca indexada `query-glossary`. |
| **Tags Quebradas e Bugs de Gênero em Runtime** | Traduzir `"your {weapon}"` como `"seu {weapon}"` quebra concordância quando `{weapon}` for feminino (*Espada*). | **Hard Gate Determinístico:** valida paridade de tags/controles (desacoplando `\n` para *beat alignment*), bloqueia determinantes/possessivos antes de variáveis procedurais e valida CPS e atlas de glifos. |
| **Autopreferência e Hipercriticismo em QA** | Pedir ao mesmo LLM para revisar seu próprio texto deixa passar erros — ou inventa trocas subjetivas que esfriam a oralidade. | **Red Team MQM Duplamente Cego:** auditoria com modelo distinto em cenas capitais (~5% do corpus), **Calibração Nula obrigatória** (`issues: []` se sem erro objetivo) e validação via `mqm-report`. |

---

## Arquitetura e Pipeline

```mermaid
flowchart TD
    DB[("Catálogo SQLite\n(id, original JA, text_en, ...)")] --> SP["gerenciador_spotlight.py\nextract-spotlight"]
    GM[("Glossário Mestre JSON\n(Personagens, Termos, Leitmotivs,\nstory_state, handoff)")] --> SP

    SP -->|"strip-draft + _pins inline +\naddress_matrix podada +\nvoice_exemplars filtrados"| DOS["dossie_cena_ativa.json\n(Asymmetric Bookending)"]

    DOS --> P1["1ª Passagem: Diagnóstico Global\nscene_brief.json + validate-brief\n(Turning Point, Arcos, Divergências JA x EN)"]
    P1 --> P2["2ª Passagem: Tradução Direta e Table Read\nSub-lotes de 35-50 falas"]

    P2 --> VAL["validador_editorial.py\nHard Gate + Soft Gate\n(Tags, {vars}, CPS, Glifos, Lint PB)"]
    VAL -->|"Reprovado (exit 1)"| P2
    VAL -->|"Aprovado (exit 0)"| APP["apply-subbatch\nGravação SQLite + rolling_translated_tail\n+ Auditoria de Eco de Fronteira"]

    APP --> CLOSE["Fechamento do Bloco\n--require-full-stamp\n+ Detector de Context Rot"]
    CLOSE --> WB["write-back\nMerge Atômico + Backups Datados"]
    CLOSE -.->|"Cenas Capitais (~5%)"| RT["Red Team MQM Duplamente Cego\nmqm-report + Calibração Nula"]
    CLOSE --> F4["Fases 4 e 6\naudit-canon (Deriva/Hash) &\nexport-lqa / resolve-lqa"]
```

---

## Estrutura do Repositório

Organizado com ***True Progressive Disclosure*** para que agentes de IA carreguem apenas os arquivos exigidos pelo papel (Orquestrador, Curador ou Auditor Red Team):

```text
├── SKILL.md                          # Governança central, índice P0–C12 e ciclo em 2 passagens
├── README.md / README.en.md          # Documentação principal (PT-BR / EN)
├── LICENSE                           # Licença MIT
├── docs/
│   ├── index.html                    # Showcase interativo no GitHub Pages (PT-BR / EN)
│   └── assets/                       # Banners, Social Preview (1280×640) e capturas da demo
├── references/
│   ├── criterios_editoriais.md       # Princípio P0 + 12 Critérios Linguísticos e Dramáticos
│   ├── tecnico_tokens.md             # Paridade de tags, blindagem de {vars}, CPS e glifos
│   ├── red_team.md                   # Protocolo Red Team MQM duplamente cego e Calibração Nula
│   ├── schemas.md                    # Contratos JSON e SQLite (brief, sub-lote, delta, dossiê)
│   └── ferramental_cli.md            # Referência completa de comandos e flags CLI
├── scripts/
│   ├── gerenciador_spotlight.py      # Extrator Spotlight, validador de brief/MQM, write-back e LQA (~2.380 LOC)
│   ├── validador_editorial.py        # Hard Gate determinístico e Soft Gate editorial (~1.875 LOC)
│   └── tests/
│       └── test_curadoria.py         # 69 testes unitários e de integração CLI (~1.180 LOC)
├── examples/                         # Artefatos JSON validados (brief, sub-lote, delta, parecer MQM)
└── demo/                             # Banco SQLite demonstrativo e walkthrough CLI de 8 etapas
```

---

## Destaques de Engenharia

* **Independente de Engine:** Opera sobre qualquer SQLite de localização com `id`, `original` e `approved_text` (e colunas opcionais como `text_en`, `speaker`, `addressee`, `scene_id`, `duration_ms`, `next_ids`), auto-migrando uma trilha de auditoria (`curation_history`) com `source_hash` SHA-256 (NFC).
* **Escrita Atômica e Backups Datados:** Todo `write-back` usa gravação temporária + substituição atômica (`os.replace`), mantém cópias em `.backups/` e bloqueia alterações silenciosas de cânone sem `--accept-canon-change` + justificativa.
* **Segurança de Consultas:** Validação estrita de identificadores SQL (`^[A-Za-z_][A-Za-z0-9_]*$`) e leitura SQLite em modo somente-leitura (`?mode=ro`) nas etapas de inspeção e extração.
* **Memória Narrativa em 3 Horizontes:** Une Macro (`story_state` + `current_narrative_state` por personagem), Meso (`scene_brief.json`) e Micro (`rolling_translated_tail` atualizado in-place no `apply-subbatch` + auditoria de eco na fronteira entre sub-lotes).

---

## Autor

**Daniel Leite** — Estudante de Análise e Desenvolvimento de Sistemas (IFPI) • Piauí, Brasil.
Desenvolvo ferramentas leves de automação, localização de jogos (`Python`/`SQLite`), apps nativos (`Rust`/`Kotlin`) e projetos web (`TypeScript`).

[![LinkedIn](https://img.shields.io/badge/LinkedIn-Daniel%20Leite-0A66C2?style=for-the-badge&logo=linkedin&logoColor=white)](https://www.linkedin.com/in/danielnunesleitedev/)
[![GitHub](https://img.shields.io/badge/GitHub-Daniel--Leite--hub-181717?style=for-the-badge&logo=github&logoColor=white)](https://github.com/Daniel-Leite-hub)
[![Showcase](https://img.shields.io/badge/Demo_Interativa-GitHub_Pages-0ea5e9?style=for-the-badge&logo=githubpages&logoColor=white)](https://daniel-leite-hub.github.io/curadoria-editorial-game-localization/)

---

## Licença

Distribuído sob a [Licença MIT](LICENSE).
