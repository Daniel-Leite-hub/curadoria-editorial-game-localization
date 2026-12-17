<p align="center">
  <img src="docs/assets/curadoria.svg" width="100%" alt="Curadoria editorial de jogos em PT-BR. Na cena da emboscada, o mensageiro é interrompido logo após revelar o traidor.">
</p>

<p align="center">
  <a href="https://github.com/Daniel-Leite-hub/curadoria-editorial-game-localization/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/Daniel-Leite-hub/curadoria-editorial-game-localization/ci.yml?branch=main&amp;label=testes" alt="Testes e demonstrações na main"></a>
  <a href="scripts/curadoria.py"><img src="https://img.shields.io/badge/Python-3.10%2B-3776ab?logo=python&amp;logoColor=white" alt="Python 3.10 ou superior"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/licen%C3%A7a-MIT-65549b" alt="Licença MIT"></a>
</p>

<p align="center">
  <strong><a href="https://daniel-leite-hub.github.io/curadoria-editorial-game-localization/">Abrir a demonstração interativa</a></strong> &nbsp;·&nbsp;
  <a href="#os-149-testes">149 testes</a> &nbsp;·&nbsp;
  <a href="README.en.md" lang="en">English</a>
</p>

**Traduza e revise cenas de jogos sem perder a voz dos personagens.** A skill reúne as falas, o glossário e o que cada personagem já sabe. O Codex coordena a revisão cruzada. A ferramenta em Python confere os comandos do jogo e salva propostas no SQLite sem substituir o texto aprovado.

**Novidades da v7.5.0** · [GPT + Gemini opcional, solo por padrão](references/dupla.md) · [Tradução integral](references/integral.md) · [Leitura oral por versão](references/revisao.md) · [Auditoria MQM em duas etapas](references/red_team.md)

O modo solo continua como padrão. Para adicionar uma tradução independente, peça **“Revise este bloco com GPT e Gemini em paralelo”**. O modo duplo requer o Antigravity CLI autenticado e autorização para enviar as falas selecionadas ao Google. Confira a prévia local antes do envio. O Codex compara as versões sem gravar a resposta externa no catálogo.

O mensageiro tem tempo de dizer o nome do traidor? Primeiro traduza a fala inteira e preserve a interrupção. Se surgir um alerta de duração, leve o texto completo para a conferência no jogo. A equipe decide sobre um possível corte só depois de ver a cena.

## Experimente no navegador

