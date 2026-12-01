---
name: curadoria-editorial-game-localization
description: >-
  Tradução autoral direta e curadoria dramática em 2 passagens (ISO 17100) da Díade JA (Soberano) + EN (Estrutural)
  para PT-BR (sem 3º idioma nem rascunho prévio), calibrada para LLMs de raciocínio profundo. Cobre contexto global,
  personalidade/yakuwarigo, glossário escalável (_pins, matriz podada, query-glossary), audit-canon, Red Team MQM e LQA.
license: MIT
metadata:
  version: v6.0.0
  author: Daniel
---

# Tradução Autoral Direta e Curadoria Dramática (`JA + EN → PT-BR`)

Framework determinístico e sociolinguístico para tradução autoral direta em 2 passagens a partir da Díade **`JA` (Soberano) + `EN` (Apoio Estrutural)**, calibrado para **LLMs de raciocínio profundo (*high-reasoning*)**.

## 0. Mapa da Skill (*True Progressive Disclosure*) e Escopo

Carregue apenas os arquivos exigidos pelo papel e pelo eixo do bloco:

| Arquivo | Conteúdo | Quando carregar |
| :--- | :--- | :--- |
| `SKILL.md` (este) | Governança, Díade `JA+EN`, ciclo em 2 passagens, memória, glossário escalável e travas | **Orquestrador** (integral) e **Curador** (§1, §3, §4, §5) |
| [`references/criterios_editoriais.md`](references/criterios_editoriais.md) | Princípio P0 (Soberania do `JA` + Anti-Enobrecimento) + 12 Critérios Canônicos | **Curador** em narrativa e **Red Team** (em UI/Sistema: use `active_guidelines` + C6, C7, C10, C12) |
| [`references/tecnico_tokens.md`](references/tecnico_tokens.md) | Paridade de tags, blindagem morfossintática de variáveis, glifos, CPS e anti-Goodhart | Quando houver variáveis `{...}`/`%s`, tags especiais ou restrição de fonte/CPS |
| [`references/schemas.md`](references/schemas.md) | Contratos JSON (`scene_brief`, sub-lote, delta, dossiê com `_pins`, parecer MQM) | Consulta pontual ao estruturar artefatos |
| [`references/red_team.md`](references/red_team.md) | Dupla cegueira, calibração nula (`issues: []`) e tipologia MQM | **Exclusivo** do Auditor Red Team e do Orquestrador em cenas capitais |
| [`references/ferramental_cli.md`](references/ferramental_cli.md) | Comandos e flags de `gerenciador_spotlight.py` e `validador_editorial.py` | Consulta pontual de CLI |

> [!NOTE]
> **Escopo independente:** Este framework opera de forma autônoma sobre qualquer banco SQLite de localização (colunas mínimas `id`, `original`, `approved_text`) ou arquivos JSON, cobrindo tradução direta e curadoria dramática (Fase 3), harmonização retroativa `audit-canon` (Fase 4) e LQA in-game (Fase 6). Extração binária, fontes, ponteiros e empacotamento de patches pertencem à camada externa de engenharia do motor do jogo.

---

## 1. Governança, Díade Direta e Calibração para Modelos *High-Reasoning*

1. **Tradução Direta da Díade (`JA + EN → PT-BR`) sem Rascunho Prévio:**
   - **Zero Rascunho e Zero 3º Idioma:** Traduza diretamente da Díade (`extract-spotlight` oculta por padrão `draft_text`, traduções não aprovadas, colunas de 3º idioma e chaves vazias/nulas). Erradica ancoragem sintática (*Post-Editese*) e economiza ~40% de tokens por fala.
   - **Cobertura de 100%:** Proibido pular micro-falas (*"はい。"*, *"なに！？"*). Toda linha é traduzida e carimbada no SQLite (`action: "translated"` → `approved_direct`; `--require-full-stamp` bloqueia omissões).
   - **Princípio P0 — Soberania do `JA`, Vigilância sobre o `EN` e Anti-Enobrecimento:** Preserve a temperatura, concisão, partículas e subtexto do `JA`. Use o raciocínio profundo do modelo para achar a expressão oral brasileira mais natural — **nunca** para rebuscar o léxico (*overthinking*) nem para herdar piadas inventadas (*punch-ups*), explicitações ou passivas do `EN`.
