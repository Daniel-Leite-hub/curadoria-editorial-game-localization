# CLI clássica de compatibilidade

> Projetos da versão 6 podem continuar usando estes comandos. Para novas propostas, chaves compostas e revisão cruzada, consulte [a operação por perfil](operacao.md). A suíte do repositório usa Python 3.10+.

`apply-subbatch` escreve diretamente em `approved_text` por padrão. Use apenas com autorização para esse destino. Os IDs devem ser únicos na tabela. A cena declarada no lote deve coincidir com `--scene-id`. A CLI detecta `scene_id` e `scene` quando disponíveis. Para outro nome, indique `--scene-col`. Aplique a mesma configuração a `mqm-report --db`. Quando há banco, a fonte técnica usada para conferir propostas vem dele. Para uma troca de cânone inclua a justificativa `canon_change_reason` além de `--accept-canon-change`.

## 1. `scripts/gerenciador_spotlight.py`

| Subcomando | Exemplo / Flags principais |
| :--- | :--- |
| `init-glossary` | `--glossary glossario_consulta.json --project-name "Jogo" --dyad ja,en` (`--force`) |
| `query-glossary` | `--glossary glossario_consulta.json --query "暁の剣" --section terms` (`--section all\|terms\|characters\|leitmotivs`, `--limit 20`) |
| `extract-spotlight` | `--glossary glossario_consulta.json --db catalogo.sqlite --scene-col scene_id --scene-id SCN_01 --output dossie_cena_ativa.json` (`--strip-draft` ativo por padrão, `--keep-draft`, injeta `_pins` inline, poda `address_matrix` e limpa chaves vazias; `--start-id/--end-id`, `--lead-in 15`, `--lead-out 10`, `--choice-links-col`, `--voice-samples 4`, `--axis`, `--pretty`) |
| `validate-brief` | `--brief scene_brief.json --scene-id SCN_01` (valida mapa, *turning point*, arcos, guarda P0 e `ja_en_divergence_watch`) |
| `apply-subbatch` | `--db catalogo.sqlite --decisions sublote_01.json --scene-col scene_id --scene-id SCN_01 --require-brief scene_brief.json --dossier dossie_cena_ativa.json` (sub-lotes de 35–50 falas com `action: "translated"`, atualiza `rolling_translated_tail` no dossiê e checa eco de fronteira com o banco) |
| `write-back` | `--glossary glossario_consulta.json --delta delta_glossario.json` (`--dry-run`, `--accept-canon-change`, `--keep-backups 30`) |
| `mqm-report` | `--report parecer_mqm.json --db catalogo.sqlite --dossier dossie_cena_ativa.json --export-subbatch propostas_rt.json` (`--max-penalty-100 15`) |
| `audit-canon` *(F4)* | `--db catalogo.sqlite --glossary glossario_consulta.json --report-json auditoria.json` (`--fail-on-drift`, `--fail-on-stale-hash`) |
| `export-lqa` *(F6)* | `--db catalogo.sqlite --output lqa_pendentes.json --markdown roteiro_lqa.md` |
| `resolve-lqa` *(F6)* | `--db catalogo.sqlite --resolutions lqa_resolvidos.json --dossier glossario_consulta.json` |

## 2. `scripts/validador_editorial.py`

| Modo | Comando típico |
| :--- | :--- |
| Pré-gravação (sub-lote) | `--json sublote_01.json --db catalogo.sqlite --dossier dossie_cena_ativa.json --lint` |
| Fechamento do bloco | `--db catalogo.sqlite --scene-col scene_id --scene-id SCN_01 --dossier dossie_cena_ativa.json --lint --require-full-stamp --expansion-ref-col text_en` |
| JSON autônomo | `--json lote.json --original-key original --traducao-key approved_text --lint` |

### Opções de validação por comando

Cada linha indica quais comandos aceitam o grupo de opções. Consulte `--help` no comando escolhido para ver os valores permitidos.

| Disponível em | Opções |
| --- | --- |
| `validador_editorial.py`, `apply-subbatch`, `mqm-report` e `resolve-lqa` | `--ignore-newlines`, `--allow-var-articles-for`, `--allow-control-reorder`, `--bracket-tags`, `--ui-mode`, `--allow-neutral-language` |
| `validador_editorial.py`, `apply-subbatch` e `resolve-lqa` | `--max-line-chars`, `--disallow-chars`, `--ascii-punctuation` |
| `validador_editorial.py` e `apply-subbatch` | `--strict-terms`, `--var-char-estimate` |
| `validador_editorial.py` | `--duration-col`, `--duration-unit`, `--max-cps`, `--max-validated-rate`, `--expansion-alert`, `--report-json` |

## 3. Testes de regressão

A versão 7.2.0 reúne **116 testes**. O primeiro comando executa os 72 da CLI clássica. O segundo descobre a suíte completa, incluindo esses mesmos 72.

```powershell
python -B scripts/tests/test_curadoria.py -v
python -B -m unittest discover -s scripts/tests -v
```

Sem o Studio local e uma cópia de ensaio compatível, a suíte executa 113 testes e pula as [três integrações opcionais](../scripts/tests/test_studio_artonelico.py). Consulte a [configuração do Studio](operacao.md) para incluí-las.