A [demonstração interativa](https://daniel-leite-hub.github.io/curadoria-editorial-game-localization/) abre em português e também tem uma [versão em inglês](https://daniel-leite-hub.github.io/curadoria-editorial-game-localization/?lang=en). Troque o idioma durante a revisão sem perder as escolhas nem o texto em edição. A simulação usa dados fictícios, roda no navegador e não altera o catálogo.

| O que experimentar | O que observar |
| --- | --- |
| [Revisar dois blocos](https://daniel-leite-hub.github.io/curadoria-editorial-game-localization/#review) | Preserve a redação, registre a leitura oral e escolha Ana para revisar o próprio bloco. A simulação recusa a autorrevisão. Escolha Beto, grave como agente principal e inverta os papéis no segundo bloco. |
| [Repetir um lote e auditar a cena](https://daniel-leite-hub.github.io/curadoria-editorial-game-localization/#review) | Após gravar, use **Repetir último lote**. A contagem permanece a mesma. Na auditoria, leia primeiro as fontes da cena. Registre a leitura para liberar a comparação com o PT-BR. |
| [Testar o validador](https://daniel-leite-hub.github.io/curadoria-editorial-game-localization/#playground) | Selecione **Corrigido** e depois **Quebrar itálico**. Verifique o efeito sobre os cinco controles. Experimente também remover a cor ou inserir `seu {weapon}`. |
| [Comparar as seis falas](https://daniel-leite-hub.github.io/curadoria-editorial-game-localization/#compare) | Selecione os IDs 101 a 106 para ver japonês, inglês, rascunho, proposta e justificativa. As setas da cena percorrem as mesmas falas. |

> **Resultado da rodada** · 5 propostas · 1 pendência visual · 0 novas aprovações<br>
> As seis falas têm uma decisão. A fala 106 ainda exige uma conferência no jogo.

## Uma emboscada em seis falas

> **Mensageiro** — Eu vi as cartas ontem! Quem nos traiu foi o chanceler—

Se a frase começar com “O chanceler”, o jogador descobre o traidor antes da hora. A tradução deixa o nome do cargo para o instante em que a fala é interrompida.

Na [cena de exemplo](demo/scene_brief_demo.json), o japonês orienta o sentido e o inglês serve de apoio. Veja como isso afeta a voz, os nomes e até a escolha de um possessivo.

| Do rascunho à proposta | Por que mudar? |
| --- | --- |
| **102 · Guarda**<br>Certamente! → **Sim!** | A resposta japonesa *はい。* é curta. Seguir o inglês *Why, certainly!* daria ao guarda um tom cerimonioso em plena emboscada. |
| **103 · Aldric**<br>Espada da Manhã → **Espada da Aurora** | O nome segue o glossário. As marcas de cor continuam em volta do nome inteiro. |
| **104 · Bram**<br>equipe seu `{weapon}` → **empunhe `{weapon}`** | O jogo pode inserir “escudo” ou “espada”. Sem o possessivo, a fala funciona nos dois casos. |

A fala 106 fica pendente até que alguém confira se a cena dá pistas visuais sobre o gênero do guarda. [Veja as seis decisões e suas justificativas](demo/sublote_aprovado_demo.json).

## Execute a demonstração com SQLite

Na raiz do projeto, com **Python 3.10 ou superior**, execute o comando abaixo. O [roteiro local](demo/run_review.py) simula os dois autores, o leitor de PT-BR e o auditor, usa a CLI real e confere os recibos em uma cópia temporária do catálogo fictício. Funciona offline com a biblioteca padrão.

```bash
python -B demo/run_review.py
```

## Instalar no Codex

Use uma cópia da branch [`main`](https://github.com/Daniel-Leite-hub/curadoria-editorial-game-localization/tree/main). Em **Code → Download ZIP**, extraia o arquivo e renomeie a pasta que contém `SKILL.md` para `curadoria-editorial-game-localization`.

1. Se estiver atualizando, guarde a pasta anterior fora do diretório de skills.
2. Coloque a pasta `curadoria-editorial-game-localization` em `$HOME/.codex/skills/` ou em `$CODEX_HOME/skills/` se você personalizou o caminho.
3. Confira se o arquivo ficou em `skills/curadoria-editorial-game-localization/SKILL.md` e abra uma nova sessão do Codex.

**Experimente este pedido**

> Use `$curadoria-editorial-game-localization` para revisar a cena `SCN_01_EMBOSCADA` em uma cópia do catálogo de demonstração. Compare as falas 101 e 102 com o japonês e explique o que muda se seguirmos o inglês. Mostre as propostas sem gravar nem aprovar.

Para trabalhar com um jogo, defina no [perfil SQLite](profiles/entries.json) a chave de cada ocorrência, a fonte principal, o idioma de apoio e a coluna que contém os comandos do motor. Teste o perfil em uma cópia criada com `backup`. O [guia de operação](references/operacao.md) traz os comandos e um roteiro de migração da versão 6.

## Da leitura à aprovação

1. **Leia a cena inteira.** Identifique interlocutores, escolhas, virada e divergências entre as fontes. Em `direct`, escreva antes de ver o rascunho. Em `review`, examine também o PT-BR existente. Valide a leitura, confira as referências de voz e preserve a primeira redação com `seal`.
2. **Leia o diálogo em voz alta.** Um leitor independente recebe apenas o PT-BR. Ele confere voz, ritmo e repetições. Registre o parecer oral antes de enviar a versão ao revisor cruzado.
3. **Distribua os blocos e confira cada versão.** A partir de dois blocos, o agente principal designa um subagente por bloco. Cada autor revisa outro bloco depois da leitura oral. Se o texto mudar, repita os pareceres. Só o principal grava. Em sequências narrativas, ele confere a gravação e repassa o contexto antes da próxima tradução.
4. **Audite cada cena do protocolo 7.4.** O auditor independente lê as fontes e registra sua interpretação antes de receber o PT-BR. A auditoria de qualidade (MQM) confere omissões, acréscimos e intenção por fala. Só uma cena capital legada sem outra exigência de MQM admite dispensa expressa.
5. **Aprove apenas o que foi autorizado.** O relatório de decisões mede a cobertura do trabalho. O de aprovações mostra quais textos têm aprovação vigente. Encaminhe dúvidas visuais e de áudio para conferência no jogo (LQA).

<details>
<summary><strong>Comandos por etapa e diferenças para a versão 6</strong></summary>

A interface de linha de comando (CLI) valida os arquivos e registra as decisões. A delegação e a identificação dos participantes ficam com o agente principal.

| Objetivo | Comandos do fluxo por perfil |
| --- | --- |
| Preparar o catálogo e a cena | `backup` → `status` → `prepare --integral` → `validate-brief` → `seal` |
| Registrar a leitura oral | `oral-input` → `record-review --stage oral` |
| Conferir e aplicar um bloco | `check` → `apply` |
| Conferir e aplicar uma rodada com revisão cruzada | `review-block` → `record-review --stage cross` → `check-blocks` → `apply-blocks` |
| Auditar termos e encaminhar dúvidas visuais | `audit-canon`, `export-fit` e `export-lqa` |
| Preparar e registrar a auditoria independente | `mqm-input --sources-only` → `mqm-input --reading` → `mqm-report --record` → `review-history` |
| Medir cobertura e aprovações separadamente | `close --level decisions` e `close --level approved` |

No fluxo por perfil, aprovar exige a ação `approve`, a opção `--approve` e autorização para as ocorrências. **O comando clássico `apply-subbatch` escreve no campo aprovado.** Use um único fluxo de gravação por rodada. Consulte a [CLI clássica](references/ferramental_cli.md) e os [contratos da versão 6](references/schemas.md) para projetos anteriores.

</details>

<details>
<summary><strong>Integração com Studios de tradução</strong></summary>

O [perfil genérico](profiles/entries.json) identifica uma fala pelo par `scene_id` e `id`. Isso permite tratar o mesmo número de fala em cenas diferentes. O histórico registra a versão das fontes para sinalizar alterações posteriores.

Em ambientes com as skills complementares, `$traducao-jogos-ptbr` orienta a preparação do projeto e `$ptbr-translation-studio` cuida da extração, da reconstrução e da conferência do texto exportado. A curadoria trabalha sobre o catálogo compartilhado. As duas skills são opcionais e instaladas separadamente.

O [perfil de Ar tonelico](profiles/artonelico.json) depende de um Studio local compatível. O pacote de demonstração contém apenas dados fictícios.

</details>

## Os 149 testes

**Os 149 testes passaram localmente na versão 7.5.0.** O [GitHub Actions](https://github.com/Daniel-Leite-hub/curadoria-editorial-game-localization/actions/workflows/ci.yml) executa a suíte e as duas demonstrações em Python 3.10, 3.12 e 3.13. A configuração sem Studio prevê 146 testes e três integrações opcionais.

| Cobertura | Testes |
| --- | ---: |
| [CLI clássica e validação editorial](scripts/tests/test_curadoria.py) | 72 |
| [Perfis, catálogo e fluxo do Codex](scripts/tests/test_codex.py) | 18 |
| [Blocos e revisão cruzada](scripts/tests/test_blocos.py) | 15 |
| [Leitura e tradução integral](scripts/tests/test_integral.py) | 13 |
| [Pareceres por versão e auditoria cega](scripts/tests/test_revisao.py) | 8 |
| [Regras de continuidade e qualidade](scripts/tests/test_regras.py) | 9 |
| [Integração com o Studio de Ar tonelico](scripts/tests/test_studio_artonelico.py) | 3 |

```bash
python -B scripts/curadoria.py --version
python -B -m unittest discover -s scripts/tests -v
python -B demo/run_review.py
python -B demo/run_demo.py
```

Para incluir as três [integrações opcionais](references/operacao.md), aponte `CURADORIA_ARTONELICO_CATALOGO` para uma cópia de ensaio compatível e `CURADORIA_ARTONELICO_STUDIO` para a pasta confiável do Studio. A [demonstração clássica](demo/run_demo.py) introduz erros de propósito, aplica o lote corrigido na cópia e exporta a pendência visual.

## Documentação

| Para quem | Leituras |
| --- | --- |
| Traduz e revisa diálogos | [Voz, sentido e ritmo](references/criterios_editoriais.md) · [Comandos, variáveis e limites de tela](references/tecnico_tokens.md) |
| Coordena a curadoria | [Instruções da skill](SKILL.md) · [Revisão cruzada e continuidade](references/blocos.md) |
| Audita a qualidade | [Protocolo MQM](references/red_team.md) · [Exemplo de parecer legado](examples/parecer_mqm_exemplo.json) |
| Integra outro jogo | [Perfis, formatos e comandos](references/operacao.md) · [Configuração do Codex](agents/openai.yaml) |

---

**[Daniel Leite](https://github.com/Daniel-Leite-hub)** · Análise e Desenvolvimento de Sistemas, IFPI · Piauí, Brasil<br>
[LinkedIn](https://www.linkedin.com/in/danielnunesleitedev/) · [Licença MIT](LICENSE)
