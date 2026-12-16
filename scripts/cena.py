"""Dossiês reconstruíveis e critérios editoriais aplicados às fontes do projeto."""
from __future__ import annotations

import copy
import json
import math
import re

from qualidade import continuity, validate_reading
import revisao
from catalogo import digest, pack, require, table_exists
from gerenciador_spotlight import (DEFAULT_MASTER_GLOSSARY, handoff_valido, anotar_pins_por_linha,
                              detectar_conflitos_canonicos, extrair_exemplos_de_voz,
                              extrair_spotlight_do_glossario, merge_profundo, validar_scene_brief)
from validador_editorial import (ValidationConfig, auditar_dossie_terminologia, auditar_estilo_editorial,
                                 extrair_politicas_dossie, validar_hard_gate)


def memory(cat):
    if table_exists(cat.conn, "ce_memory"):
        row = cat.conn.execute("SELECT data FROM ce_memory WHERE project=?", (cat.project,)).fetchone()
        if row:
            return json.loads(row[0])
    result = copy.deepcopy(DEFAULT_MASTER_GLOSSARY)
    result["metadata"]["dyad_languages"] = cat.profile["languages"]
    result["metadata"]["triad_languages"] = {}
    result["global_core"]["project_name"] = cat.project
    result["global_core"].pop("curator_target_model", None)
    result["global_core"]["macro_policies"] = ["Preservar registro, intensidade e ambiguidades da fonte editorial do perfil."]
    return result


def merge_memory(old, delta, allow_canon):
    allowed = {"terms", "characters", "leitmotivs", "story_state", "global_core",
               "last_scene_handoff", "canon_change_reason"}
    require(isinstance(delta, dict) and not (set(delta) - allowed), "Seção inválida no delta de glossário.")
    result = copy.deepcopy(old)
    sections = {k: delta.get(k, {}) for k in ("terms", "characters", "leitmotivs")}
    for k, values in sections.items():
        require(isinstance(values, dict) and all(isinstance(v, dict) for v in values.values()),
                f"Seção inválida: {k}.")
    conflicts = detectar_conflitos_canonicos(old, sections)
    if conflicts:
        reason = delta.get("canon_change_reason")
        require(allow_canon and isinstance(reason, str) and reason.strip(),
                "Mudança canônica requer autorização --accept-canon-change e justificativa.")
        result["metadata"].setdefault("canon_change_log", []).extend(
            {**c, "reason": delta["canon_change_reason"]} for c in conflicts)
    for section in ("terms", "characters", "leitmotivs", "global_core", "story_state"):
        if section in delta:
            require(isinstance(delta[section], dict), f"Seção inválida: {section}.")
            merge_profundo(result.setdefault(section, {}), delta[section])
    if "last_scene_handoff" in delta:
        handoff = delta["last_scene_handoff"]
        require(handoff_valido(handoff), "Handoff incompleto.")
        if result.get("last_scene_handoff", {}).get("last_scene_id"):
            result["metadata"].setdefault("handoff_history", []).append(result["last_scene_handoff"])
        result["last_scene_handoff"] = copy.deepcopy(handoff)
    return result


def glossary_for_context(glossary, languages):
    """Restrinja campos linguísticos da memória às fontes declaradas e ao cânone PT-BR."""
    clean = copy.deepcopy(glossary)
    language_fields = ("source_", "phrase_", "name_", "text_")
    allowed = {str(v).lower().replace("-", "_") for v in languages.values()} | {"pt", "pt_br"}
    for section in ("terms", "characters", "leitmotivs"):
        for entry in clean[section].values():
            for key in list(entry):
                for prefix in language_fields:
                    if key.startswith(prefix) and key[len(prefix):].lower().replace("-", "_") not in allowed:
                        del entry[key]
                        break
                if key in ("automatic", "draft", "provider_raw", "raw_response"):
                    entry.pop(key, None)
    return clean


