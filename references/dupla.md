# GPT + Gemini sob demanda

O modo solo não consulta o Antigravity, nem mesmo para verificar a cota. Use esta extensão apenas quando o usuário pedir GPT + Gemini para o escopo atual e autorizar o envio daquele material ao Google. Um pedido genérico de revisão paralela usa os papéis GPT normais. Não herde o modo de outra sessão, de arquivos da cena ou de uma resposta em cache.

## Preparação

1. Faça a leitura integral e valide o brief como de costume. Separe unidades dramáticas com até 50 falas traduzíveis. Use o dossiê de `prepare` com `block_entries`. A cena, a versão, o idioma primário e os IDs vêm dele. Para uma revisão de PT existente, a segunda leitura externa continua sendo independente, sem receber o português.
2. Prepare um JSON local de regras. Use termos validados, gênero e grafia da obra, contexto breve sem spoilers ou proposta de tradução. Inclua complementos recorrentes e alertas justificados pela fonte. Não transforme escolhas desta cena em regras de outras obras.
3. Autor GPT e Gemini trabalham em paralelo. Entregue ao autor o brief, a fonte e as mesmas regras. Preserve a primeira redação GPT antes de abrir o parecer Gemini. O Codex inicia o processo externo em paralelo ao autor. O script sozinho não cria agentes.

Exemplo de regras no B46 de XC2.

```json
{
  "context": "Torigo. Rex observa o recrutamento de Drivers. O irmão quer dar uma vida boa aos menores. Pyra compartilhou parte da vida dela com Rex. Distinguir qualificação e aptidão. Não inferir direção do sangue ou motivo da hesitação.",
  "terms": {
    "ブレイド": {
      "pt": "Blade",
      "gender": "f"
    },
    "ドライバー": {
      "pt": "Driver"
    },
    "コアクリスタル": {
      "pt": "Cristal de Núcleo"
    },
    "負荷": {
      "pt": "carga",
      "avoid": [
        "sobrecarga"
      ]
    },
    "血": {
      "pt": "sangue",
      "avoid": [
        "pra todo lado"
      ]
    },
    "天の聖杯": {
      "pt": "Santo Graal Celeste"
    },
    "ホムラ": {
      "pt": "Pyra"
    },
    "シン": {
      "pt": "Jin"
    },
    "メツ": {
      "pt": "Malos"
    },
    "武器": {
      "pt": "arma"
    }
  }
}
```

Em `terms`, a chave é um trecho da fonte primária. Só formas e gêneros de termos presentes seguem ao Gemini. O campo `avoid` é um alerta local, sem substituição automática. As heurísticas de artigo, termo e gênero podem gerar falsos positivos ou deixar passar flexões. Verifique capitalização, concordância, vozes, referentes e ambiguidades no texto. Em 0390, conferir quem recebeu parte da vida de quem. Em 0420, preservar o limite do que contaram a Nia.

Use `ids` para selecionar IDs completos e elegíveis na ordem do dossiê e `literal_ids` para fixar ocorrências inteiras, ambos como listas dos valores de `id` originais. O marcador inicial `[ML:undisp ]` no runtime fixa a ocorrência inteira automaticamente. A visibilidade da fonte japonesa não prevalece sobre o runtime. Em marcação mista, separe a análise técnica. Não esconda uma fala visível para contornar uma falha. Confirme os formatos específicos de cada jogo com o projeto.

## Execução pelo coordenador

A partir da raiz da skill, aponte os caminhos para a pasta de trabalho do projeto. Use uma pasta de saída nova e exclusiva por pacote, fora do Git. Este exemplo usa o PowerShell.

```powershell
$dados = @('--dossier','C:\Projeto\B46\fontes.json','--rules','C:\Projeto\B46\regras.json','--out','C:\Projeto\B46\dupla')
python -B scripts/dupla.py @dados
python -B scripts/dupla.py @dados --send
python -B scripts/dupla.py @dados --batch C:\Projeto\B46\lote_gpt.json
```

- Primeiro confira `pedido.json` localmente. O pedido contém texto primário visível, interlocutores, controles, termos relevantes e contexto. Não inclua credenciais ou material alheio. O CLI recebe texto na linha de comando, pode manter histórico e carregar personalizações globais. A pasta temporária vazia reduz o contexto do projeto, sem garantir isolamento total.
- Só execute `--send` com a conta pessoal já autenticada em `agy`, sem chave própria, projeto faturado ou créditos extras. O adaptador verifica sinais locais de cobrança e a cota do CLI. Isso não é auditoria de faturamento. Se o estado da conta for incerto ou incompatível, não envie. Sem login, cota, permissão ou resposta válida, registre o parecer pendente e preserve o trabalho GPT. Não substitua por uma API nem declare revisão dupla concluída.
- O registro `tentativa.lock` evita repetição do envio em caso de erro ou concorrência. `resposta.json` preserva o retorno e o uso de tokens. Reutilize a mesma pasta para o mesmo pacote. Uma falha exige diagnóstico antes de outra tentativa em pasta nova. Não apague o registro para repetir automaticamente. Ao mudar fonte, modelo, termos ou seleção prepare outro pacote.
- A saída `gemini.json` é consultiva. Para comparar localmente, use um lote GPT com `scene_id`, `scene_version` e `decisions` na ordem da seleção, com `id` e `text` integrais. Em lotes com ações sem texto, monte uma cópia de leitura com o texto efetivo. `comparacao.json` registra os dois lados, avisos, diferenças e índices de literais restaurados na cópia GPT. O script jamais altera o lote GPT. Transfira os literais corretos ao candidato antes do selo e confira novamente no lote final.
- Compare todas as falas com o original. Registre decisões e motivos por ID para as divergências, sem votação. Uma coincidência não prova fidelidade. Preserve a redação completa. Não envie outro pedido para arbitrar diferenças por padrão. Registre o modelo, a chave, a cobertura e os tokens uma vez por chamada, mesmo com várias leituras do cache.
- Mantenha a leitura oral cega, a cruzada, os contratos de fidelidade, a auditoria MQM independente e as validações do jogo. O parecer auxiliar não substitui nenhuma dessas etapas. Somente o coordenador executa o fluxo de propostas e aprovações autorizado. Nunca passe as respostas do provedor diretamente a `apply`.