2. **Escopo Estrito de "Continuar":** *"Continuar"*, *"Segue"* ou *"Próximo"* avançam apenas para o próximo bloco editorial. Jamais gere patches ou instale arquivos sem pedido explícito.
3. **Orquestração Multi-Bloco (`define_subagent` / `run_workflow`):**
   - Nunca traduza múltiplos blocos no mesmo turno do agente principal.
   - Crie perfis enxutos via `define_subagent` (`curador-editorial` com `EnableWriteTools: true`, `EnableMCPTools: false`, `EnableSubagentTools: false`; `auditor-mqm` somente leitura/parecer).
   - **Sequencialidade:** Na História Principal e em cadeias de Suporte (C→B→A→S), o Bloco `N+1` só inicia após o Bloco `N` gravar `write-back` e passar nas travas. Para 20+ blocos, use `run_workflow` com `pipeline()`.
   - **Correção Extrínseca:** Ordens de ajuste devem citar o critério violado (P0 ou C1–C12) e o trecho em `JA`.

---

## 2. Fase Macro: Configuração do Projeto (Antes do Bloco 1)

1. **Díade (`init-glossary --dyad ja,en`):**
   - **`ja` (Primário Soberano):** Autoridade absoluta sobre intenção autoral, subtexto, *keigo*, *yakuwarigo* (`俺/僕/私/わし` + partículas finais `よ/ね/ぞ/ぜ/わ/かな`), dêixis (`これ/それ/あれ`), sujeito oculto e ambiguidades deliberadas.
   - **`en` (Secundário Estrutural sob Vigilância):** Apoio de desambiguação contextual, grafia ocidental oficial de nomes/topônimos e régua visual (`--expansion-ref-col text_en`). **Onde `EN` divergir de `JA`, `JA` vence 100% das vezes.**
2. **Orçamento Cognitivo (*High-Reasoning LLMs*):**
   - **1ª Passagem (Leitura Global) = Cena Completa (~120–180 falas; teto ~220):** Fronteira de cena inviolável. Se exceder ~220 falas, divida em atos internos compartilhando o mesmo `scene_brief.json`. Use `--lead-in 15 --lead-out 10` e `--choice-links-col` para escolhas não lineares.
   - **2ª Passagem (Geração) = Sub-Lotes de 35–50 Falas:** Concentra o orçamento de *thinking tokens* por fala individual, prevenindo compressão telegráfica nos itens finais (*Context Rot*).
   - **Ordem Estratégica (*Princípio da Âncora*):** (a) *RPGs:* Termos/UI → Lore → História Principal → Suportes (C→S) → NPCs; (b) *Visual Novels:* Perfis/Provas → Rota cronológica → Extras; (c) *Horror/Ambiental:* Documentos/Enigmas → Cutscenes/NPCs → HUD; (d) *Ação:* Cutscenes → Companions → Colecionáveis → Barks/HUD.
3. **Políticas (`global_core.policies`):** `--max-line-chars`, CPS (`--duration-col` + `--max-cps 17` cutscene / `14` combate / `13` infantil), glifos (`--ascii-punctuation` / `disallow_chars`), `honorifics`, `vocalizations`, `rating_target`/`profanity_ceiling`, `neutral_language`, `token_policies` e modelo autorizado para o Red Team.

---

## 3. Ciclo Micro: Tradução e Curadoria em Duas Passagens

