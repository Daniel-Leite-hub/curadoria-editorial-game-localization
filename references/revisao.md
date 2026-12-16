# Revisão por versão · 7.4

Aplicar às novas rodadas integrais e aos adaptadores que ativam `review_protocol` 7.4. Manter os relatórios legados intactos. [Operação](operacao.md) define `$cli` e `@catalogo`. O [ensaio executável](../demo/run_review.py) mostra o fluxo em uma cópia do catálogo. Para análise sem persistência, usar uma cópia de trabalho.

## Antes de escrever

Na preparação, `--voices vozes.json` aceita um objeto com `samples`. Cada exemplo tem `id` completo, `speaker`, `addressee`, `primary`, `source_hash` e `pt_br` extraídos da ocorrência vigente por `revisao.voice_example(cat, id)`. Calcular `version` com `catalogo.digest` sobre esse retorno antes de acrescentar metadados. Usar `status: "candidate"` até a validação editorial. Excluir exemplos da própria ocorrência e conferir as falas no contexto original.

1. Começar pela cena e pela voz da fonte primária. Consultar preferencialmente duas ou três amostras estáveis por personagem, em situações diferentes. Identificar tratamento, ritmo, grau de polidez e o que muda sob tensão.
2. Só usar `status: "validated"` com validação efetiva. Registrar `validated_by`, `trait`, `situation` e `evidence`. Se o texto, a fonte, a versão ou a interlocução mudar, revalidar. Isso não aprova texto no catálogo.
3. Em `scene_spotlight`, consultar `stable_voice_anchors`, `voice_candidates` e `without_validated_anchors` separadamente. A memória recente contextualiza a cena. Não copie vícios recorrentes de propostas provisórias. Se não houver âncora, indicar a lacuna e orientar a voz pela fonte.

## Oralidade antes da comparação

A coordenação preserva a primeira redação com `seal` ou com o adaptador. Para cada versão, enviar apenas o pacote oral a um leitor próprio, sem histórico da conversa, fontes, glossário, pareceres ou notas do autor. Ler o diálogo brasileiro encadeado e localizar tropeços, repetições, respostas pouco naturais, mudanças de tratamento e de registro. Não atribuir evidência de áudio a uma leitura textual.

```powershell
$parte = @('--dossier','cena.json','--brief','integral.json','--batch','lote.json')
python -B $cli @catalogo oral-input @parte --out oralidade.json
python -B $cli @catalogo record-review @parte --stage oral --report oral.json --out recibo_oral.json
```

Exemplo de `oral.json` para uma fala com eco intencional. Copiar o hash e usar todas as chaves do pacote.

```json
{
  "review_hash":"hash do pacote", "reviewer":"leitor", "evaluated_ids":[["Ponte",1]],
  "reading":"A repetição marca o susto antes da resposta.",
  "echo_decisions":[{"id":["Ponte",1],"decision":"keep","reason":"A personagem gagueja quando reconhece o lugar."}],
  "issues":[], "responses":[]
}
```

O aviso traz o trecho, a família, as formas e posições quando três demonstrativos da mesma família aparecem em até doze palavras. Registre uma decisão por chave sinalizada e explique se há hesitação, ênfase, motivo recorrente ou repetição acidental. Examine também ecos entre falas. Use `keep` ou `revise`. Para `revise`, inclua o achado. Nenhum alerta altera ou condena a fala.

## Revisão cruzada e fidelidade

No plano de blocos, só após a etapa oral concluída, entregar o pacote de comparação a outro revisor. Para gravação individual use `check` e `apply` após a oralidade. O MQM continua obrigatório na conclusão de ambos.

```powershell
python -B $cli @catalogo review-block @parte --out revisar.json
python -B $cli @catalogo record-review @parte --stage cross --report parecer.json --out recibo_cruzada.json
```

Use `review_hash`, `reviewer`, `evaluated_ids`, `issues` e `responses` como na etapa oral. Substitua `reading` e `echo_decisions` por `fidelity`. Na revisão cruzada e no MQM, avaliar por ocorrência o que se perdeu, o que foi acrescentado e se houve alteração de intenção, certeza, foco, polidez, sujeito ou destinatário. Uma frase maior também pode omitir sentido.

```json
{
  "fidelity":[
    {"id":["Ponte",1],"omission":"ok","addition":"explicit","intent":"ok",
     "source":"お嬢様？","pt":"O que acha","effect":"A pergunta dirigida à senhora pede sua opinião."}
  ]
}
```

