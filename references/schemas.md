# Schemas de Dados: Banco, Scene Brief, Sub-Lote, Delta, Dossiê e Parecer MQM

> Contratos da CLI clássica da versão 6. Para `curadoria.py`, consulte [a migração e o formato por perfil](operacao.md), o [plano de revisão cruzada](blocos.md) e o [brief com chave composta](../examples/brief.json).

## 1. Banco SQLite (`entries` e `curation_history`)

- **Colunas obrigatórias em `entries`:** `id` (`--id-col`), `original` (`--original-col`, texto soberano `ja`), `approved_text` (`--traducao-col`, PT-BR aprovado).
- **Colunas recomendadas/opcionais:** `text_en` (apoio estrutural `en` e `--expansion-ref-col`), `speaker`/`addressee`, `scene_id` (`--scene-col`), `duration_ms` (`--duration-col`), `next_ids` (`--choice-links-col`).
- **Colunas geradas automaticamente:** `curation_status` (`approved_direct`, `approved_rewritten`, `approved_validated`, `pendente_verificacao_ingame`, `approved_lqa`) e `editorial_notes`. Colunas de rascunho (`draft_text`, `automatic_text`) e 3º idioma (`text_es`) são omitidas automaticamente pelo `extract-spotlight`.
- **Tabela `curation_history` (auto-migrada):** `history_id`, `record_id`, `scene_id`, `status`, `previous_text`, `new_text`, `source_hash` (SHA-256 curto NFC do `original`), `note`, `batch_file`, `applied_at`.

## 2. `scene_brief.json` (1ª Passagem — entrada de `validate-brief`)
Ver exemplo completo em [`examples/scene_brief_exemplo.json`](../examples/scene_brief_exemplo.json). Campos obrigatórios:
- `scene_id` (`string`), `physical_setting_and_action` (`string`);
- `turning_point`: `{"line_id": 101, "description": "..."}`;
- `interlocution_map`: `[{"speaker": "...", "direct_addressee": "...", "overhearers": [...], "gender_and_number": "..."}]`;
- `character_arcs`: `{"<char_id>": {"entry_state": "...", "exit_state": "..."}}`;
- `register_and_intensity_profile`: `{"dominant_register": "...", "emotional_temperature": "...", "anti_ennoblement_guardrails": "..."}`;
- `ja_en_divergence_watch` registra as diferenças entre as fontes. Exemplo sugerido para a CLI clássica — `[{"line_id": 102, "ja_nuance": "...", "en_divergence": "...", "pt_strategy": "..."}]`.
- `special_elements` (`list[string]`, opcional).

## 3. `sublote_NN.json` (2ª Passagem, 35–50 falas — entrada de `apply-subbatch`)
Ver [`examples/sublote_exemplo.json`](../examples/sublote_exemplo.json):
```json
{
  "scene_id": "SCN_CAP01_01_DESPERTAR",
  "decisions": [
    {"id": 101, "action": "translated", "approved_text": "Eu vi as cartas ontem! Quem nos traiu foi o chanceler—", "note": "Beat alignment"},
    {"id": 103, "action": "pending_ingame", "approved_text": "Que bom que você veio.", "note": "Confirmar gênero do guarda na cutscene."}
  ]
}
```
- `action`: `translated` (padrão da tradução direta → grava `approved_direct`), `rewritten` (`approved_rewritten`), `validated` (`approved_validated`), `pending_ingame` (exige `note`), `approved_lqa`.

## 4. `delta_glossario.json` (Entrada de `write-back`)
Ver [`examples/delta_glossario_exemplo.json`](../examples/delta_glossario_exemplo.json). Seções suportadas (merge profundo sem apagar chaves existentes):
- `dyad_languages`: `{"primary_sovereign": "ja", "secondary_structural": "en"}`;
- `global_core.policies`: `honorifics`, `vocalizations`, `profanity_ceiling`, `rating_target`, `neutral_language`, `ascii_punctuation`, `disallow_chars`, `token_policies` (`{"recipient": "nome_proprio_sem_artigo"}`);
- `story_state`: `{"chapter_synopsis": "...", "active_plot_threads": ["..."]}`;
- `terms.<key>`: `{"source_ja": "暁の剣", "source_en": "Sword of Dawn", "canonical_pt": "Espada da Aurora", "gender": "F", "number": "S", "aliases_pt": [], "search_roots": [], "exclude_compounds": ["..."], "search_tokens": ["..."]}`;
- `characters.<key>`: `{"canonical_name": "...", "name_ja": "...", "gender": "M|F|NB", "core_personality": "...", "current_narrative_state": "...", "first_person_ja": "...", "sentence_endings_ja": "...", "yakuwarigo_compensation": "...", "speech_tics_and_taboos": {"signature_expressions": [...], "forbidden_register": "..."}, "canonical_voice_anchors": [{"ja": "...", "pt_br": "..."}], "pronoun_policy": "...", "voice": "...", "laugh_signature": "...", "address_matrix": {"<target_id>": "..."}}`;
- `leitmotivs.<key>`: `{"phrase_ja": "...", "search_roots": ["..."], "canonical_pt": "...", "first_occurrence": "...", "occurrences": [...]}`;
- `last_scene_handoff`: `{"last_scene_id": "...", "last_line_id": 220, "location_and_situation": "...", "emotional_state": "...", "active_hooks": ["..."]}`;
- `canon_change_reason`: obrigatório quando `--accept-canon-change` altera campo canônico existente.

## 5. `dossie_cena_ativa.json` (`extract-spotlight`) e `parecer_mqm.json` (`mqm-report`)
- **Dossiê Compacto Escalável (`dossie_cena_ativa.json`):**
  - `scene_spotlight`: `global_core`, `dyad_languages`, `story_state`, `last_scene_handoff`, `active_cast` (com **`address_matrix` podada para os personagens da cena**), `matched_terms` (filtrados com `exclude_compounds`), `matched_leitmotivs`, `voice_exemplars` (filtrados por densidade) e `spotlight_stats`.
  - `lead_in_readonly`, `block_entries`, `lead_out_readonly`, `branch_context_readonly`: serializados em 1 linha por fala, omitindo chaves vazias/nulas e injetando **`_pins` inline** (`"_pins": ["暁の剣 => Espada da Aurora (F,S)"]`) nas linhas de `block_entries` onde ocorrem termos/leitmotivs.
  - `recency_anchor`: *Asymmetric Bookending* enxuto no rodapé (`active_guidelines`, `active_cast_voices_and_matrix`, `mandatory_terms`, `mandatory_leitmotivs`, e `rolling_translated_tail` atualizado a cada `apply-subbatch --dossier`).
- **Parecer MQM ([`examples/parecer_mqm_exemplo.json`](../examples/parecer_mqm_exemplo.json)):** `scene_id`, `curator_model`, `auditor_model`, `evaluated_lines_count`, `evaluated_word_count`, `praised_lines` e `issues` (`id`, `mqm_category`, `criterion` 0..12, `severity` `neutral|minor|major|critical`, `diagnosis`, `proposed_text` validado no Hard Gate com `--db`).
