"""Leitura da cena, passagem de contexto e preservação da primeira redação."""
from __future__ import annotations

import unicodedata

from catalogo import digest, pack, require
from validador_editorial import remover_controles_para_lint


def filled(value):
    return isinstance(value, str) and bool(value.strip())


def speaker(item):
    return item.get("speaker") or "(sem identificação)"


def brief_template(dossier):
    entries = dossier["block_entries"]
    result = {"scene_id": dossier["scene_id"], "scene_version": dossier["scene_version"],
              "axis": dossier["context_spec"]["integral"], "scene_type": "regular", "author": "",
              "ja_en_divergence_watch": [], "no_divergence_reason": "",
              "units": [{"ids": [e["id"] for e in entries], "reading": ""}]}
    if result["axis"] == "ui":
        return dict(result, purpose="")
    cast = dict.fromkeys(speaker(e) for e in entries)
    return dict(result, physical_setting_and_action="", continuity_note="",
                turning_point={"line_id": None, "description": ""},
                interlocution_map=[{"speaker": s, "direct_addressee": "", "gender_and_number": ""} for s in cast],
                character_arcs={s: {"entry_state": "", "exit_state": "", "knowledge": "", "voice": ""}
                                for s in cast},
                register_and_intensity_profile={"dominant_register": "", "emotional_temperature": "",
                                                "anti_ennoblement_guardrails": ""})


def validate_reading(brief, dossier):
    axis = dossier["context_spec"]["integral"]
    require(brief.get("axis") == axis, "Eixo divergente do dossiê integral.")
    require(filled(brief.get("author")), "Identifique o autor desta redação.")
    entries = dossier["block_entries"]
    units = brief.get("units")
    require(isinstance(units, list) and units, "Divida a cena em unidades de sentido.")
    keys = []
    for unit in units:
        require(isinstance(unit, dict) and isinstance(unit.get("ids"), list) and unit["ids"]
                and filled(unit.get("reading")), "Registre chaves e leitura de cada unidade.")
        keys.extend(unit["ids"])
    require(pack(keys) == pack([e["id"] for e in entries]),
            "As unidades devem cobrir a cena inteira em ordem, inclusive reações, variantes e linhas excluídas.")
    require(brief["ja_en_divergence_watch"] or filled(brief.get("no_divergence_reason")),
            "Justifique a ausência de divergências relevantes entre as fontes.")
    if axis == "ui":
        return
    require(filled(brief.get("continuity_note")), "Descreva a continuidade, a abertura ou a lacuna de contexto.")
    arcs = brief["character_arcs"]
    interlocutors = {i["speaker"] for i in brief["interlocution_map"]}
    cast = {speaker(e) for e in entries}
    for name in cast:
        require(name in interlocutors and name in arcs, f"Falta interlocução ou arco de {name}.")
        arc = arcs[name]
        require(filled(arc.get("incidental_reason")) or
                all(filled(arc.get(k)) for k in ("entry_state", "exit_state", "knowledge", "voice")),
                f"Registre arco, conhecimento e voz de {name}, ou justifique a participação incidental.")