Cada eixo aceita `ok` ou `issue`. Em `addition`, `explicit` indica uma função implícita que ficou explícita. Citar a pista literal `source`, o trecho `pt` e o efeito. Uma informação sem apoio, como afirmar que alguém revelou um segredo numa simples concordância, exige um achado. Toda chave com achado e fonte disponível pede `source` e `effect`. Se a fonte faltar, documentar a pendência. A CLI verifica cobertura e trechos literais. A decisão de sentido é editorial.

Em oralidade e cruzada, registrar cada achado com `id` e `diagnosis`. Antes de alterar o texto, a coordenação acrescenta uma resposta por achado em ordem, por exemplo `{"decision":"revise","reason":"A resposta virou uma ordem."}`. Guardar inclusive pareceres que pedem revisão. O recibo `complete: false` indica que o registro foi salvo e a etapa segue aberta. Revisar a nova versão desde a oralidade. Na cruzada, obter um parecer final sem questões pendentes para o plano. Não apagar os anteriores. Gravar com [o plano](blocos.md) depois da conferência.

## Auditoria MQM em duas entregas

Escolher um auditor que não participou da autoria, da oralidade nem da cruzada, em contexto novo. Para subagentes, consultar `list_agent_models` e selecionar um modelo diferente quando autorizado e disponível. O auxiliar abaixo compara identificadores fornecidos, em ordem de preferência. Ele não inicia agentes nem envia dados. Ao especificar outro modelo, usar `fork_turns="none"`. Na ausência de diversidade confirmada, usar um contexto independente e documentar a releitura da coordenação. Identidades de agentes e modelos são campos distintos. Não inferir famílias distintas de dois nomes de modelo.

```powershell
python -B scripts/selecionar_auditor.py --curator A --available A B --authorized A B
python -B $cli @catalogo mqm-input --scene CENA --sources-only --out fontes.json
```

Entregar apenas `fontes.json` ao auditor. Solicitar diagnóstico das vozes, elipses, repetições, ambiguidades, modalidade e riscos de revelação. Para a primeira leitura exigir exatamente cinco campos, com todas as chaves das fontes, inclusive as que não forem elegíveis para tradução.

```json
{
  "scene_id":"CENA","reviewer":"auditor","source_hash":"copiar das fontes",
  "evaluated_ids":[["Ponte",1]],"source_reading":"O tratamento respeitoso termina em consulta."
}
```

```powershell
python -B $cli @catalogo mqm-input --scene CENA --reading leitura_cega.json --out auditoria.json
python -B $cli @catalogo mqm-report --report mqm.json --record --out recibo_mqm.json
python -B $cli @catalogo review-history --scene CENA --out historico.json
```

A segunda entrega grava a leitura antes de publicar o pacote com PT-BR. Agora enviar o pacote e o contexto necessário sem notas ou pareceres. No [parecer MQM](operacao.md#mqm-pendências-e-cobertura), copiar `reading_stamp`, `review_hash`, `reviewer`, `source_hash` e `source_reading`. Usar os IDs efetivamente avaliados desta etapa e `fidelity`. Informar os modelos reais em `curator_model` e `auditor_model` quando conhecidos. Para `review_type: "human"` exigir leitura humana real. A coordenação inclui `coordination.responses` como lista de justificativas em texto, uma por achado, e `coordination.reread` se os modelos coincidirem ou forem incertos. Registrar inclusive achados graves e críticos, com reavaliação para resolvê-los. Só fechar com cobertura integral vigente e sem bloqueios.

`review-history` exporta os registros orais, cruzados e cegos, além dos pareceres MQM, suas respostas e a situação na data do registro. Consultar `status` para a situação atual. A ordem dos registros é verificável. A CLI não comprova isolamento fora do fluxo ou a leitura efetiva de um agente.

## Ensaio controlado

Antes de adotar ou trocar um método de revisão, calibrar em material isolado. Na raiz da skill gerar um arquivo novo. Enviar só o ensaio a cada revisor, sem acesso ao código ou ao gabarito.

```powershell
python -B scripts/calibrar.py --out ensaio.json
python -B scripts/calibrar.py --report avaliacao.json --out resultado.json
```

A resposta contém `version`, `reviewer`, `model` e `answers` com `id`, `label` e `reason` por item. Conferir os falsos alertas nos controles e os problemas perdidos. A categoria `echo` pede atenção ao som e ao contexto. Não estabelecer cotas, corrigir por pontuação ou tratar a amostra como estimativa da qualidade de todo o jogo.
