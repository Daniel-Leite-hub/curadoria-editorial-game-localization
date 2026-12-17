"use strict";

// SCN_01_EMBOSCADA in demo/catalogo_demo.sqlite and demo/sublote_aprovado_demo.json.
const lines = [
  {
    "id": 101,
    "speaker": "Mensageiro",
    "ja": "昨日、密書を見たんです！裏切り者は宰相――",
    "en": "I saw the letters yesterday! The one who betrayed us is the chancellor—",
    "draft": "Eu vi as cartas ontem! Aquele que nos traiu foi o chanceler—",
    "text": "Eu vi as cartas ontem! Quem nos traiu foi o chanceler—",
    "why": [
      "O mensageiro é interrompido assim que revela o traidor. “Quem” encurta a frase e mantém “chanceler” no instante do corte.",
      "The messenger gets cut off as he names the traitor. “Quem” shortens the sentence while keeping “chanceler” at the cutoff."
    ]
  },
  {
    "id": 102,
    "speaker": "Guarda",
    "ja": "はい。",
    "en": "Why, certainly!",
    "draft": "Certamente!",
    "text": "Sim!",
    "why": [
      "Em plena emboscada, o guarda responde com um breve はい。 Seguir o inglês daria à fala um tom cerimonioso.",
      "The guard’s はい。 is a clipped reply in the middle of an ambush. Following the English would make it sound too formal."
    ]
  },
  {
    "id": 103,
    "speaker": "Aldric",
    "ja": "ブラム、<color=red>暁の剣</color>を抜け！気を集中しろ！",
    "en": "Bram, draw the <color=red>Sword of Dawn</color>! Focus your spirit!",
    "draft": "Bram, pegue a <color=red>Espada da Manhã</color>! Foque seu espírito!",
    "text": "Bram, saque a <color=red>Espada da Aurora</color>! Concentre o Ki!",
    "why": [
      "“Espada da Aurora” e “Ki” seguem o glossário. A cor se aplica ao nome completo, com as duas marcas na ordem original.",
      "“Espada da Aurora” and “Ki” match the glossary. Both color tags stay in order around the full name."
    ]
  },
  {
    "id": 104,
    "speaker": "Bram",
    "ja": "気持ちは分かりますが、今は{weapon}を構えてください。",
    "en": "I understand how you feel, but please ready your {weapon} for now.",
    "draft": "Eu entendo seu sentimento, mas equipe seu {weapon}.",
    "text": "Eu entendo como se sente, mas empunhe {weapon} agora, por favor.",
    "why": [
      "O possessivo “seu” falha se o jogo inserir “espada”. A proposta funciona também com “escudo”. Aqui, 気 faz parte de 気持ち (sentimento) e não pede o termo “Ki”.",
      "“Seu” agrees with “escudo” but clashes with “espada”. Removing it works for both. Here 気 belongs to 気持ち (feeling), so the glossary term “Ki” does not apply."
    ]
  },
  {
    "id": 105,
    "speaker": "Aldric",
    "ja": "どうか、無茶はしないでください。必ず迎えに行く。",
    "en": "Please, don't do anything reckless. I promise I'll come for you.",
    "draft": "Por favor, não faça loucuras. Eu vou voltar por você.",
    "text": "Por favor, não cometa nenhuma imprudência. Eu vou te buscar, custe o que custar.",
    "why": [
      "Aldric mantém o tratamento cortês. A promessa repete a formulação do glossário para que o jogador reconheça a frase quando ela voltar.",
      "Aldric keeps his polite tone. The promise uses the wording from the glossary so players can recognize it when it returns."
    ]
  },
  {
    "id": 106,
    "speaker": "Guarda",
    "ja": "来てくれてよかった。",
    "en": "I'm glad you're here.",
    "draft": "Fico feliz que você tenha vindo.",
    "text": "Que bom que você veio.",
    "why": [
      "A frase evita marcar gênero. Ainda é preciso conferir se há alguma pista visual sobre o guarda na cena. A dúvida segue para a fila de LQA.",
      "The line avoids gendered wording. The reviewer still needs to check the scene for visual clues about the guard. The question goes to the in-game LQA queue."
    ]
  }
];

const $ = id => document.getElementById(id);
const url = new URL(location.href);
let english = url.searchParams.get("lang") === "en";
const t = (pt, en) => english ? en : pt;
const translated = [...document.querySelectorAll("[data-en]")].map(el => [el, el.textContent]);
let current = 0;

