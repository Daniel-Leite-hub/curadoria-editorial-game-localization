# Pipeline de Curadoria Editorial para Localização de Jogos (`JA + EN → PT-BR`)

[![CI](https://github.com/Daniel-Leite-hub/curadoria-editorial-game-localization/actions/workflows/ci.yml/badge.svg)](https://github.com/Daniel-Leite-hub/curadoria-editorial-game-localization/actions/workflows/ci.yml)
[![Python 3.10+ (Stdlib Only)](https://img.shields.io/badge/Python-3.10%2B%20(stdlib%20puro)-3776AB?logo=python&logoColor=white)](scripts/)
[![Testes: 69 Passando](https://img.shields.io/badge/Testes-69%20Testes%20Automatizados-2ea44f)](scripts/tests/test_curadoria.py)
[![Licença: MIT](https://img.shields.io/badge/Licen%C3%A7a-MIT-blue.svg)](LICENSE)
[![Metodologia: ISO 17100 / MQM](https://img.shields.io/badge/Metodologia-ISO%2017100%20%2F%20MQM-purple)](references/red_team.md)

> 🌐 **Idioma:** Português (BR) | [**English**](README.en.md)

Framework **determinístico de engenharia de contexto e sociolinguística** para **tradução autoral direta e curadoria dramática em 2 passagens** a partir da **Díade Japonês Soberano (`JA`) + Inglês Estrutural (`EN`) para Português Brasileiro (`PT-BR`)**, projetado para LLMs de raciocínio profundo (*high-reasoning*) e fluxos agênticos.

Construído com **~4.250 linhas de Python puro sem dependências externas** (`stdlib`) e coberto por **69 testes automatizados de regressão**, o projeto ataca de forma determinística as falhas reais de localização de jogos assistida por IA: **Post-Editese**, ***Context Rot***, ***Voice Drift***, **apagamento de *yakuwarigo* pelo pivô em inglês**, **quebra de variáveis procedurais (`{weapon}`, `{item}`)** e **viés de autopreferência em QA**.

---

## Por que este projeto existe (Problemas Resolvidos)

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

## Comparativo Antes vs. Depois

| Fenômeno | `JA` Soberano | `EN` Estrutural | Saída Genérica de LLM / MT | Saída do Pipeline (`PT-BR`) | Regra Aplicada |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Enobrecimento / Divergência `EN`** | `はい。` *(soldado em emboscada)* | *"Why, certainly!"* | *"Certamente, meu senhor!"* | **"Sim!"** | **P0 (`ja_en_divergence_watch`)** — `JA` vence o enobrecimento do `EN`. |
| **Blindagem de Variável Procedural** | `{weapon}を構えろ！` | *"Ready your `{weapon}`!"* | *"Equipe **seu** `{weapon}`!"* *(quebra no feminino)* | **"Empunhe `{weapon}`!"** | **Hard Gate (Contração Zero)** — bloqueia determinantes antes de `{weapon}`. |
| ***Beat Alignment* (`—`)** | `裏切り者は宰相――` | *"The traitor is the chancellor—"* | *"O chanceler foi quem nos traiu—"* | **"Quem nos traiu foi o chanceler—"** | **Critérios 1 e 2 (*End-Focus*)** — revelação no corte exato. |
| **Sociolinguística do PB Falado** | `その手紙、見たか？—昨日見たぞ。` | *"Did you see that letter? —I saw it yesterday."* | *"Você viu esta carta? —Eu a vi ontem."* | **"Viu essa carta aí? —Vi ontem."** | **Critérios 6 e 9** — objeto nulo `[ø]` + dêixis binária (`esse` + `aí`). |
| **Armadilha de Composto CJK** | `気持ちは分かりますが…` | *"I understand how you feel..."* | *(Falso alerta terminológico para `気 => Ki`)* | **Zero falso positivo** *(só fixa `気` em `気を集中しろ`)* | **`exclude_compounds`** (`["気持ち", "元気", ...]`). |

---

## Teste em 1 Minuto (Demo Executável)

Requer apenas **Python 3.8+** — nenhuma instalação via `pip` é necessária.

### 1. Rodar o Walkthrough Completo da Demo
Executa 8 etapas em uma cópia temporária de [`demo/catalogo_demo.sqlite`](demo/catalogo_demo.sqlite) (extração do spotlight com `_pins` e poda da matriz, validação do brief, Hard Gate barrando um sub-lote com defeitos intencionais, validação e gravação do sub-lote aprovado, fechamento `--require-full-stamp`, `audit-canon` e `export-lqa`):

```bash
python -B demo/run_demo.py
```

### 2. Rodar a Suíte de 69 Testes de Regressão

```bash
python -B -m unittest discover -s scripts/tests -v
```

---

## Estrutura do Repositório

Organizado com ***True Progressive Disclosure*** para que agentes de IA carreguem apenas os arquivos exigidos pelo papel (Orquestrador, Curador ou Auditor Red Team):

```text
├── SKILL.md                          # Governança central, índice P0–C12 e ciclo em 2 passagens
├── README.md / README.en.md          # Documentação de portfólio (PT-BR / EN)
├── LICENSE                           # Licença MIT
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

## Licença

Distribuído sob a [Licença MIT](LICENSE).
