# Curadoria com perfis SQLite

## Primeiro ensaio

Use Python 3.10+ a partir da raiz do repositório. Rode `python -B demo/run_review.py` para executar a demonstração completa, com dois autores, um leitor de PT-BR e um auditor simulados. Para experimentar manualmente, comece em uma pasta de trabalho nova. Os comandos a seguir usam PowerShell. Em outros terminais passe `--db` e `--profile` antes do subcomando.

```powershell
$cli = (Resolve-Path 'scripts/curadoria.py').Path
$original = (Resolve-Path 'demo/catalogo_demo.sqlite').Path
$dir = New-Item -ItemType Directory -Path 'work/ensaio'
Set-Location -LiteralPath $dir.FullName
python -B $cli --db $original backup --out copia.sqlite
$catalogo = @('--db', 'copia.sqlite', '--profile', 'entries')
python -B $cli @catalogo status --scene SCN_01_EMBOSCADA
python -B $cli @catalogo prepare --scene SCN_01_EMBOSCADA --mode direct --integral --brief-template leitura.json --out cena.json --template lote.json
```

Preencha e valide `leitura.json` antes de redigir `lote.json`. Siga o [fluxo integral](integral.md) para separar leitura, tradução, revisão, auditoria e conferência posterior. No perfil genérico, mapeie a coluna de falante se ela estiver disponível. Consulte o [exemplo de duas etapas](../demo/run_review.py) para obter chaves e versões dinamicamente. Para vários blocos siga o [protocolo de revisão cruzada](blocos.md). Para um bloco individual autorizado, continue com os comandos abaixo.

```powershell
python -B $cli @catalogo validate-brief --dossier cena.json --brief leitura.json
python -B $cli @catalogo seal --dossier cena.json --brief leitura.json --batch lote.json --out integral.json
python -B $cli @catalogo check --dossier cena.json --brief integral.json --batch lote.json
```

Confira as mensagens e corrija falhas antes de aplicar. Obtenha `oral-input` e registre a leitura conforme [revisão por versão](revisao.md). Guarde os arquivos do lote para uma eventual retomada.

```powershell
python -B $cli @catalogo apply --dossier cena.json --brief integral.json --batch lote.json
python -B $cli @catalogo status --scene SCN_01_EMBOSCADA
```

Conclua a [auditoria em duas entregas](revisao.md) e só então confira o fechamento.

```powershell
python -B $cli @catalogo close --scene SCN_01_EMBOSCADA --level decisions
```

### Compatibilidade com a versão 6

Mantenha o catálogo anterior intacto até conferir a cópia. O [perfil genérico](../profiles/entries.json) espera `entries` com `scene_id`, `id`, `original`, `text_en`, `approved_text` e `curation_status`. Ele guarda propostas nas tabelas `ce_*`. Configurar `columns.draft` habilita também um campo de rascunho nativo, preservando traduções já aprovadas. O adaptador não cria colunas nativas. Adapte o perfil quando os nomes ou estados forem diferentes. A mudança de `project` inicia outro histórico lógico.

| Fluxo clássico | Fluxo por perfil |
| --- | --- |
| `extract-spotlight` e IDs escalares | `prepare` e a chave estrutural, como `["SCN_01_EMBOSCADA", 101]` |
| `scene_brief.json` | `brief.json` com `scene_version`, IDs estruturais e `scene_type` para cenas capitais |
| `translated` e `approved_text` | `propose` e `text`. A aprovação explícita é outra operação |
| `curation_history` e glossário JSON | `ce_history`, `ce_batches` e `ce_memory` no SQLite, além das tabelas MQM |
| `write-back` | `glossary_delta` em lote identificado do principal |
| `--require-full-stamp` | `close --level decisions` ou `close --level approved` |
| `resolve-lqa` | Ação `resolve_lqa` com evidência no lote da ocorrência |

O histórico clássico, as aprovações e o glossário JSON não são importados automaticamente. Confira `native_approved`, as pendências e `audit-canon` antes de mudar de fluxo. Para retomar um glossário, selecione apenas os termos, personagens, motivos e estados pertinentes, monte um delta revisado e confira a nova extração. Preserve os dados originais separados. A presença de uma aprovação legada não comprova a revisão da fonte atual.

### Integração opcional com Ar tonelico