function showLine(index) {
  current = (index + lines.length) % lines.length;
  const row = lines[current];
  const name = { Mensageiro: "Messenger", Guarda: "Guard" }[row.speaker] || row.speaker;
  $("speaker").textContent = t(row.speaker, name);
  $("number").textContent = "0" + (current + 1) + " / 06";
  // Keep the literal tags visible for comparison. Only the dialogue box simulates rendering.
  const [before, item, after] = row.text.split(/<color=red>|<\/color>/);
  $("line").textContent = before;
  if (item) {
    const span = document.createElement("span");
    span.id = "itemName";
    span.textContent = item;
    $("line").append(span, after);
  }
  $("cmpJa").textContent = row.ja;
  $("cmpEn").textContent = row.en;
  $("cmpBad").textContent = row.draft;
  $("cmpGood").textContent = row.text;
  $("reason").textContent = t(...row.why);
  $("cmpStatus").textContent = row.id === 106 ? t("Pendente no jogo", "Pending in-game check") : t("Proposta · PT-BR", "Proposal · PT-BR");
  [...$("cmpTabs").children].forEach((button, i) => {
    button.setAttribute("aria-pressed", i === current);
  });
}

lines.forEach(({ id }, index) => {
  const button = document.createElement("button");
  button.textContent = id;
  button.onclick = () => showLine(index);
  $("cmpTabs").append(button);
});
$("prev").onclick = () => showLine(current - 1);
$("next").onclick = () => showLine(current + 1);

// Mirror the sequential review in demo/run_review.py. Only a coordinator save
// advances the block. A retry reads the last receipt without adding decisions.
const blocks = [
  { id: "B01", range: "101–103", author: "Ana", reviewer: "Beto" },
  { id: "B02", range: "104–106", author: "Beto", reviewer: "Ana" }
];
const reviewers = [...document.querySelectorAll("[data-author]")];
let saved = 0;
let sealed = false;
let oral = false;
let sourcesRead = false;
let reviewed = false;
let audited = false;
let eventName = "";