**Pipeline:** `extract-spotlight` → 1ª Passagem (`scene_brief.json` + `validate-brief`) → 2ª Passagem em sub-lotes de 35–50 falas (`validador --json --db --dossier --lint` → `apply-subbatch --require-brief --dossier`) → Fechamento (`validador --db --dossier --lint --require-full-stamp`) → `write-back` → Red Team MQM (se cena capital) → Relatório Executivo.

1. **1ª Passagem — Diagnóstico Integral e Contrastivo `JA × EN` (`scene_brief.json`):**
   - Leia `dossie_cena_ativa.json` do início ao `recency_anchor`.
   - Grave e valide `scene_brief.json` (`validate-brief`) com: `physical_setting_and_action`, `turning_point` (`line_id` + `description`), `interlocution_map`, `character_arcs` (`entry_state`/`exit_state`), `register_and_intensity_profile` (`anti_ennoblement_guardrails`) e **`ja_en_divergence_watch`** (linhas onde o `EN` distorceu o `JA` e a estratégia fiel ao `JA` em PT-BR).
2. **2ª Passagem — Tradução Direta e *Table Read* (`sublote_NN.json`, 35–50 falas):**
   - Traduza cada linha com `action: "translated"` (ou `"pending_ingame"` com `note` obrigatória para ambiguidade visual de tela), guiado por **P0 + C1–C12 + `canonical_voice_anchors` + `voice_exemplars` + `_pins` inline da linha**.
   - Leia em voz alta para checar oralidade brasileira, *beat alignment* e ausência de ecos.
   - Valide e grave cada sub-lote com `--dossier dossie_cena_ativa.json`.
3. **Fechamento Determinístico e `write-back`:**
   - Rode `validador_editorial.py` no bloco completo com `--require-full-stamp --lint --dossier dossie_cena_ativa.json` e execute `write-back --delta delta_glossario.json`.

---

## 4. Memória em 3 Horizontes, Personalidade e Glossário Escalável

1. **Memória Narrativa em 3 Horizontes:**
   - **Macro (`story_state` + `characters.<id>.current_narrative_state`):** `chapter_synopsis` e `active_plot_threads` mantêm o arco do capítulo; `current_narrative_state` guarda na ficha de cada personagem como ele saiu de sua última cena (recuperado mesmo após várias cenas ausente).
   - **Meso (`scene_brief.json` + `ja_en_divergence_watch`):** Visão global da cena antes da 1ª linha traduzida.
   - **Micro (`rolling_translated_tail` + Fronteira SQLite):** `apply-subbatch --dossier` atualiza `dossie_cena_ativa.json` in-place com as últimas 10 falas traduzidas e audita eco de fronteira com a última linha gravada no banco do sub-lote anterior.
2. **Blindagem de Personalidade (*Anti-Voice Drift*):**
   - Combina **`canonical_voice_anchors`** (2–3 falas-âncora fixas no glossário), `core_personality`, `speech_tics_and_taboos` e **`voice_exemplars` filtrados por densidade** (ignora micro-falas como *"Sim."* quando há falas substanciais).
3. **Escalabilidade para Glossários Gigantes:**
   - ***Inline Pinning* (`_pins` por fala em `block_entries`):** Cola na própria linha os termos/leitmotivs que ocorrem nela (`"_pins": ["暁の剣 => Espada da Aurora (F,S)"]`).
   - **Poda Contextual da `address_matrix`:** Exibe na cena apenas relações com personagens presentes ou citados nela.
   - **Anti-Falso-Positivo CJK (`exclude_compounds`):** Termos curtos em kanji (ex.: `気`) listam compostos excluídos (`["気持ち", "元気"]`) para não dispararem em palavras comuns.
   - **Consulta Indexada (`query-glossary`):** Nunca abra um `glossario_consulta.json` grande com `read_file`; use `gerenciador_spotlight.py query-glossary --query "..."`.

---

## 5. Índice P0–C12, Travas de Fechamento (`[M]`/`[H]`), Red Team, Fase 4 e Fase 6

> [!IMPORTANT]
> Regras detalhadas e exemplos em **[`references/criterios_editoriais.md`](references/criterios_editoriais.md)**.