def projected(cat, row, mode, history=None):
    ref = cat.ref(row)
    primary = cat.value(row, "primary")
    speaker = cat.value(row, "speaker")
    item = {
        "id": ref, "original": primary, "support_text": cat.value(row, "support"),
        "runtime_text": cat.value(row, "runtime"), "speaker": "" if speaker is None else str(speaker),
        "addressee": cat.value(row, "addressee"), "kind": cat.value(row, "kind"),
        "duration": cat.value(row, "duration"), "eligible": cat.eligible(row),
        "missing_primary": not str(primary or "").strip(), "source_hash": cat.source_hash(row),
        "expected": digest([cat.native_state(row), history["seq"] if history else None]),
    }
    if mode == "review":
        item["current"] = {k: cat.value(row, k) for k in ("automatic", "draft", "approved", "status") if k in cat.fields}
        if history:
            item["editorial"] = {k: history[k] for k in ("status", "text", "note", "batch")}
    return {k: v for k, v in item.items() if v is not None}


def prepare(cat, scene, mode="direct", context=None):
    require(mode in ("direct", "review"), "Modo de cena inválido.")
    rows = cat.scene_rows(scene)
    history = cat.read_history(scene)
    glossary = memory(cat)
    entries = [projected(cat, r, mode, history.get(pack(cat.ref(r)))) for r in rows]
    context = context or {}
    require(isinstance(context, dict) and not (set(context) - {"lead_in", "lead_out", "branches", "evidence", "integral", "continuity", "review_protocol", "voice_bank"}),
            "Contexto precisa de lead_in, lead_out ou branches com chaves estruturais.")
    if any(context.get(k) for k in ("lead_in","lead_out","branches")):
        require(isinstance(context.get("evidence"), str) and context["evidence"].strip(),
                "Informe como o contexto externo foi confirmado.")
    require(context.get("review_protocol") in (None, revisao.PROTOCOL), "Protocolo editorial desconhecido.")
    axis = context.get("integral")
    require(axis in (None, "dialogue", "ui"), "Eixo de leitura integral inválido.")
    require("continuity" not in context or axis == "dialogue", "A passagem requer uma cena narrativa integral.")
    edges = []
    branch_keys = list(context.get("branches", []))
    if "links" in cat.fields:
        for r in rows:
            links = cat.value(r, "links")
            if links in (None, ""):
                continue
            refs = json.loads(links) if isinstance(links, str) else links
            require(isinstance(refs, list), "A coluna de ramos deve conter uma lista JSON de chaves.")
            for target in refs:
                cat.check_ref(target)
                branch_keys.append(target)
                edges.append({"from": cat.ref(r), "to": target})
    groups = {}
    all_context = []
    for label, refs in (("lead_in", context.get("lead_in", [])), ("lead_out", context.get("lead_out", [])),
                        ("branch_context", branch_keys)):
        seen = set()
        items = []
        for ref in refs:
            if pack(ref) in seen:
                continue
            seen.add(pack(ref))
            r = cat.linked(ref)
            all_context.append(r)
            items.append(projected(cat, r, mode))
        groups[label + "_readonly"] = items
    text_cols = {"original", "support_text"}
    borders = [i for items in groups.values() for i in items]
    projected_glossary = glossary_for_context(glossary, cat.profile["languages"])
    spotlight = extrair_spotlight_do_glossario(projected_glossary, entries, borders, text_cols=text_cols)
    entries, _ = anotar_pins_por_linha(entries, spotlight["matched_terms"], spotlight["matched_leitmotivs"], text_cols)
    samples = []
    target_refs = {pack(cat.ref(r)) for r in rows}
    for r in all_context:
        if not axis and pack(cat.ref(r)) not in target_refs and cat.approved(r):
            samples.append(dict(projected(cat, r, "direct"), curation_status="approved",
                                approved_text=cat.value(r, "approved")))
    spotlight["voice_exemplars"] = extrair_exemplos_de_voz(spotlight["active_cast"], samples)
    tail = []
    for r in rows:
        h = history.get(pack(cat.ref(r)))
        if (h and h["status"] in ("approved","verified_lqa","kept") and cat.approved(r)
                and h["text"] == cat.value(r,"approved") and h["source_hash"] == cat.source_hash(r)
                and h["native_after"] == digest(cat.native_state(r))):
            tail.append({"id": cat.ref(r), "text": h["text"]})
    anchor = {"rolling_translated_tail": tail[-10:], "last_scene_handoff": glossary.get("last_scene_handoff")}
    if axis:
        anchor = {"rolling_translated_tail": [], "last_scene_handoff": None}
        if "continuity" in context:
            anchor = continuity(cat, scene, context, entries)
            handoff = anchor["last_scene_handoff"]
            spotlight["last_scene_handoff"] = handoff
            spotlight["story_state"] = {"chapter_synopsis": handoff["synopsis"],
                                        "active_plot_threads": handoff["threads"]}
            spotlight["voice_cards"] = handoff["voices"]
            for example in anchor["rolling_translated_tail"]:
                name = example["speaker"] or "(sem identificação)"
                spotlight["voice_exemplars"].setdefault(name, []).append(example)
            for name, details in spotlight["active_cast"].items():
                if name in handoff["voices"]:
                    details["current_narrative_state"] = handoff["voices"][name]["state"]
    if context.get("review_protocol"):
        voices = revisao.voice_bank(cat, context.get("voice_bank", {"samples": []}), entries)
        if "voice_bank" in context:
            # Evite vazar candidatos de outros personagens ou um texto da própria ocorrência.
            scoped = [sample for group in voices.values() for values in group.values() for sample in values]
            context = dict(context, voice_bank={"samples": scoped})
        spotlight["stable_voice_anchors"] = voices["validated"]
        spotlight["voice_candidates"] = voices["candidates"]
        spotlight["without_validated_anchors"] = sorted({e["speaker"] for e in entries if e["speaker"]}
                                                        - set(voices["validated"]))
    # Vínculos de cena dependem de fontes e ordem. A proteção das edições é individual por ocorrência.
    version = digest([cat.binding, scene, mode, [[i["id"], i["source_hash"]] for i in entries],
                      [[i["source_hash"], i["expected"]] for i in borders], context, edges, digest(glossary)])
    if axis:
        version = digest([version, anchor])
    previous = None
    if table_exists(cat.conn, "ce_batches"):
        previous = cat.conn.execute("SELECT id FROM ce_batches WHERE project=? ORDER BY rowid DESC LIMIT 1",
                                    (cat.project,)).fetchone()
    return {"format": 1, "project": cat.project, "catalog_binding": cat.binding, "scene_id": scene,
            "prepared_after": previous[0] if previous else None,
            "scene_version": version, "glossary_version": digest(glossary), "mode": mode,
            "languages": cat.profile["languages"], "context_spec": context, "choice_links": edges,
            "block_entries": entries, **groups, "scene_spotlight": spotlight,
            "recency_anchor": anchor}, rows