function showRound() {
  const block = blocks[saved];
  const last = blocks[saved - 1];
  const messages = {
    seal: t("Redação preservada. O leitor recebe só o diálogo em português.", "Draft preserved. The reader gets only the Portuguese dialogue."),
    oral: t("Leitura registrada para esta versão. Escolha outro autor para a revisão cruzada.", "Reading recorded for this revision. Choose a different author for peer review."),
    reading: t("Leitura registrada. Agora compare a interrupção com o PT-BR.", "Reading recorded. Now compare the interruption with the Portuguese line."),
    self: t("Autorrevisão recusada. Escolha o outro autor.", "Self-review rejected. Choose the other author."),
    reviewed: t("O parecer cobre as três falas. O agente principal já pode gravar.", "The review covers all three lines. The lead agent can now save."),
    saved: t("B01 gravado e conferido. Beto recebe o contexto atualizado.", "B01 saved and verified. Beto gets the updated scene context."),
    blocked: t("B02 gravado. Toda cena do protocolo 7.4 exige auditoria independente.", "B02 saved. Every scene under protocol 7.4 needs an independent audit."),
    replay: t("Recibo recuperado. Nenhuma decisão duplicada.", "Receipt retrieved. No duplicate decisions."),
    audited: t("Auditoria simulada concluída. As seis decisões estão cobertas. A fala 106 continua na fila de LQA.", "Simulated audit complete. All six lines have decisions. Line 106 remains in the in-game LQA queue.")
  };
  [...$("steps").children].forEach((step, i) => {
    step.classList.toggle("done", i < saved || audited);
    if (i === saved && !audited) step.setAttribute("aria-current", "step");
    else step.removeAttribute("aria-current");
  });

  const sample = $("sample");
  sample.hidden = Boolean(block) ? !sealed || oral : audited;
  sample.textContent = "";
  if (block) {
    $("task").textContent = block.id + " · " + t("Autoria de ", "Written by ") + block.author;
    $("context").textContent = reviewed
      ? block.reviewer + t(" revisou as falas ", " reviewed lines ") + block.range + "."
      : t("Quem deve revisar as falas ", "Who should review lines ") + block.range + "?";
    if (!sealed) {
      $("context").textContent = t("Leitura da cena validada. Guarde a primeira redação completa das falas ", "Scene reading validated. Preserve the full first draft of lines ") + block.range + ".";
    } else if (!oral) {
      $("context").textContent = saved
        ? t("Leia em voz alta. O tom passa da ordem ao alívio?", "Read aloud. Does the tone shift from an order to relief?")
        : t("Leia em voz alta. O nome do traidor chega no último fôlego?", "Read aloud. Does the traitor’s name come at the last possible moment?");
      sample.lang = "pt-BR";
      sample.textContent = lines.slice(3 * saved, 3 * saved + 3).map(row => row.text.replace(/<\/?color[^>]*>/g, "")).join("\n");
    }
    $("save").textContent = t("Gravar ", "Save ") + block.id + t(" como principal", " as lead");
  } else {
    $("task").textContent = audited ? t("Decisões completas", "Decisions complete") : t("Fechamento pendente", "Closure pending");
    $("context").textContent = audited
      ? t("A cobertura das decisões não concede aprovações. A fala 106 depende da conferência visual do guarda no jogo.", "Decision coverage does not grant approval. Line 106 needs a visual check of the guard in the game.")
      : sourcesRead
        ? t("MQM · 2/2. Compare as seis propostas com as fontes. Na fala 101, confira se o cargo continua no fim.", "MQM · 2/2. Compare all six proposals to the sources. In line 101, check whether the title still comes last.")
        : t("MQM · 1/2. O auditor independente lê as seis fontes primeiro. Observe onde a fala 101 é interrompida.", "MQM · 1/2. The independent auditor reads all six source lines first. Notice where line 101 cuts off.");
    if (!audited) {
      sample.removeAttribute("lang");
      const row = lines[0];
      const samples = [["ja", row.ja], ["en", row.en]];
      if (sourcesRead) samples.push(["pt-BR", row.text]);
      for (const [lang, text] of samples) {
        const line = document.createElement("span");
        line.lang = lang;
        line.textContent = text;
        if (sample.childNodes.length) sample.append("\n");
        sample.append(line);
      }
    }
  }

  $("seal").hidden = !block || sealed;
  $("oral").hidden = !block || !sealed || oral;
  $("reading").hidden = Boolean(block) || sourcesRead;
  reviewers.forEach(btn => btn.hidden = !block || !oral || reviewed);
  $("save").hidden = !block || !reviewed;
  $("audit").hidden = Boolean(block) || !sourcesRead || audited;
  $("replay").hidden = !last;
  $("feedback").textContent = messages[eventName] || "";
  $("feedback").classList.toggle("error", eventName === "self" || eventName === "blocked");
  $("receipts").replaceChildren();
  blocks.forEach(({ id, author, reviewer }, i) => {
    const p = document.createElement("p");
    const detail = i < saved ? author + " → " + reviewer + t(" · 3 decisões", " · 3 decisions")
      : i > saved ? t("Aguarda B01", "Waiting for B01")
      : reviewed ? t("Revisão cruzada concluída", "Peer review complete")
      : oral ? t("Leitura oral registrada", "Read-aloud review recorded")
      : sealed ? t("Redação preservada", "Draft preserved") : t("Aguarda redação", "Awaiting draft");
    p.textContent = id + " · " + detail;
    $("receipts").append(p);
  });
  if (!block) {
    const p = document.createElement("p");
    p.textContent = audited ? t("MQM · 6 de 6 falas auditadas", "MQM · 6 of 6 lines audited")
      : sourcesRead ? t("MQM · Fontes lidas", "MQM · Sources read") : t("MQM · Aguarda leitura", "MQM · Awaiting reading");
    $("receipts").append(p);
  }
  const pending = saved === 2 ? 1 : 0;
  $("counts").textContent = (3 * saved - pending) + t(" propostas · ", " proposals · ") +
    pending + t(pending ? " pendência" : " pendências", " pending") + t(" · 0 aprovações", " · 0 approvals");
}

function advance(event) {
  eventName = event;
  showRound();
  const next = $("choices").querySelector("button:not([hidden])");
  (next || $("reset")).focus({ preventScroll: true });
}
$("seal").onclick = () => {
  if (saved === blocks.length || sealed) return;
  sealed = true;
  advance("seal");
};
$("oral").onclick = () => {
  if (!sealed || oral) return;
  oral = true;
  advance("oral");
};
$("reading").onclick = () => {
  if (saved !== blocks.length || sourcesRead) return;
  sourcesRead = true;
  advance("reading");
};
reviewers.forEach(button => {
  button.onclick = () => {
    if (!oral || reviewed || !blocks[saved]) return;
    reviewed = button.dataset.author === blocks[saved].reviewer;
    if (reviewed) advance("reviewed");
    else {
      eventName = "self";
      showRound();
    }
  };
});
$("save").onclick = () => {
  if (!reviewed || saved === blocks.length) return;
  saved++;
  sealed = oral = reviewed = false;
  advance(saved === 1 ? "saved" : "blocked");
};
$("replay").onclick = () => {
  eventName = "replay";
  showRound();
};
$("audit").onclick = () => {
  if (saved !== blocks.length || !sourcesRead || audited) return;
  audited = true;
  advance("audited");
};
$("reset").onclick = () => {
  saved = 0;
  sealed = oral = reviewed = sourcesRead = audited = false;
  advance("");
};