O [perfil de exemplo](../profiles/artonelico.json) requer o Studio compatível. Passe `--profile artonelico --studio-root CAMINHO` com o diretório de confiança que contém `artonelico_tool/project.py`. Esse caminho importa código Python local. O repositório não inclui o Studio nem recursos do jogo. Para executar os três testes opcionais, defina `CURADORIA_ARTONELICO_CATALOGO` com uma cópia de ensaio no estado esperado e `CURADORIA_ARTONELICO_STUDIO` com a raiz do Studio. Veja as condições nos [testes de integração](../scripts/tests/test_studio_artonelico.py). Para catálogos genéricos omita `--studio-root`.

O backup usa a API SQLite, inclui transações confirmadas no WAL e exige um destino novo. Use diretórios distintos por projeto e cena para os arquivos JSON. Aplique primeiro o piloto na cópia. Um dossiê incorpora caminho, perfil, versões das fontes da cena, vínculos e glossário. Prepare um novo dossiê ao mudar qualquer um deles ou ao mover o catálogo. Para continuar um projeto copiado com o mesmo perfil, o histórico acompanha o banco.

## Perfil para outro jogo

Copie `profiles/entries.json` para a pasta do projeto e indique o caminho em `--profile`. Confira tabela, chave estrutural única, cena, ordem e idioma de cada fonte. As colunas podem ter outros nomes. O catálogo pode compartilhar a coluna de texto entre `primary` e `runtime`. Se faltar uma língua auxiliar, omita `columns.support` e `languages.support`. Não preencha a fonte primária ausente com texto de apoio.

Mapeie `automatic`, `draft`, `approved`, `status` e `approval_hash` conforme o esquema real. Declare `approved_states` e `approved_write_state` para aprovações genéricas. Use `pending_states` para estados legados de LQA. O perfil de Ar tonelico conhece a semântica de `reviewed` e `review_status` do Studio. Uma aprovação nativa existente permanece disponível ao exportador durante a avaliação de uma proposta.

`include_kinds` limita os tipos elegíveis. `locked` exclui ocorrências protegidas. `watch_columns` inclui metadados adicionais na detecção de edições concorrentes. Uma coluna opcional `links` deve conter um array JSON de chaves de destino comprovadas pelo projeto. Também se pode fornecer `--context contexto.json` com `lead_in`, `lead_out` ou `branches` contendo listas de chaves e `evidence` descrevendo a origem do vínculo. A ordem física de arquivos não estabelece um ramo.

Use `validation.bracket_tags` com `all` ou `heuristic` segundo a sintaxe do motor. `ignore_newlines`, `allow_control_reorder`, `disallow_chars` e `ui_kinds` ajustam verificações específicas. `max_line_chars` configura a triagem de largura. Para CPS, mapeie `columns.duration`, registre `duration_unit` como `s` ou `ms` e configure `max_cps`. No modo integral, `strict_cps` permanece informativo. Fora dele, perfis antigos podem usá-lo como bloqueio. `strict_terms` preserva o bloqueio terminológico. Sem duração positiva não há medição de CPS. Em Ar tonelico, o tamanho em bytes também pode gerar um aviso para o Studio verificar a capacidade de reconstrução.

Para uma faixa de legendagem acessível, indique seus tipos em `validation.sdh_kinds`. Nesses tipos, rubricas sonoras podem acompanhar a convenção do jogo. Os controles estruturais continuam validados.

Para marcadores literais externos ao conjunto genérico, use por exemplo `"literal_controls":["@i","@/i"]` dentro de `validation`. A sequência desses marcadores deve ser idêntica à da fonte técnica. O texto entre eles pode ser traduzido. Informe a sintaxe real do motor. Controles com parâmetros variáveis ou intercalados com quebras precisam também da checagem do Studio. Compare as listas de comandos e quebras por ocorrência antes de afirmar paridade técnica. Sem referência técnica confirmada, identifique a fonte textual provisória e deixe a reinserção pendente.

Use `bracket_tags: "heuristic"` apenas quando rótulos entre colchetes forem traduzíveis. `allow_control_reorder` admite reordenação dos controles genéricos, preservando quantidade, identidade e fechamento. A contagem de quebras é separada. Reserve `ignore_newlines` para reorganização automática confirmada pelo motor. Teste as exceções em cópia.

## Brief, lote e glossário

Use as chaves completas exatamente como aparecem em `block_entries`. Preserve `scene_id`, `scene_version` e o `expected` de cada linha gerado pela CLI. O modelo aceita subconjuntos. No fluxo integral, complete o modelo de `--brief-template` e justifique a ausência de divergências. Somente no fluxo anterior, para o brief narrativo, copie [o exemplo](../examples/brief.json), substitua a versão e escreva o conteúdo observado. Para um menu, use `axis: "ui"`, `purpose`, `scene_id`, `scene_version` e `ja_en_divergence_watch`. O último campo pode ser `[]` quando não houver divergências relevantes. A chave histórica do campo também serve a outros pares de idiomas.