def verify_dossier(cat, dossier):
    require(dossier.get("format") == 1 and dossier.get("catalog_binding") == cat.binding,
            "Dossiê de outro catálogo, perfil ou versão.")
    fresh, rows = prepare(cat, dossier["scene_id"], dossier["mode"], dossier.get("context_spec"))
    require(dossier.get("scene_version") == fresh["scene_version"], "Fontes, contexto ou glossário mudaram. Reconcilie o dossiê.")
    if fresh["context_spec"].get("integral"):
        for field in ("recency_anchor", "scene_spotlight", "lead_in_readonly", "lead_out_readonly",
                      "branch_context_readonly", "choice_links"):
            require(dossier.get(field) == fresh[field], f"Contexto alterado em {field}. Prepare novamente.")
    if fresh["context_spec"].get("review_protocol"):
        for key in ("stable_voice_anchors", "voice_candidates", "without_validated_anchors"):
            require(dossier["scene_spotlight"].get(key) == fresh["scene_spotlight"][key], "Referências de voz alteradas.")
    return fresh, rows


CAPITAL_TYPES = {"climax", "plot_twist", "morte_chave", "prologo", "epilogo"}


def validate_brief(brief, dossier):
    require(brief.get("scene_id") == dossier["scene_id"] and brief.get("scene_version") == dossier["scene_version"],
            "Brief de outra cena ou versão.")
    refs = {pack(i["id"]) for i in dossier["block_entries"]}
    if "scene_type" in brief:
        require(brief["scene_type"] in CAPITAL_TYPES | {"regular"}, "Classificação de cena desconhecida.")
    if brief.get("axis") == "ui":
        require(isinstance(brief.get("purpose"), str) and brief["purpose"].strip(), "Descreva a função da UI.")
    else:
        ok, errors = validar_scene_brief(brief, dossier["scene_id"],
                                         allow_incidental=bool(dossier.get("context_spec", {}).get("integral")))
        require(ok, " ".join(errors))
        require(pack(brief["turning_point"]["line_id"]) in refs, "Virada dramática fora da cena.")
    watch = brief.get("ja_en_divergence_watch")
    require(isinstance(watch, list), "Declare ja_en_divergence_watch, inclusive [] quando aplicável.")
    for item in watch:
        require(isinstance(item, dict) and pack(item.get("line_id")) in refs and
                all(isinstance(item.get(k), str) and item[k].strip() for k in ("ja_nuance","en_divergence","pt_strategy")),
                "Divergência precisa de uma ocorrência da cena, leituras das fontes e estratégia PT-BR.")
    if dossier.get("context_spec", {}).get("integral"):
        validate_reading(brief, dossier)


