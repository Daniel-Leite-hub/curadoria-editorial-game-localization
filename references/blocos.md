# Curadoria de dois ou mais blocos

Aplique esta regra sempre que a curadoria solicitada abranger vários blocos. O agente principal coordena os subagentes e mantém a única conexão de escrita. A CLI verifica os artefatos e grava a rodada. Quem executa a delegação e confere a identidade real dos participantes é o principal.

O [exemplo executável](../demo/run_review.py) usa revisores simulados para testar o protocolo localmente. Em produção, preserve as identidades e os pareceres reais.

## Preparar e distribuir

1. Confirme o banco autoritativo, o perfil e o escopo. Execute `status` e [prepare a leitura integral](integral.md) por cena. Registre no plano, **antes da revisão**, os IDs exatos das ocorrências elegíveis solicitadas em cada bloco. Confronte a união com o pedido e contabilize exclusões e pendências. Se o projeto já define B001, B002 etc., preserve essas unidades. Um bloco pode abranger várias cenas, cada uma com seu dossiê, brief e lote. Uma cena pode alimentar mais de um bloco com IDs disjuntos. Não atribua as bordas como alvos.
2. Crie um subagente por bloco em contexto independente. Registre os identificadores reais retornados e convoque os mesmos autores para a revisão. No Codex, use `spawn_agent` e `followup_task` quando disponíveis. Em outros ambientes, use os recursos equivalentes. A CLI confere a documentação da revisão, sem criar agentes nem autenticar pessoas. Escalone em ondas se a concorrência for limitada. Organize as rodadas de revisão com dois ou mais autores. Se sobrar um bloco, cruze com um autor diferente já designado ou planeje um único ciclo entre ondas. Se faltar recurso para delegar, preserve o trabalho já feito e declare o que ficou sem revisão.
3. Envie a cada autor apenas os alvos do seu bloco, os critérios editoriais, o brief, o contexto confirmado de leitura, o glossário pertinente e um recorte do modelo de lote. Use arquivos de saída exclusivos ou receba o JSON na resposta. Preserve o modo direto ou de revisão do projeto. O catálogo, credenciais e dados brutos de provedores ficam com o principal.
4. O autor registra a própria identidade em `author` no brief, faz as duas passagens, preserva `batch_id`, `scene_id`, `scene_version`, `id` e `expected` e devolve uma decisão por alvo. Use `propose` ou `keep` com o texto explícito. Para `pending_ingame` ou `pending_source` descreva o que falta na nota. Encaminhe sugestões de glossário ao principal separadamente. Os subagentes não executam CLI de banco, SQL, chamadas externas, aprovação, LQA, alteração de cânone ou nova delegação.

Antes da revisão, o principal preserva a primeira redação de cada parte com `seal` e usa o arquivo resultante no campo `brief` do plano e em `review-block`. Não refaça a primeira redação para contornar uma redução. O revisor recebe apenas o pacote filtrado e o contexto de leitura necessário. Confira o efeito de cada alteração nas falas vizinhas.

## Ordenar o trabalho

Determine se cada bloco depende de acontecimentos, revelações ou formas de tratamento do anterior. Em caso de dúvida, confira a rota com o projeto antes de paralelizar. Um dossiê por cena continua necessário quando o projeto usa blocos de tamanho fixo. Use uma pasta por etapa para conservar os arquivos revisados.

- **Independentes.** Mantenha o plano padrão abaixo. Cada autor pode produzir sua parcela em paralelo. O principal valida a rodada completa e a grava em uma transação.
- **História principal, rotas e suportes encadeados.** Planeje os autores e os escopos na ordem narrativa e acrescente `"sequential": true` ao lado de `blocks`. O autor de B02 faz a revisão de B01 antes de escrever B02. A última etapa é revisada pelo autor de B01. Somente a etapa em andamento pode ser gravada. Preserve os arquivos das anteriores e reserve os caminhos futuros. Os arquivos das etapas futuras ainda podem não existir.
- **Vinte ou mais blocos.** Mantenha o plano, os recibos, as dependências e o ponto de retomada em disco. Escalone a execução pelas vagas disponíveis. Preserve a autoria individual em toda a fila. Se houver cadeias e trechos independentes misturados, organize planos coerentes ou use uma cadeia única na ordem confirmada.

Para uma cadeia, o principal executa os comandos abaixo a cada etapa depois dos pareceres, substituindo B01 pelo ID atual. Para uma análise sem persistência, respeite o escopo. Se uma cópia de ensaio for permitida, faça nela a simulação completa. Se nenhuma escrita for autorizada, entregue a leitura em ordem com passagem de contexto provisória e declare a gravação e suas verificações pendentes.

```powershell
python -B $cli @catalogo check-blocks --plan plano.json --block B01 --out B01/previa.json
python -B $cli @catalogo apply-blocks --plan plano.json --block B01 --out B01/recibo.json
```

