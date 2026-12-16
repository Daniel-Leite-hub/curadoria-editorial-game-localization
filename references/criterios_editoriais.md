# Princípio P0 e os 12 Critérios Editoriais, Dramáticos e Sociolinguísticos Canônicos

> Critérios comuns aos dois fluxos. Leia o conjunto na narrativa e na auditoria MQM. Em interface e tutoriais, priorize **P0 e os critérios 6, 7, 10 e 12**. Os exemplos usam JA como fonte principal e EN como apoio. Em outros projetos, confirme o papel das fontes no perfil.

---

### Princípio P0 — Fidelidade Soberana ao `JA`, Vigilância sobre o `EN` e Anti-Enobrecimento
Na **Tradução Direta em Díade (`JA + EN → PT-BR`)**, rascunhos prévios são ocultados (`--strip-draft` padrão). Em **modelos de raciocínio profundo (*high-reasoning*)**, blinde a tradução contra dois desvios:
1. **Enobrecimento Lexical (*Overthinking Guard*):** Não infle o vocabulário, não explicite subtextos e não "literaturize" falas simples. Trocar *"tô acabado"* por *"encontro-me prostrado"* na boca de um soldado ou jovem é erro grave (`Fluency/Register-Ennoblement`). Use o raciocínio profundo para achar a construção oral brasileira mais natural para a partícula japonesa.
2. **Contaminação pela Localização `EN`:** O inglês frequentemente adiciona sarcasmo/piadas onde o japonês é sóbrio (*punch-up*), explicita sujeitos ocultos, apaga níveis de polidez no pronome único `"you"` e impõe voz passiva ou possessivos redundantes.
- **Regra Soberana:** Use o `EN` apenas como apoio de desambiguação e referência técnica quando o motor assim exigir. Mapeie divergências em `ja_en_divergence_watch` no `scene_brief.json` e **siga 100% o sentido, a temperatura e a elipse do `JA`**.

### 1. Traduzir a Cena, Não a Linha — Ação Verbal e Foco Terminal
- Diálogo é **ação verbal tática** (intimidar, sondar, desconversar, ferir, amparar) movida pela tensão entre *texto* e *subtexto*.
- **Subtexto na Mesma Intensidade:** Recrie ironia, hesitação, orgulho ferido ou falsa deferência com partículas modais naturais do PT-BR (*"bem que..."*, *"até parece"*, *"ora"*, *"será mesmo?"*, *"pois sim"*), apenas quando houver marcador pragmático no `JA` (partícula final, pontuação, hesitação).
- **Foco Terminal (*End-Focus*):** Desloque a informação nova ou a palavra de impacto para o fecho da oração.
- **Micro-Falas e Reticências:** Calibre `"..."`, `"Eu..."`, `"Mas..."` pelo choque ou hesitação real (`"Eu...\n...não sei."` é válido no Hard Gate).

### 2. *Beat Alignment*, Sincronia Cinésica e CPS (Cutscene vs. Gameplay Ativo)
- **Falas Interrompidas (`—` ou `...`):** Quando um personagem é cortado, **a palavra-gatilho ou segredo quase revelado deve ficar no fim exato da linha** (`"Eu vi as cartas ontem! Quem nos traiu foi o chanceler—"`). O validador desacopla `\n` das tags inline, permitindo mover `<color=...>` entre linhas. Em motores sem glifo `—` (`U+2014`), siga `disallow_chars` / `--ascii-punctuation` (`--`).
- **Três Regimes de Tempo e Espaço:**
  1. **Cutscene Passiva (*Auto-Advance*):** Alinhe a fala ao gesto sem omitir conteúdo. Com duração medida, 17 CPS para adultos e 13 para crianças servem para triagem posterior.
  2. **Gameplay Ativo e Combate (*Split Visual Attention*):** Registre a atenção dividida entre ação e HUD. Confira depois os casos acima de 14 CPS.
  3. **Caixas Manuais (*Click-to-Advance*) vs. Dublagem PT-BR:** Preserve a precisão dramática. Encaminhe alertas de largura para a conferência posterior. Se for roteiro de dublagem PT-BR, aplique isocronia e sincronia bilabial (`/p, b, m/`) em closes.
- **Texto integral.** Não use a extensão do JA ou do EN, a duração nem a largura como meta de escrita. Guarde a versão integral e discuta qualquer redução com o usuário após a tradução.

### 3. Sincronia com Escolhas do Jogador e Ramos Não Lineares
- Traduza sempre em conjunto: **(1)** fala antecedente do NPC, **(2)** todas as opções exibidas (diferenciando a intenção de cada opção) e **(3)** a reação imediata de cada ramo.
- **Ramos Não Contíguos:** Quando as reações estiverem em IDs distantes por salto/ponteiro, extraia o dossiê com `--choice-links-col` e inspecione `branch_context_readonly` antes de fechar as opções.

