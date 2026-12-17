# Protocolo de Auditoria Adversarial "Red Team" (Diversidade de Modelo, Dupla Cegueira e MQM)

> Referência da skill `curadoria-editorial-game-localization` (7.5.0). Leitura exclusiva do **Auditor Red Team** (junto com [`criterios_editoriais.md`](criterios_editoriais.md)) e do Orquestrador ao despachá-lo.

Na rodada integral, uma segunda leitura independente verifica fidelidade, voz e impacto das falhas. Primeiro o auditor interpreta as fontes. Só então recebe a versão vigente sem conhecer as conclusões dos autores. Preserve a redação integral. Não peça cortes por estimativa de encaixe.

## 1. Gatilhos e Diversidade de Modelo
- **Obrigatório** em todas as cenas do protocolo 7.4. Em rodadas legadas, obrigatório em cenas capitais (`climax`, `plot_twist`, `morte_chave`, `prologo`, `epilogo`), salvo dispensa do usuário, e **sob demanda** quando `validador_editorial.py` acusar anomalia de expansão ou *Context Rot* (compressão anômala na 2ª metade).
- **Diversidade de Modelo:** LLMs favorecem as próprias gerações. Na Fase Macro, o Orquestrador confirma qual modelo distinto está autorizado para o Red Team em relação ao modelo curador (`curator_target_model`). Se usar modelo único/`inherit`, `mqm-report` emite alerta de autopreferência e o Orquestrador audita pessoalmente os trechos críticos.

## 2. Dupla Cegueira e Calibração Nula (*Anti-Hyper-Criticism*)
- **Entregas em ordem.** Primeiro, somente as fontes. Após o registro da leitura cega, (1) fontes com PT-BR vigente, (2) `recency_anchor` e `scene_spotlight` do `dossie_cena_ativa.json` (`--max-line-chars`, `--max-cps`); (3) `references/red_team.md` e `references/criterios_editoriais.md`.
- **Blindagem Dupla:** O Red Team **não recebe `editorial_notes`** e diagnostica a Díade `JA + EN` **antes** de ver o `scene_brief.json` do curador (se receber o brief ao final, é para auditar se o curador errou destinatário, *turning point* ou divergência `JA × EN`).
- **Calibração Nula Obrigatória:** **Não invente defeitos para justificar o papel de auditor.** Se a cena estiver fiel ao `JA`, natural em PT-BR e sem desvios objetivos de P0 ou C1–C12, retorne `"issues": []` (com `praised_lines`). Proibido sugerir trocas subjetivas de sinônimos que esfriem a oralidade ou causem enobrecimento.
- **Blindagem Canônica:** O Red Team não altera `mandatory_terms`/`_pins`, `mandatory_leitmotivs` ou `address_matrix`, e não grava diretamente no banco.

## 3. Tipologia Canônica MQM (`minor` = 1, `major` = 5, `critical` = 25)

| Categoria MQM (`mqm_category`) | Critério(s) | O que captura |
| :--- | :---: | :--- |
| `Fluency/Register-Ennoblement` | **P0**, 5, 7 | Enobrecimento lexical (*overthinking*), sintaxe artificial, mesóclise/clítico literário na fala |
| `Accuracy/Spoiler-Ambiguity` | **P0**, 11 | Clarificação indevida ou spoiler de sujeito/gênero/identidade oculto no `JA` (inclusive via `EN`) |
| `Accuracy/Mistranslation` | **P0**, 9, 11 | Contaminação por *punch-up*/invenção do `EN`, inversão lógica/modal, erro de referente |
| `Accuracy/Omission` / `Accuracy/Addition` | **P0**, 1 | Perda de partícula modal japonesa relevante ou adição sem base no `JA` |
| `Style/Subtext-Beat` | 1, 2, 3 | Perda de subtexto, revelação fora do corte (`—`), opção desconectada da reação do ramo |
| `Style/Character-Voice` | 4, 5, 6 | Desvio de `canonical_voice_anchors`, apagamento de *yakuwarigo*, choque oral+clítico literário |
| `Fluency/Grammar` | 6, 10 | Regência/crase incorreta no registro culto, falha de concordância de gênero/número |
| `Fluency/Deixis` / `Fluency/Calque` | 7, 9 | Hipercorreção `esse→este` na fala, `kore` anafórico por `isto`, decalques do `EN`, gerundismo |
| `Fluency/Euphony-Echo` | 7 | Ecos próximos, cacófatos residuais e ritmo oral truncado |
| `Terminology/Inconsistency` | 8, 11, 12 | Termo canônico (`_pins`), *leitmotiv* ou verbo mecânico divergente do glossário |
| `Locale-Convention` | 6, 8 | Violação de `policies.honorifics`, meme fora de tom ou calão acima de `profanity_ceiling` |
| `Design/Length-CPS` / `Markup/Tags` | 2, Técnico | Falha observada de leitura, glifo inválido ou tag. Estimativas vão para `export-fit` sem penalidade automática |

## 4. Registrar o parecer em um catálogo por perfil

Use [a CLI 7.4](operacao.md) com o mesmo banco e perfil da rodada. Escolha um auditor diferente do autor e do revisor cruzado. Entregue primeiro `mqm-input --sources-only`. Peça a leitura de modalidade, voz, destinatários, repetições, lacunas e riscos de revelação. Na rodada 7.4 registre a leitura inicial em `mqm-input --reading leitura_cega.json` antes da entrega do PT-BR. Inclua `reading_stamp` e `fidelity` conforme o [contrato de revisão](revisao.md). O auditor devolve `scene_id`, `review_hash`, `review_type`, `reviewer`, `evaluated_ids` e `issues`. No fluxo integral, inclua também `source_hash` e `source_reading`. A coordenação responde a cada achado e registra sua releitura quando a diversidade de modelos for incerta, conforme o [fluxo integral](integral.md). Preserve as chaves completas. O principal confere `mqm-report` e registra o resultado com `--record`. A CLI valida as propostas contra a fonte técnica do banco e calcula a cobertura sobre todas as ocorrências elegíveis.

Só um parecer `independent` ou `human` com cobertura integral vigente atende à exigência de MQM. A resolução de um grave ou crítico requer reavaliação independente ou humana, ID da ocorrência, `issue_id` e justificativa. A dispensa explícita só se aplica à conferência indicada de uma cena capital legada sem exigência adicional de MQM. Achados graves e críticos seguem abertos. A revisão entre autores ocorre antes da gravação e não substitui essa etapa.

## 5. Projetos com a CLI clássica

Para projetos que mantenham os contratos da versão 6, o relatório clássico valida os achados e prepara correções. Ele não produz um recibo `ce_reviews` para `close`.

1. O Red Team gera `parecer_mqm.json` (`proposed_text` obrigatório em `major` e `critical`).
2. O Orquestrador valida no Hard Gate: `gerenciador_spotlight.py mqm-report --report parecer_mqm.json --db catalogo.sqlite --dossier dossie_cena_ativa.json --export-subbatch propostas_rt.json`.
3. O Orquestrador filtra sugestões subjetivas/enobrecedoras de `propostas_rt.json`, aplica as válidas com `apply-subbatch --dossier ...` e fecha com `validador_editorial.py --lint --require-full-stamp`.