// This browser exercise combines token examples. It does not run the Python CLI.
const input = $("qaInput");
const bad = "*suspiro* Bram, saque a Espada da Aurora e empunhe seu {weapon} @iagora!";
const good = "Bram, saque a <color=red>Espada da Aurora</color> e empunhe {weapon} @iagora@/i!";
const determiner = /(?:^|[^\p{L}])(?:[oa]s?|um[a]?s?|seu[s]?|sua[s]?|meu[s]?|minha[s]?|teu[s]?|tua[s]?|noss[oa]s?|[dn][oa]s?|aos?|às?|pel[oa]s?|est[ae]s?|ess[ae]s?|aquel[ae]s?)\s+\{weapon\}/iu;

function validate() {
  const text = input.value;
  const tokens = text.match(/<[^>]*>|\{[^}]*\}|@\/?i/g) || [];
  const checks = [
    [tokens.filter(x => x[0] === "<").join("") === "<color=red></color>",
      t("Um par de marcas de cor em ordem.", "One pair of color tags in order.")],
    [tokens.filter(x => x[0] === "{").join("") === "{weapon}" && !determiner.test(text),
      t("Uma variável {weapon}, sem artigo ou possessivo antes.", "One {weapon} token without a preceding article or possessive.")],
    [!/\*[^*\n]+\*/.test(text), t("Sem rubricas entre asteriscos.", "No stage directions between asterisks.")],
    [text.includes("<color=red>Espada da Aurora</color>"),
      t("Nome do glossário dentro das marcas de cor.", "Glossary name inside the color tags.")],
    [tokens.filter(x => x[0] === "@").join("") === "@i@/i" && /@i[^@]*[^\s@][^@]*@\/i/.test(text)
      && tokens.slice(-2).join("") === "@i@/i",
      t("Trecho em itálico após os outros comandos.", "Italic text after the other controls.")]
  ];
  const count = checks.filter(check => check[0]).length;
  $("qaBadge").textContent = count + "/5 · " + (count === 5 ? t("Validação técnica concluída", "Technical checks passed") : t("Revisar proposta", "Check the proposal"));
  $("qaChecks").replaceChildren(...checks.map(([ok, message]) => {
    const li = document.createElement("li");
    const symbol = document.createElement("strong");
    symbol.className = ok ? "ok" : "error";
    symbol.textContent = ok ? "✓" : "✕";
    symbol.setAttribute("aria-label", ok ? t("Certo", "Pass") : t("Erro", "Fail"));
    li.append(symbol, message);
    return li;
  }));
  $("presetBadBtn").setAttribute("aria-pressed", text === bad);
  $("presetGoodBtn").setAttribute("aria-pressed", text === good);
}
function setCandidate(text) {
  input.value = text;
  validate();
}
$("presetBadBtn").onclick = () => setCandidate(bad);
$("presetGoodBtn").onclick = () => setCandidate(good);
input.oninput = validate;
document.querySelectorAll("[data-fault]").forEach(button => {
  button.onclick = () => {
    const text = input.value;
    const faults = {
      stage: text.includes("*suspiro*") ? text : "*suspiro* " + text,
      gender: text.replace(/(?:seu\s+)?\{weapon\}/, "seu {weapon}"),
      tags: text.replace(/<\/?color(?:=[^>]+)?>/g, ""),
      italic: text.replace("@/i", "")
    };
    setCandidate(faults[button.dataset.fault]);
  };
});