### 4. Emissão Sonora e Vocalizações (Política de Projeto)
Para legendas acessíveis identificadas em `validation.sdh_kinds`, preserve as indicações sonoras exigidas pelo jogo. Nos demais diálogos, siga a política abaixo.

- **Zero Rubricas Descritivas:** Proibido `"*suspiro*"`, `"(risos)"`, `"[suspiro]"`, `"*ri*"`, `"Suspiro..."` ou decalques (*"sigh"*, *"gasp"*, *"chuckle"*). Bloqueadas no Hard Gate (preservando itálicos dramáticos legítimos como `"Ele *ri da nossa desgraça*"`).
- **Política Macro (`policies.vocalizations`):** `transliterada` (*"Haa..."*, *"Fuu..."*, *"Tsc"*), `repertorio_ptbr` (*"Ai, ai..."*, *"Ufa..."*, *"Hunf"*) ou `hibrida`, respeitando a `laugh_signature` de cada personagem.

### 5. Personalidade, Voz Única, *Yakuwarigo* e Evolução de Arco
- **Identidade Cega e Precedência de Âncoras:** O leitor deve reconhecer quem fala sem ler o nome na caixa. `canonical_voice_anchors` (fixos no glossário) e `voice_exemplars` (filtrados por densidade para excluir micro-falas como *"Sim."*) têm precedência sobre descrições abstratas, guiados por `core_personality` e `speech_tics_and_taboos`.
- ***Yakuwarigo* (役割語):** Compense pronomes japoneses de 1ª pessoa (`ore`, `boku`, `watashi`, `atashi`, `washi`, `sessha`) e partículas finais (`~ze`, `~zo`, `~desu wa`, `~ja`) via sintaxe, contrações, vocabulário e matriz de tratamento podada para a cena (`yakuwarigo_compensation`), recuperando camadas apagadas pelo `"I"` e `"you"` do inglês.
- **Socioleto e Estado Dinâmico (`current_narrative_state`):** Recrie dialetos sem gírias datadas e reflita degelos de formalidade (C → B → A → S), *timeskips* e o estado emocional atual do personagem. Em vozes populares/rústicas/infantis, **a voz prevalece sobre a gramática normativa**.

### 6. Sociolinguística do PB: Clíticos, Objeto Nulo, Tratamento e Regência
- **2ª Pessoa e Tratamento:**
  - *Coloquial/íntimo/contemporâneo:* **`você`** combinado a **`te / com você / seu / sua`** (*"Eu te avisei que você corria perigo"*), sem misturar *"lhe"* para *"você"* íntimo.
  - *Cerimonial/nobre/militar/arcaico:* *"o senhor / a senhora"*, *"Vossa Alteza"*, oblíquos *"lhe / o / a"* ou *"tu"* conjugado conforme facção e `address_matrix`; siga `policies.honorifics` para sufixos japoneses.
- **3ª Pessoa Acusativa (`o/a/os/as`, `-lo/-la`) vs. Objeto Nulo `[ø]`:**
  - Em diálogos coloquiais, jovens ou rústicos, **evite *"Eu o vi"*, *"Vamos detê-los!"*, *"Pegue-a!"***: use **objeto nulo anafórico** para referentes inanimados/eventos (*"— Viu a carta? — Vi [ø] ontem"*, *"Pega [ø] logo!"*) ou reestruturação lexical (*"Vamos acabar com eles!"*).
  - Reserve `o/a/-lo/-la` para narração culta, lore e personagens solenes. **Jamais misture marcas orais (`pra`, `tá`, `tô`, `cê`, `a gente`) com clíticos literários (`-lo/-la`)** — choque sociolinguístico sinalizado pelo Soft Gate. Mesóclises (*"Dir-te-ei"*) são restritas a arcaísmo deliberado.
- **1ª Pessoa do Plural (`a gente` vs. `nós`):** No coloquial/juvenil/cotidiano, prefira **`a gente`** (*"A gente precisa sair daqui"*); reserve **`nós` (`-mos`)** para discurso formal, comando militar ou solenidade épica.
- **Colocação Pronominal por Registro:** Na fala espontânea brasileira, use **próclise em início de período** (*"Me diz a verdade"*, *"Se acalma!"*, *"Te espero lá"*). Use ênclise inicial (*"Diga-me"*, *"Acalme-se"*) apenas em vozes formais/arcaicas.
- **Regência e Crase no Registro Culto (Soft Gate):** *Assistir* (presenciar → *ao/à*), *obedecer/desobedecer* (*ao/à*), *visar* (tradicional *ao/à*; direto livre na fala), *preferir X a Y* (sem *do que*), *implicar* (acarretar → direto, sem *em*), crase em *àquele/àquela* e *onde* restrito a espaço físico no registro culto.

