# Tradução integral por cena

Use este fluxo em trabalhos novos. As opções de banco e perfil precedem o subcomando, como no [ensaio em PowerShell](operacao.md). Os adaptadores de projeto que preservam a primeira redação e validam a leitura por conta própria podem continuar usando seus contratos. Não regrave o histórico para migrar um projeto.

## Antes de escrever

1. Mapeie no perfil a fonte primária, o apoio, o texto técnico, as vozes e os destinatários disponíveis. Confirme a ordem de execução e as escolhas. No modo direto, mantenha traduções anteriores da própria ocorrência fora da leitura inicial.
2. Execute `prepare --scene CENA --mode direct --integral --out cena.json --brief-template leitura.json --template lote.json`. Para menus use `--integral ui` e descreva `purpose`. Para avaliar uma tradução existente use `--mode review`. Acrescente `--context contexto.json` para uma transição comprovada.
3. Preencha `author` com o identificador real. Divida `units` em unidades de sentido, cada uma com `ids` completos e `reading` sobre a ação, intenção e mudança de tom. Mantenha a ordem do dossiê e inclua até as linhas excluídas da escrita. Descreva alternativas separadamente, sem encenar dois ramos como sequência única.
4. Em narrativa, documente a interlocução, a virada por chave e a continuidade em `continuity_note`. Identifique abertura ou lacuna de evidência. Em `character_arcs` use as chaves de voz do modelo. Preencha estado de entrada e saída, `knowledge` e `voice` ou justifique uma participação pontual em `incidental_reason`. Quando o perfil não identifica vozes, conserve a chave técnica, discrimine os interlocutores inferidos pelas ocorrências e registre dúvidas. Não invente identidades.
5. Compare toda a cena. Em `ja_en_divergence_watch` registre cada diferença relevante com `line_id`, `ja_nuance`, `en_divergence` e `pt_strategy`. Esses nomes históricos correspondem à fonte principal e ao apoio do perfil. Lista vazia exige `no_divergence_reason`. Uma linha pode ter várias diferenças. Se faltar a fonte principal, use `pending_source`.
6. Rode `validate-brief --dossier cena.json --brief leitura.json` antes de traduzir.

## Passagem entre cenas

No contexto, indique em `lead_in` as chaves anteriores pertinentes em ordem narrativa. Confirme o percurso e a última chave pelo roteiro. Exemplo com uma voz que retorna e um personagem ausente cuja ficha é preservada.

```json
{
  "lead_in": [["PONTE", 8], ["PONTE", 9]],
  "evidence": "A saída 9 da ponte aponta para a chegada ao cais pela rota norte.",
  "continuity": {
    "previous_scene": "PONTE", "last_id": ["PONTE", 9], "next_scene": "CAIS",
    "synopsis": "Lia ouviu o sino. Tom ficou na ponte.",
    "threads": ["Quem tocou o sino?"],
    "voices": {
      "Lia": {"state": "Alerta", "knowledge": "Ouviu o sino sem ver ninguém.", "voice": "Perguntas diretas.", "address": "Trata Tom por você."},
      "Tom": {"state": "À espera", "knowledge": "Viu Lia partir.", "voice": "Fala pausada.", "address": "Chama Lia pelo nome."}
    }
  }
}
```

Inclua as vozes da próxima cena. Nas estreias, indique o que a fonte já permite inferir. A CLI recupera até dez exemplos elegíveis vigentes do percurso fornecido, identifica propostas e aprovações, e recusa referências desatualizadas. Uma mudança nessa passagem exige preparar novamente a cena. A passagem temporária não atualiza `ce_memory`. Confira a rota manualmente. O catálogo isolado não prova o vínculo dramático.

## Texto e revisão

Traduza integralmente antes de discutir encaixe. Confira modalidade, destinatário, registro, pausas, repetições, revelações e transições. Leia em voz alta. Uma reação breve pode ser pergunta, assentimento ou ordem. Confira qual é o efeito no contexto e preserve a pontuação que o produz. Verifique também artigos de nomes próprios, marcas de tratamento e continuidade sintática entre legendas.

Preencha o lote, inclusive o `text` de `keep` e de `pending_ingame`. Só `pending_source` fica sem texto. Antes da primeira revisão, execute uma vez por lote.

```powershell
python -B $cli @catalogo seal --dossier cena.json --brief leitura.json --batch lote.json --out integral.json
python -B $cli @catalogo check --dossier cena.json --brief integral.json --batch lote.json
```

Guarde `integral.json` intacto. O comando `seal` recusa um destino já existente. Use esse arquivo como `--brief` em cada revisão, na prévia, no plano de blocos e na gravação. Após editar o lote, repita a revisão afetada. As verificações comparam a extensão do texto visível em português com a primeira redação, a decisão anterior e a aprovação vigente. Em `review`, protegem também o rascunho examinado. Na tradução direta, o tamanho de um rascunho legado oculto não determina a redação. Reduções ficam pendentes para discussão posterior. Não acrescente enchimento nem refaça a base para passar. O controle de comprimento não detecta omissões em uma frase do mesmo tamanho. A revisão do sentido continua obrigatória.

Antes de aplicar, faça a [leitura oral e a revisão por versão](revisao.md). Use `record-review` no catálogo de trabalho, inclusive quando o parecer pedir ajustes. No plano de blocos, registre também a revisão cruzada.

## Auditoria e encaixe

O auditor recebe `mqm-input --scene CENA --sources-only --out fontes.json` antes de ver o PT-BR. Registra a leitura em `source_reading` e copia `source_hash`. Só depois entregue `mqm-input --scene CENA --reading leitura_cega.json --out auditoria.json` e o contexto pertinente, sem notas ou conclusões de quem traduziu. Siga o [protocolo MQM](red_team.md). A coordenação acrescenta `coordination.responses`, uma resposta por achado na mesma ordem. Se os modelos forem iguais ou incertos, documente em `coordination.reread` quais passagens releu e o que concluiu, mesmo com `issues` vazio. O registro aceita achados. Confira `mqm_current` e os bloqueios em `status`. A CLI confere dados declarados, sem comprovar quem leu ou a ordem real de leitura.

Gere `export-fit --scene CENA --out conferir_depois.json`. A fila preserva o texto por ocorrência, identifica a expansão acima de 1,6 para referências técnicas com pelo menos 12 caracteres, estima largura em caracteres e inclui CPS somente com duração válida. O adaptador de Ar tonelico também verifica bytes. Uma lista vazia pode refletir falta de medições. Confira `missing_or_stale` e `cps_measured`. Após concluir a tradução, confronte os alertas com a tela e o áudio, examine primeiro soluções técnicas sem perda de conteúdo e discuta qualquer corte com o usuário. Nunca aplique cortes automaticamente.