const stages = [
  [
    "Fontes e escopo",
    "Sources and scope",
    "O perfil separa idioma principal, apoio e comandos do motor. A chave combina cena e ID da fala. Faça a cópia pela API do SQLite para incluir as transações confirmadas no WAL.",
    "The profile separates meaning, supporting language and engine controls. Use scene and line ID together. A SQLite backup includes committed transactions in the write-ahead log.",
    "backup · status"
  ],
  [
    "Leitura da cena",
    "Read the scene",
    "O modo direto oculta rascunhos. A revisão mostra o PT-BR e a decisão anterior. Registre quem fala, a virada e os termos recorrentes.",
    "Direct mode hides drafts. Review mode adds the current translation and prior decision. Record speakers, the turning point and recurring terms.",
    "prepare --integral · validate-brief"
  ],
  [
    "Autoria por bloco",
    "Assign authors",
    "Em dois ou mais blocos, atribua um subagente distinto a cada um. Na sequência narrativa, grave e confira o anterior antes de atualizar o contexto para a próxima tradução.",
    "Assign a distinct subagent to each block in a multi-block request. For a continuous story, save and check the previous block before preparing fresh context for the next author.",
    "sequential · --block"
  ],
  [
    "Leitura oral e revisão cruzada",
    "Read-aloud and peer review",
    "Preserve o texto completo. Um leitor confere o PT-BR antes de outro autor comparar cada fala com as fontes. Repita os pareceres após editar.",
    "Preserve the full draft. A reader checks the Portuguese before another author compares each line to its sources. Repeat both reviews after edits.",
    "seal · oral-input · record-review · review-block · check-blocks"
  ],
  [
    "Validação técnica",
    "Technical checks",
    "Confira comandos literais, variáveis, glifos e velocidade de leitura. O relatório destaca repetições, compressão e expansão para análise editorial.",
    "Check literal controls, variables, glyphs and reading speed. The report flags repetition, compression and expansion for editorial review.",
    "validation.literal_controls · process · export-fit"
  ],
  [
    "Gravação e retomada",
    "Save and retry",
    "Só o agente principal grava. Uma proposta mantém o texto aprovado disponível para exportação. Repetir o mesmo lote recupera o recibo original.",
    "Only the lead agent writes. A proposal keeps the approved text available for export. Replaying a batch retrieves the original receipt.",
    "apply-blocks · status"
  ],
  [
    "Auditoria MQM",
    "Independent MQM audit",
    "Cada cena no protocolo 7.4 exige um auditor independente. Ele registra sua leitura das fontes antes de ver a tradução. Depois verifica omissões, acréscimos e intenção por fala.",
    "Every scene under protocol 7.4 requires an independent auditor. They record a reading of the sources before seeing the translation, then check each line for omissions, additions and changes of intent.",
    "mqm-input --sources-only · mqm-input --reading · mqm-report --record"
  ],
  [
    "Cobertura e aprovação",
    "Coverage and approval",
    "Exporte as dúvidas visuais para conferência no jogo. Verifique decisões e aprovações separadamente. Aprovar exige autorização, a ação approve e a opção --approve.",
    "Export visual questions for in-game verification. Check decisions and approvals separately. Approval requires authorization, the approve action and --approve.",
    "export-lqa · close --level decisions · close --level approved"
  ]
];

function localize() {
  document.documentElement.lang = t("pt-BR", "en");
  document.title = t("Curadoria editorial de jogos em PT-BR", "Game localization into Brazilian Portuguese") + " · v7.5.0";
  document.querySelector('meta[name="description"]').content = t(
    "Experimente a curadoria de seis falas em PT-BR com revisão cruzada, controle de variáveis e auditoria MQM. Skill para Codex v7.5.0 com 149 testes.",
    "Review six lines of Brazilian Portuguese dialogue, check variables and run a simulated MQM audit. Codex skill v7.5.0 with 149 tests.");
  translated.forEach(([el, pt]) => el.textContent = t(pt, el.dataset.en));
  $("langToggle").textContent = t("EN", "PT-BR");
  $("langToggle").lang = t("en", "pt-BR");
  $("langToggle").setAttribute("aria-label", t("Switch to English", "Mudar para português"));
  $("prev").setAttribute("aria-label", t("Fala anterior", "Previous line"));
  $("next").setAttribute("aria-label", t("Próxima fala", "Next line"));
  $("guide").href = "https://github.com/Daniel-Leite-hub/curadoria-editorial-game-localization" + t("#instalar-no-codex", "/blob/main/README.en.md#install-in-codex");
  stages.forEach(([pt, en, notePt, noteEn, command], index) => {
    let panel = $("pipeGrid").children[index];
    if (!panel) {
      panel = document.createElement("details");
      panel.append(document.createElement("summary"), document.createElement("p"), document.createElement("code"));
      $("pipeGrid").append(panel);
    }
    panel.querySelector("summary").textContent = "0" + (index + 1) + " · " + t(pt, en);
    panel.querySelector("p").textContent = t(notePt, noteEn);
    panel.querySelector("code").textContent = command;
  });
  showLine(current);
  showRound();
  validate();
}

$("langToggle").onclick = () => {
  english = !english;
  const currentURL = new URL(location.href);
  if (english) currentURL.searchParams.set("lang", "en");
  else currentURL.searchParams.delete("lang");
  if (location.protocol !== "file:") history.replaceState(null, "", currentURL);
  localize();
};
input.value = bad;
localize();