| # | Critério / Trava de Fechamento | Verificação Obrigatória (`[M]` Máquina / `[H]` Editorial) |
| :-: | :--- | :--- |
| **P0** | **Fidelidade ao `JA` e Anti-Enobrecimento** | `[H]` Soberania do `JA` sobre `EN` (`ja_en_divergence_watch`); zero enobrecimento lexical |
| **1** | **Cena, Ação Verbal e Subtexto** | `[M+H]` `validate-brief` aprovado; subtexto na mesma intensidade; *End-Focus* no fecho |
| **2** | ***Beat Alignment*, Expansão e CPS** | `[M+H]` Revelação no corte (`—`); CPS ≤ 17 cutscene / ≤ 14 combate / ≤ 13 infantil; `--expansion-ref-col` |
| **3** | **Escolhas e Ramos Não Lineares** | `[H]` Pergunta ↔ opções ↔ reações sincronizadas (`branch_context_readonly`) |
| **4** | **Vocalizações e Perfil de Glifos** | `[M+H]` Zero rubricas (`*suspiro*`, `*ri*`) `[M]`; glifos da fonte `[M]`; `laugh_signature` `[H]` |
| **5** | **Personalidade, Voz e *Yakuwarigo*** | `[H]` Identidade cega; compensação de *yakuwarigo* (`ore/boku/watashi`); `canonical_voice_anchors` |
| **6** | **Sociolinguística do PB** | `[M+H]` `você/te`, objeto nulo `[ø]`, próclise inicial e `a gente` na fala; clíticos/regência no culto |
| **7** | **Eufonia e Anti-Decalque** | `[M+H]` Zero ecos (`-ão/-mente/-ndo`) intra/inter-sub-lotes, cacófatos, gerundismo ou possessivo em corpo |
| **8** | **Culturalização e ClassInd** | `[H]` Equivalência funcional sem memes datados; teto `profanity_ceiling`; puzzles íntegros |
| **9** | **Dêixis e Verbos Cinéticos** | `[H]` Ternária no culto; `esse/aquele` + `aqui/aí/ali` na fala; `kore` anafórico → `isso`; `ir/vir` |
| **10** | **Concordância e Gênero** | `[M+H]` Protagonista variável invariável; `--ui-mode` restrito a UI; zero `(a)`/`x`/`@` `[M]` |
| **11** | **Mistérios, `_pins` e *Leitmotivs*** | `[M+H]` Sem spoiler de sujeito oculto no `JA`; `_pins` e `mandatory_terms`/`leitmotivs` (`--dossier`) `[M]` |
| **12** | **Tipologia de Reiss e Cobertura 100%** | `[M+H]` Informativa/Expressiva/Operativa; `--require-full-stamp` sem *Context Rot* + `write-back` `[M]` |

- **Relatório Executivo do Bloco:** (1) Métricas (`approved_direct`, `pending_ingame`, razão de comprimento 1ª vs. 2ª metade, expansão e CPS); (2) Síntese do `scene_brief` e divergências `JA × EN` corrigidas; (3) Delta do glossário, `story_state`, `current_narrative_state` e handoff; (4) Certificação Hard/Soft Gate e parecer MQM (se cena capital).
- **Red Team MQM em Cenas Capitais ([`references/red_team.md`](references/red_team.md)):** Modelo distinto autorizado, duplamente cego sobre `JA + EN`, calibração nula (`issues: []` se sem erros objetivos) e validação no Hard Gate (`mqm-report --db ... --dossier ... --export-subbatch propostas_rt.json`).
- **Fase 4 (`audit-canon`) e Fase 6 (`export-lqa` / `resolve-lqa`):** Ao concluir os eixos, rode `audit-canon --db ... --glossary ...` para sanar deriva retroativa e checar `source_hash`; no motor, exporte pendências com `export-lqa --markdown roteiro_lqa.md` e feche com `resolve-lqa`.