Escolha um `batch_id` único e estável por projeto. Cada decisão exige `id`, `expected` e `action`. Informe `text` em `propose` ou `approve`. Em `keep`, repita o candidato vigente. Apenas o modo `review` individual admite manter o texto examinado com o campo vazio. Em `pending_source` e `pending_ingame`, escreva uma `note` verificável. Use `resolve_lqa` com `evidence.scene_id`, `evidence.build` e `evidence.observation` após ver o caso no jogo. Resolver uma pendência não aprova automaticamente um texto novo.

Além de `decisions`, o lote aceita `glossary_delta` com `terms`, `characters`, `leitmotivs`, `global_core`, `story_state` e `last_scene_handoff`. Por exemplo, um termo pode conter `{"source_ja":"月","source_en":"Moon","canonical_pt":"Lua"}`. Uma alteração de campo canônico existente exige `--accept-canon-change` e `canon_change_reason` dentro do delta. O handoff cita `last_scene_id`, `last_line_id`, `location_and_situation`, `emotional_state` e `active_hooks`. Use `query-glossary --query Lua` para consulta pontual e `export-glossary --out glossario.json` para exportar o conjunto.

Cada `apply` valida e grava em uma transação única. No mesmo ID e conteúdo, uma repetição devolve o recibo anterior. Um conflito pede um dossiê atualizado e um novo lote para a decisão reconciliada. As tabelas `ce_*` contêm a memória, os recibos, o histórico por ocorrência e os pareceres. Em `status`, `native_approved` conta aprovações do catálogo e `approved_current` exige também decisão editorial atual com o mesmo texto.

### Continuidade da cena

1. **Capítulo.** Preserve `story_state.chapter_synopsis`, `active_plot_threads` e `characters.<id>.current_narrative_state`. Uma ausência de várias cenas não apaga o estado do personagem. Use `query-glossary` para consultar glossários grandes, `exclude_compounds` para exceções de compostos japoneses e `_pins` para os termos e motivos de cada fala. Confira as relações podadas no elenco da cena.
2. **Cena.** Compartilhe o brief entre atos. Em prólogo, reviravolta, morte-chave, clímax ou epílogo, registre respectivamente `scene_type` como `prologo`, `plot_twist`, `morte_chave`, `climax` ou `epilogo`. Para outras cenas, use `regular`. O principal classifica a cena. No protocolo 7.4, toda cena requer MQM independente, inclusive `regular`. Em rodadas legadas, a classificação capital ativa essa exigência no histórico. A ausência do campo em lotes antigos não revoga a regra editorial. Use `close --require-mqm` nesses casos.
3. **Transição.** Refaça `prepare` após cada gravação. No fluxo integral, use a [passagem confirmada](integral.md) sem gravar a memória temporária no glossário global. No fluxo antigo, `rolling_translated_tail` fornece até dez textos vigentes já aprovados da cena. Complete o contexto anterior com decisões recentes do lote quando ainda forem propostas, marcadas como tal. Antes de avançar em uma cadeia, registre situação, emoção e ganchos concretos em `last_scene_handoff`. O principal pode usar `check` e `apply` com `decisions: []` e um `glossary_delta` próprio. Use um novo ID. Se o projeto estiver em modo de análise, entregue o delta sem aplicá-lo.

### Indicadores e releitura

Leia `process` na prévia de cada parcela e em `status` ou `close` para a cena acumulada. A prévia considera o lote e verifica ecos com decisões vizinhas já gravadas. Em `review`, confira as propostas com menos de 5% de mudança em `small_edit_ids`. Uma correção curta pode ser decisiva. A cena inclui decisões vigentes com texto e detecta ecos também entre lotes. Confira se a sequência é contínua no roteiro. As medidas servem para triagem editorial.

- Releia `kept_sample_ids` se mais de 60% dos textos forem mantidos. A partir de 20 textos, verifique saltos de ao menos 25 pontos percentuais que levem a segunda metade acima de 55%.
- A partir de 16 textos, compare as medianas do comprimento PT-BR sobre a fonte primária por metade. A CLI sinaliza uma queda de pelo menos 28% com mediana inicial superior a 0,5 e cinco amostras utilizáveis em cada metade.
- Confira expansões superiores a 1,6 vez a referência técnica com pelo menos 12 caracteres, mediana, percentil 90, CPS e transições sinalizadas. Compare com o espaço real e a largura dos glifos. Quando houver anomalias, releia as ocorrências e acione a auditoria sob demanda. Não reescreva uma boa tradução só para alterar uma taxa.