Confira o recibo, a cobertura dos IDs, os avisos, os graves e os críticos. Feche as cenas completas e registre a passagem de contexto antes de preparar B02. Em cena dividida, compartilhe o brief e as últimas dez falas já decididas da parte anterior, identificando propostas e aprovações. Não antecipe versões PT-BR dos alvos de tradução direta. Use `prepare` novamente após a gravação e qualquer delta de memória. A CLI verifica recibos anteriores, versões, alterações externas e o marcador `prepared_after`. O principal confere o vínculo narrativo, o conteúdo da passagem e a autorização de cada ação.

## Cruzar a leitura

No protocolo 7.4, faça primeiro a [leitura oral por parcela](revisao.md) e registre o parecer. Só então o principal gera `review-block` para cada parcela. O pacote contém fontes, candidato ou pendência e o hash da versão de trabalho. A ordem do plano define o revisor. Com A e B, A revisa B e B revisa A. Com A, B e C, B revisa A, C revisa B e A revisa C. Inclua contexto de leitura suficiente para conferir a transição entre blocos e as relações narrativas comprovadas. O revisor recebe o pacote e os critérios, sem instruções sobre a conclusão esperada.

O revisor compara todas as ocorrências, inclusive mantidas e pendentes. Examine sentido, negação, modalidade, voz, termos, continuidade, variáveis e comandos. Devolva `reviewer`, `review_hash`, `evaluated_ids` e `issues`. Cada achado cita a chave, o critério P0 ou C1–C12, o trecho da fonte primária, o impacto e a correção ou evidência necessária. Não invente falhas nem substitua sinônimos por preferência. Para uma parcela sem achados, o formato é o seguinte.

```json
{
  "reviewer": "/root/curador_b",
  "review_hash": "copiar do pacote revisar.json",
  "evaluated_ids": [["Ponte", 1], ["Ponte", 2]],
  "fidelity": [
    {"id":["Ponte",1],"omission":"ok","addition":"ok","intent":"ok"},
    {"id":["Ponte",2],"omission":"ok","addition":"ok","intent":"ok"}
  ],
  "issues": [], "responses": []
}
```

O principal decide as divergências pela fonte e pelo contexto, preserva os pareceres anteriores e solicita ao revisor outra leitura da versão reconciliada. Um problema de evidência pode receber uma pendência fundamentada. Um parecer final sem achados confirma a adequação dessa decisão. Preserve achados em aberto até a reavaliação. A conferência entre autores é anterior à gravação e tem seu próprio recibo. Quando houver requisito de MQM, execute também o fluxo de MQM sobre os candidatos vigentes.

## Gravar e retomar blocos independentes

O plano é do principal. Os caminhos de arquivo são relativos ao JSON do plano ou absolutos. Na lista `parts`, indique uma parcela por cena do bloco. Use `batch_id` distinto por parcela. Exemplo de dois blocos da mesma cena.

```json
{
  "blocks": [
    {"id":"B01","author":"/root/curador_a","parts":[
      {"ids":[["Ponte",1],["Ponte",2]],"dossier":"cena.json","brief":"B01/integral.json",
       "batch":"B01/lote.json","review":"B01/parecer.json"}]},
    {"id":"B02","author":"/root/curador_b","parts":[
      {"ids":[["Ponte",3],["Ponte",4]],"dossier":"cena.json","brief":"B02/integral.json",
       "batch":"B02/lote.json","review":"B02/parecer.json"}]}
  ]
}
```

Use `$cli` e `@catalogo` conforme [operação da CLI](operacao.md). Na pasta de trabalho, o principal gera os pacotes e aguarda a revisão antes de conferir a rodada.

```powershell
python -B $cli @catalogo review-block --dossier cena.json --brief B01/integral.json --batch B01/lote.json --out B01/revisar.json
python -B $cli @catalogo review-block --dossier cena.json --brief B02/integral.json --batch B02/lote.json --out B02/revisar.json
```

Registre cada versão com `record-review --stage cross` e confira `complete`. Após receber todos os pareceres finais, execute `check-blocks`, confira os avisos técnicos e compare os IDs do plano com a solicitação original. Para análise sem gravação, encerre na prévia. Em curadoria autorizada, confirme o backup SQLite consistente e execute `apply-blocks`. A rodada grava propostas, decisões e rastreabilidade em uma transação. Aprovação, mudança canônica e resolução de LQA são operações próprias do principal no escopo autorizado.

```powershell
python -B $cli @catalogo check-blocks --plan plano.json --out previa.json
python -B $cli @catalogo apply-blocks --plan plano.json --out recibo.json
python -B $cli @catalogo status --scene Ponte
```

Confirme cada recibo em `ce_batches.result.cross_review` e o histórico em `ce_history`. O recibo identifica bloco, autor, revisor, hash e IDs avaliados. Para uma tentativa interrompida, consulte o estado e repita o mesmo plano com os mesmos artefatos e IDs. A repetição idêntica devolve os recibos. Quando a fonte, o estado ou a proposta mudar, reconcilie os dados e repita a revisão afetada. Se houver nova edição de um lote já gravado, use outro ID. Informe blocos recebidos, cruzados, gravados, pendências, falhas e reexecuções sem duplicar contagens. Em catálogos com gravador próprio, preserve o formato e aplique os mesmos critérios de autoria, cobertura, versão e escrita exclusiva pelo principal.