def check_text(cat, row, text, glossary, index=None, *, defer_fit=False):
    require(isinstance(text, str) and text.strip(), "Informe texto PT-BR.")
    require(str(cat.value(row, "primary") or "").strip(), "Linha sem fonte editorial. Registre pending_source.")
    runtime = cat.value(row, "runtime")
    require(isinstance(runtime, str) and runtime.strip(), "Linha sem fonte técnica.")
    rules = cat.profile.get("validation", {})
    policy = extrair_politicas_dossie(glossary)
    config = ValidationConfig(
        bracket_tags=rules.get("bracket_tags", "all"), ignorar_quebras=rules.get("ignore_newlines", False),
        permitir_reordenacao_controles=rules.get("allow_control_reorder", False),
        variaveis_liberadas=tuple(policy.get("allow_var_articles_for", set())),
        permitir_linguagem_neutra=policy.get("allow_neutral_language", False),
        disallow_chars=policy.get("disallow_chars", "") + rules.get("disallow_chars", ""),
        modo_ui=cat.value(row, "kind") in rules.get("ui_kinds", []),
        permitir_rubricas_acessiveis=cat.value(row, "kind") in rules.get("sdh_kinds", []))
    _, errors = validar_hard_gate(runtime, text, config=config)
    literals = rules.get("literal_controls", [])
    require(isinstance(literals, list) and all(isinstance(t, str) and t.strip() for t in literals)
            and len(set(literals)) == len(literals), "literal_controls exige uma lista de marcadores distintos.")
    if literals:
        # O conteúdo traduzível entre duas tags fica fora da comparação.
        pattern = re.compile("|".join(re.escape(t) for t in sorted(literals, key=len, reverse=True)))
        if pattern.findall(runtime) != pattern.findall(text):
            errors.append("Sequência de controles literais divergente da fonte técnica.")
    terms = auditar_dossie_terminologia(cat.value(row, "primary"), text, glossary, config.bracket_tags, index)
    if rules.get("strict_terms"):
        errors.extend(terms)
    if cat.adapter == "artonelico":
        native, commands = cat.native()
        if commands.findall(runtime) != commands.findall(text):
            errors.append("Comandos nativos do Ar tonelico divergentes.")
        size = native.encoded_size(text)
        if size is None:
            errors.append("Texto incompatível com o codec do Ar tonelico.")
    require(not errors, " ".join(errors))
    duration = cat.value(row, "duration")
    seconds = None
    if duration is not None:
        unit = rules.get("duration_unit")
        require(unit in ("s", "ms"), "Configure a unidade da duração (s/ms).")
        seconds = float(duration) / (1000 if unit == "ms" else 1)
        require(math.isfinite(seconds) and seconds >= 0, "Duração da ocorrência inválida.")
    warnings = auditar_estilo_editorial(text, max_line_chars=rules.get("max_line_chars"), modo_ui=config.modo_ui,
                                        modo_colchetes=config.bracket_tags, duracao_segundos=seconds,
                                        max_cps=rules.get("max_cps"))
    if cat.adapter == "artonelico" and size > row["original_bytes"]:
        warnings.append(f"Texto com {size} bytes para {row['original_bytes']} originais. Confira a capacidade na reconstrução.")
    if not defer_fit and rules.get("strict_cps") and any("[CPS]" in warning for warning in warnings):
        raise ValueError(" ".join(w for w in warnings if "[CPS]" in w))
    return [*terms, *warnings]
