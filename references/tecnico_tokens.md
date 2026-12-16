# Salvaguardas Técnicas: Tags, Variáveis Procedurais, Glifos, CPS e Anti-Goodhart

> Os dois fluxos compartilham `validador_editorial.py`. As opções de linha de comando abaixo pertencem ao fluxo clássico. Em `curadoria.py`, use os [campos de validação do perfil](operacao.md).

Compare as sequências com a coluna `runtime`, mesmo quando outra língua orienta o significado. Em motores com itálico `@i` e `@/i`, use `"literal_controls":["@i","@/i"]` dentro de `validation`. Traduzir `@imove@/i` para `@imexer@/i` preserva os dois marcadores. Remover ou inverter uma das tags deve bloquear a proposta. Compare também com o validador nativo do motor.

## 1. Paridade de Controles, Colchetes e Desacoplamento de `\n`
Marcadores (`[00XX]`, `＠XXXXXX#XX`), escapes ANSI/Hex (`\x1bC...`, `\x1bR`, literal `\x1bC2`), tags (`<...>`) e variáveis (`{player_name}`, `{item.name}`, `{0:N2}`, `%s`, `%d`, `%1$s`, `%.2f`, `%%`) preservam identidade e quantidade exatas em relação ao original.
- **Liberdade para *End-Focus* e *Beat Alignment*:** A contagem de `\n` é validada separadamente das tags inline, permitindo mover `<color=red>chanceler</color>` ou variáveis entre linhas para posicionar a revelação no corte (`—`).
- **Reordenação SOV → SVO (`--allow-control-reorder`):** Valida multiconjunto de controles e fechamento de tags XML/HTML (`"{recipient}に{item}を渡した"` → `"Entregou {item} para {recipient}."`).
- **Colchetes (`--bracket-tags`):** `all` (padrão: todo `[palavra]` ASCII é controle) ou `heuristic` (só `[0012]`, `[NAME]`, `[A]`, `[npc_01]` são controles; `"Press [Confirm]"` → `"Pressione [Confirmar]"` é traduzível).

## 2. Blindagem Morfossintática de Tokens Procedurais (`{item}`, `{weapon}`, `{count}`, `{location}`)
O Hard Gate bloqueia **artigos, contrações, possessivos (`meu/seu/nosso`), demonstrativos (`esse/nessa/daquele`) e quantificadores flexionados (`todo/outro/algum/muito`)** imediatamente antes de variáveis nominais:
1. **Degrau 1 — Metadados da Engine:** Use tags condicionais nativas (`{item:article}`) quando existirem.
2. **Degrau 2 — Reestruturação Verbal sem Determinante (padrão em diálogos):**
   - *Errado:* `"Você equipou seu {weapon}!"` / `"Atacado pelo {enemy}!"` → *Certo:* `"Você agora empunha {weapon}!"` / `"{enemy} te atacou!"`
3. **Degrau 3 — Sintaxe Anunciativa / Contração Zero (UI, logs, contadores `{count}`):**
   - *Certo:* `"Equipamento ativo: {weapon}."` / `"Poções restantes: {count}."` (proibido `tentativa(s)`).
4. **Liberação Granular (`--allow-var-articles-for` ou `policies.token_policies`):**
   - Para tokens comprovadamente invariáveis (ex.: `{recipient}` prenome sem artigo; `{hour}` numeral), defina `"token_policies": {"recipient": "nome_proprio_sem_artigo"}` no glossário: libera `a {recipient}` mantendo `{item}` e `{weapon}` blindados.

## 3. Quebras de Linha (`\n`), CPS e Atlas de Glifos
- **Grupos de Fôlego:** Quebre nas fronteiras sintáticas (sem isolar artigo, preposição curta ou clítico antes de `\n` e sem pontuação órfã `\n,`; reticências `\n...` são válidas). Use `--ignore-newlines` em engines com *word-wrap* dinâmico.
- **CPS com duração medida.** Use apenas para triagem posterior. Preserve o texto integral e discuta cortes após a tradução. Referências usuais de `17.0` cutscene adulta, `14.0` gameplay ativo/combate, `13.0` infantil.
- **Atlas de Glifos (`--disallow-chars` / `--ascii-punctuation` / `policies.disallow_chars`):** Bloqueia no Hard Gate glifos ausentes na fonte do jogo (`—`, `…`, `“”`) antes que renderizem como `□`.

## 4. Validação de Dossiê (`--dossier`), Cobertura 100% e Anti-*Context Rot*
- **Termos, `_pins` e *Leitmotivs* (`--dossier`):** Audita se `mandatory_terms` (respeitando `exclude_compounds` e plurais compostos como *"Espadas da Aurora"*) e `mandatory_leitmotivs` presentes no `JA` constam no PT-BR (`--strict-terms` torna bloqueante).
- **Cobertura (`--require-full-stamp`), `source_hash` e Detector de *Context Rot*:**
  - Toda linha recebe status (`approved_direct`, `approved_rewritten`, `approved_validated`, `pendente_verificacao_ingame`, `approved_lqa`) e grava `source_hash` (SHA-256 curto NFC do `original`) em `curation_history`.
  - No fechamento, `--require-full-stamp` reprova linhas sem carimbo e detecta fadiga de 2ª metade (*Context Rot*) tanto por compressão anômala de comprimento (`len(PT-BR)/len(Fonte)`) na tradução direta quanto por salto na taxa `validated`.