### 7. Estilo, Eufonia, Anti-Decalque e Verbos Leves
- **Eufonia:** Elimine ecos próximos (`-ão`, `-mente`, `-dade`, `-oso`, `-dor`, `-ndo` encadeado) intra-fala e na fronteira entre falas/sub-lotes contíguos, cacófatos (*"boca dela"*, *"por cada"*, *"vez passada"*, *"uma mão"*), gerundismo (*"vai estar fazendo"*) e hipercorreção de *"tinha"* para *"possuía"*.
- **Verbos Densos vs. Leves (Trava P0):** Use verbos específicos na narração/lore erudita, mas **preserve verbos leves naturais (*fazer, ter, dar, pôr, ficar*) na fala coloquial**.
- **Anti-Decalque Sintático do `EN`:**
  - Possessivo em parte do corpo: *"Levantou **sua** mão"* → *"Levantou **a** mão"*.
  - *Through* instrumental: *"Atacado **através de** magia"* → *"Atacado **com / por meio de** magia"*.
  - Locuções calcadas: *"Em termos de poder"* / *"Ao final do dia"* → *"Quanto ao poder"* / *"No fim das contas"*.
  - *Was able to*: *"Eu era capaz de ver o mar"* → *"Eu conseguia ver / via o mar"*.
  - Pronome duplicado neutro: *"Eu acho que eu devo ir"* → *"Acho que devo ir"* (mantenha o 2º só em foco contrastivo).
  - Passiva analítica em ação: *"O castelo foi atacado por monstros"* → *"Monstros atacaram o castelo"*.

### 8. Culturalização, Memes Condicionais e Classificação Indicativa
- Adapte idiomatismos à cosmologia e época da obra. Proíba memes/gírias datadas em fantasia/drama sério; em obras paródicas/pop, recrie por equivalência funcional duradoura.
- **Teto Etário (`policies.profanity_ceiling`):** Jamais exceda a severidade de calão/violência verbal da fonte japonesa (`rating_target`). Preserve 100% da lógica solucionável de enigmas/puzzles.

### 9. Dêixis Sensível ao Registro e Verbos Cinéticos (*Ir / Vir*)
- **Espacial Culta/Narrativa (Ternária):** `kore/koko` → `este/aqui`; `sore/soko` → `esse/aí`; `are/asoko` → `aquele/ali, lá`.
- **Espacial Coloquial em PT-BR:** Contraste binário nos pronomes (**`esse/isso` vs. `aquele/aquilo`**) sustentado pelos três advérbios **`aqui / aí / ali, lá`** (*"Me passa essa adaga aí"*, *"Olha essa ferida aqui"*). Não hipercorrija *"esse"* para *"este"* na fala espontânea.
- **Endofórica / Discursiva:** Retomar fato recém-dito/ocorrido (`これ / kore` situacional) exige **`isso / esse / essa`** (*"O que é isso?!"*, nunca *"isto"*). Reserve `isto/este` culto para catáfora (*"Ouça bem isto: ..."*).
- **Verbos Cinéticos:** Rumo ao interlocutor → **ir / levar** (*"Já vou aí!"* para *"いま行く / I'm coming!"*); rumo ao falante → **vir / trazer**.

### 10. Concordância, Protagonista Variável e Personagens Não Binários Canônicos
- Confira gênero/número pelo `scene_brief.json`. Três regimes: **(1) Diálogo com protagonista variável:** construção invariável natural (*"Que bom ter você aqui"*; `(a)` bloqueado no Hard Gate); **(2) UI estreita (`--ui-mode`):** invariável preferencial, `(a)` tolerado apenas como aviso; **(3) Não binário canônico no original:** conforme `pronoun_policy` e `policies.neutral_language` (`--allow-neutral-language`). Grafias `x`/`@` (`todxs`, `amig@s`) são sempre bloqueadas.

### 11. Mistérios, `_pins`, *Leitmotivs* e Rigor Lógico/Modal
- **Zero Spoiler de Sujeito/Gênero Oculto no `JA`:** Jamais revele identidade ou gênero deixados ocultos no japonês (`Accuracy/Spoiler-Ambiguity`, *critical*), mesmo que o inglês tenha escolhido um pronome por limitação gramatical.
- **Simetria de Termos (`_pins`) e *Leitmotivs*:** Siga os `_pins` injetados em cada linha de `block_entries` e mantenha `leitmotivs` idênticos em todo o jogo (`--dossier` e `audit-canon`), preservando escopo de negação (*sequer, a menos que, apenas*) e modais.

### 12. Micro-Textos, Tipologia de Reiss e Acessibilidade
- **Tipologia Funcional:** *Informativa* (tutoriais/habilidades: invariância estrita de verbos de mecânica); *Expressiva* (história/lore diegética: diferenciação estilística do autor fictício); *Operativa* (menus/prompts: concisão e paralelismo morfossintático).
- ***Barks* e Acessibilidade:** Ataque rítmico enxuto em *barks* repetitivos, identificação clara de falantes *off-screen* e independência de cor isolada para transmitir regras.