def continuity(cat, scene, context, entries):
    """Reconstitua exemplos exclusivamente do percurso indicado, nunca por ordem de gravação."""
    spec = context.get("continuity")
    require(isinstance(spec, dict) and filled(context.get("evidence")), "Confirme o vínculo narrativo com evidência.")
    previous = spec.get("previous_scene")
    require(filled(previous) and previous != scene and spec.get("next_scene") == scene,
            "Confirme origem e destino da passagem.")
    require(filled(spec.get("synopsis")) and isinstance(spec.get("threads"), list)
            and all(filled(s) for s in spec["threads"]), "Descreva a sinopse e os fios narrativos em aberto.")
    refs = context.get("lead_in")
    require(isinstance(refs, list) and refs and len({pack(k) for k in refs}) == len(refs)
            and pack(spec.get("last_id")) == pack(refs[-1]), "Confirme a última chave e a ordem de entrada.")
    history = cat.read_history(previous)
    targets = {pack(i["id"]) for i in entries}
    tail = []
    for key in refs:
        row = cat.linked(key, previous)
        require(pack(key) == pack(cat.ref(row)) and pack(key) not in targets, "Referência de voz fora do percurso.")
        if not cat.eligible(row):
            continue
        h = history.get(pack(key))
        if h:
            require(h["source_hash"] == cat.source_hash(row) and h["native_after"] == digest(cat.native_state(row)),
                    f"Tradução de referência desatualizada em {key}.")
            if h["status"] not in ("proposed", "approved", "verified_lqa", "kept"):
                continue
            text = h["text"]
        else:
            text = cat.value(row, "approved") if cat.approved(row) else None
        if filled(text):
            approved = cat.approved(row) and cat.value(row, "approved") == text
            voice = cat.value(row, "speaker")
            tail.append({"id": key, "speaker": str(voice) if voice is not None else "", "text": text,
                         "status": "approved" if approved else "proposed"})
    cards = spec.get("voices")
    require(isinstance(cards, dict), "Informe fichas de voz da passagem.")
    for name, card in cards.items():
        require(isinstance(card, dict) and all(filled(card.get(k)) for k in ("state", "knowledge", "voice", "address")),
                f"Ficha de voz incompleta de {name}.")
    for name in {speaker(e) for e in entries}:
        require(name in cards, f"Falta ficha de voz ou indicação de estreia de {name}.")
    return {"rolling_translated_tail": tail[-10:], "last_scene_handoff": spec}


def seal(brief, batch, dossier):
    require(dossier.get("context_spec", {}).get("integral") and "first_pass" not in brief,
            "Use o brief original de uma cena integral.")
    require(batch.get("scene_id") == dossier["scene_id"] and batch.get("scene_version") == dossier["scene_version"]
            and filled(batch.get("batch_id")), "Lote de outra cena, versão ou sem identificador.")
    live = {pack(i["id"]): i["expected"] for i in dossier["block_entries"] if i["eligible"]}
    require(isinstance(batch.get("decisions"), list) and batch["decisions"], "Faltam decisões da primeira redação.")
    texts = {}
    for item in batch["decisions"]:
        require(isinstance(item, dict), "Decisão inválida.")
        key = pack(item.get("id"))
        require(key in live and key not in texts and item.get("expected") == live[key],
                f"Chave inválida, repetida ou desatualizada na primeira redação {key}.")
        text = item.get("text")
        require(filled(text) or (item.get("action") == "pending_source" and not text),
                f"Preserve o texto integral de {key}, inclusive em keep e pendências visuais.")
        texts[key] = {"text": text, "expected": live[key]}
    data = {"batch_id": batch["batch_id"], "texts": texts}
    return dict(brief, first_pass=data, first_pass_hash=digest([brief, data]))


def baseline(brief, batch):
    data = brief.get("first_pass")
    original = {k: v for k, v in brief.items() if k not in ("first_pass", "first_pass_hash")}
    require(isinstance(data, dict) and data.get("batch_id") == batch["batch_id"]
            and brief.get("first_pass_hash") == digest([original, data]),
            "Primeira redação ausente ou alterada. Use o brief preservado por seal.")
    require(set(data["texts"]) == {pack(i["id"]) for i in batch["decisions"]},
            "A revisão deve preservar todas as ocorrências da primeira redação.")
    return data["texts"]


def preserve(cat, row, history, decision, first, mode):
    """Compare somente versões PT-BR. A contagem não demonstra equivalência semântica."""
    rules = cat.profile.get("validation", {})

    def measure(text):
        for token in sorted(rules.get("literal_controls", []), key=len, reverse=True):
            text = text.replace(token, "")
        plain = remover_controles_para_lint(text, rules.get("bracket_tags", "all"))
        return len(" ".join(unicodedata.normalize("NFC", plain).split()))

    candidates = [first["text"]]
    if cat.approved(row) or mode == "review":
        candidates.append(cat.value(row, "approved"))
    if mode == "review":
        candidates.append(cat.value(row, "draft"))
    if history:
        candidates.append(history["text"])
    if decision["status"] == "pending_source":
        return
    require(filled(decision["text"]), f"Preserve o texto de {cat.ref(row)} na pendência.")
    length = measure(decision["text"])
    require(all(length >= measure(t) for t in candidates if filled(t)),
            f"Redução em {cat.ref(row)}. Preserve a versão integral e discuta qualquer corte após a tradução.")