## MQM, pendências e cobertura

O principal entrega primeiro `mqm-input --scene CENA --sources-only --out fontes.json`. Após a leitura independente das fontes, entregue `mqm-input --scene CENA --reading leitura_cega.json --out auditoria.json`, termos e contexto pertinente. Preserve `source_hash`, `source_reading` e `reading_stamp` no parecer 7.4 e inclua `fidelity` por chave conforme o [contrato de revisão](revisao.md). Para cenas antigas sem protocolo, omita `--reading`. Oculte notas, justificativas, vereditos anteriores e autoria. O auditor compara as fontes e o PT-BR antes de ver o brief. Se necessário, forneça o brief apenas no fim para conferir interlocutor, virada e divergências. O auditor não edita o cânone nem acessa o banco.

Calibre a auditoria por defeitos demonstráveis. Quando não houver erros, devolva `issues: []`. É possível destacar boas soluções em `praised_lines`. Recuse ajustes de mero gosto. O principal reconcilia divergências pela fonte, valida as correções aceitas, repete a revisão afetada e confere a cobertura.

Cada parecer usa `review_hash`, `scene_id`, `review_type` (`self`, `independent` ou `human`), `evaluated_ids`, `evaluated_lines_count` e `issues`. Autorrevisão e amostra parcial podem ser registradas. A exigência de MQM só é satisfeita por parecer independente ou humano sobre todos os elegíveis vigentes, sem `missing_ids`, graves ou críticos em aberto ou penalidade acima do teto. Verifique se uma pendência sem candidato precisa de fonte ou observação. Ao migrar de versão, gere novo pacote se o hash divergir e solicite reavaliação.

Use `reviewer` para a identidade do revisor. Ao auditar ocorrências com recibos de revisão cruzada, o auditor independente ou humano deve se identificar e ser distinto dos autores e revisores cruzados registrados dessas falas. Os campos opcionais `curator_model` e `auditor_model` registram modelos conhecidos. Prefira um modelo distinto quando autorizado e disponível. Se o mesmo modelo for usado em contexto independente, declare essa limitação e peça ao principal que confira os pontos críticos. A CLI verifica o tipo declarado e os artefatos. A independência real deve ser conferida pelo principal.

O protocolo 7.4 exige MQM na conclusão. Somente com dispensa expressa do usuário para uma cena capital legada, use `close --waive-mqm "motivo autorizado" --out fechamento.json`. A dispensa vale para essa conferência, aparece no relatório e mantém os demais bloqueios. Sem auditor nem dispensa, salve apenas as propostas autorizadas e registre o fechamento pendente.

Cada achado exige `id`, `mqm_category`, `severity`, `criterion` (0 a 12) e `diagnosis`. Um achado `major` ou `critical` exige `proposed_text` que passe pela mesma verificação técnica da linha. Exemplos de categorias são `Accuracy/Mistranslation`, `Accuracy/Spoiler-Ambiguity`, `Terminology/Inconsistency`, `Style/Character-Voice` e `Markup/Tags`. A lista completa está em `MQM_ALLOWED_CATEGORIES` de `scripts/gerenciador_spotlight.py`. A pontuação por 100 falas usa pesos 0, 1, 5 e 25 para neutral, minor, major e critical.

`mqm-report --report parecer.json` simula o efeito. Acrescente `--record` para persistir e `--max-penalty-100 N` se houver teto acordado. Um achado grave ou crítico registrado bloqueia o fechamento da cena e a aprovação da ocorrência. Para encerrá-lo, reavalie o texto vigente, inclua a ocorrência em `evaluated_ids` e registre `resolutions: [{"issue_id":"…","reason":"…"}]`. Um parecer vazio avulso não quita um grave ou crítico anterior.

`export-lqa --scene CENA --out lqa.json` lista casos visuais atuais. `status` também mostra fontes ausentes, ocorrências alteradas ou removidas e o último lote. `audit-canon` verifica o histórico acompanhado e os termos, com `--scene` opcional para limitar o alcance. Aprovações legadas sem snapshot são identificadas à parte. `close --level decisions` aceita pendências documentadas como decisões. `close --level approved` exige aprovação atual em todas as ocorrências elegíveis.

O código de saída é 0 para sucesso, 1 para achados ou cobertura insuficiente e 2 para entrada inválida ou conflito. Um parecer com achados graves ou críticos e `--record` pode gravar o achado e sair com 1. O campo `recorded` e o `status` permitem confirmar a situação.
