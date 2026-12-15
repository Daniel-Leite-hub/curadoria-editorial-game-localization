"""Transações editoriais, retomada, cobertura, LQA e pareceres vinculados à cena."""
from __future__ import annotations

import json
import math
from collections import Counter
from dataclasses import dataclass

from catalogo import digest, ident, install_ledger, now, pack, require, table_exists
from cena import CAPITAL_TYPES, check_text, memory, merge_memory, prepare, validate_brief, verify_dossier
from gerenciador_spotlight import avaliar_parecer_mqm
from processo import indicators
from validador_editorial import auditar_dossie_terminologia, compilar_indice_terminologia, remover_controles_para_lint


def latest_text(cat, row, history):
    if history and history["text"] is not None:
        return history["text"]
    if cat.approved(row) or cat.adapter == "artonelico":
        return cat.value(row, "approved") or cat.value(row, "draft") or cat.value(row, "automatic") or ""
    return cat.value(row, "draft") or cat.value(row, "approved") or cat.value(row, "automatic") or ""


def current(cat, row, history):
    return (history["source_hash"] == cat.source_hash(row)
            and history["native_after"] == digest(cat.native_state(row)))


def open_issues(cat, scene):
    if not table_exists(cat.conn, "ce_mqm"):
        return []
    return [dict(r) for r in cat.conn.execute(
        "SELECT issue_id,ref,finding FROM ce_mqm WHERE project=? AND scene=? AND resolution IS NULL ORDER BY issue_id",
        (cat.project, scene))]


def plan_decision(cat, scene, row, item, history, glossary, approve, critical, index):
    key = cat.ref(row)
    require(cat.eligible(row), f"Ocorrência bloqueada ou fora do tipo elegível: {key}")
    expected = digest([cat.native_state(row), history["seq"] if history else None])
    require(item.get("expected") == expected, f"Fonte ou estado editorial mudou para {key}. Reconcilie a proposta.")
    action = item.get("action")
    states = {"propose": "proposed", "keep": "kept", "approve": "approved", "pending_ingame": "pending_ingame",
              "pending_source": "pending_source", "resolve_lqa": "verified_lqa"}
    require(action in states, f"Ação editorial inválida para {key}: {action!r}")
    note = item.get("note", "")
    require(isinstance(note, str), "A nota deve ser texto.")
    pending = (history["status"] == "pending_ingame" if history else
               cat.value(row, "status") in cat.profile.get("pending_states", ["pendente_verificacao_ingame"]))
    if pending:
        require(action in ("pending_ingame","resolve_lqa"), f"Pendência visual aberta para {key}.")
    text = item.get("text")
    evidence = None
    if action in ("pending_ingame", "pending_source"):
        require(note.strip(), "Descreva a pendência.")
        if action == "pending_source":
            require(not str(cat.value(row, "primary") or "").strip(), "A ocorrência já possui fonte primária.")
            require(text in (None, ""), "Pendência de fonte não recebe uma tradução nova.")
        text = text or None
    if action == "keep":
        existing = latest_text(cat, row, history)
        require(text in (None, "", existing) and existing, "keep exige um texto existente e idêntico.")
        text = existing
    if action == "approve":
        require(approve, "Aprovação exige --approve para o escopo autorizado.")
        require(pack(key) not in critical, "A ocorrência tem um erro MQM crítico em aberto.")
        if history:
            require(current(cat, row, history), "Proposta desatualizada. Reconcilie antes de aprovar.")
            require(text == history["text"], "A aprovação deve corresponder à proposta registrada.")
    if action == "resolve_lqa":
        require(pending and (not history or current(cat, row, history)),
                "A resolução exige uma pendência visual atual para esta ocorrência.")
        evidence = item.get("evidence")
        require(isinstance(evidence, dict) and evidence.get("scene_id") == scene
                and all(isinstance(evidence.get(k), str) and evidence[k].strip() for k in ("build", "observation")),
                "LQA exige a versão do jogo, a cena e a observação real.")
        text = text or latest_text(cat, row, history)
    warnings = []
    if action not in ("pending_ingame", "pending_source") or text:
        warnings = check_text(cat, row, text, glossary, index)
    return {"action": action, "status": states[action], "text": text, "note": note,
            "evidence": evidence, "warnings": warnings}


@dataclass
class BatchPlan:
    receipt: dict
    fingerprint: str
    decisions: list
    glossary_update: dict | None = None


def plan_batch(cat, dossier, brief, batch, *, approve=False, accept_canon=False, cross_review=None):
    batch_id = batch.get("batch_id")
    require(isinstance(batch_id, str) and batch_id.strip(), "Informe batch_id estável.")
    scene = dossier["scene_id"]
    require(dossier.get("catalog_binding") == cat.binding and batch.get("scene_id") == scene
            and batch.get("scene_version") == dossier.get("scene_version"), "Lote de outra cena, catálogo ou versão.")
    identity = [cat.binding, batch, brief]
    if cross_review is not None:
        identity.append(cross_review)
    fingerprint = digest(identity)
    if table_exists(cat.conn, "ce_batches"):
        old = cat.conn.execute("SELECT fingerprint,result FROM ce_batches WHERE project=? AND id=?",
                               (cat.project, batch_id)).fetchone()
        if old:
            require(old["fingerprint"] == fingerprint, "batch_id já usado com conteúdo diferente.")
            return BatchPlan(dict(json.loads(old["result"]), replayed=True), fingerprint, [])
    fresh, rows = verify_dossier(cat, dossier)
    validate_brief(brief, fresh)
    if cross_review and cross_review.get("previous_block"):
        require(fresh["prepared_after"] and dossier.get("prepared_after") == fresh["prepared_after"],
                "Prepare o dossiê desta etapa após a gravação anterior e atualize a revisão.")
    reviewed = {pack(e["id"]): e for e in dossier["block_entries"]}
    live = {pack(e["id"]): e for e in fresh["block_entries"]}
    require(len(reviewed) == len(dossier["block_entries"]) and dossier["languages"] == fresh["languages"],
            "Dossiê com chaves duplicadas ou idiomas divergentes.")
    decisions = batch.get("decisions")
    delta = batch.get("glossary_delta", {})
    require(isinstance(decisions, list) and (decisions or delta), "Informe decisões ou um delta de glossário.")
    glossary = memory(cat)
    if delta:
        glossary = merge_memory(glossary, delta, accept_canon)
        if "last_scene_handoff" in delta:
            h = delta["last_scene_handoff"]
            require(h["last_scene_id"] == scene and pack(h["last_line_id"]) in {pack(cat.ref(r)) for r in rows},
                    "O handoff deve citar uma ocorrência desta cena.")
    index = compilar_indice_terminologia(glossary)
    by_ref = {pack(cat.ref(r)): r for r in rows}
    history = cat.read_history(scene)
    critical = {issue["ref"] for issue in open_issues(cat, scene)}
    seen = set()
    planned = []
    for item in decisions:
        require(isinstance(item, dict), "Decisão inválida.")
        ref = pack(item.get("id"))
        require(ref in by_ref and ref not in seen, f"Ocorrência duplicada ou fora da cena: {ref}")
        require(reviewed.get(ref) == live[ref], f"Conteúdo revisado divergente em {ref}. Reconcilie a proposta.")
        seen.add(ref)
        row = by_ref[ref]
        if dossier["mode"] == "direct" and item.get("action") == "keep":
            require(isinstance(item.get("text"), str) and item["text"].strip(),
                    "Em tradução direta, keep exige o texto explícito. Evite aceitar rascunho oculto.")
        decision = plan_decision(cat, scene, row, item, history.get(ref), glossary, approve, critical, index)
        planned.append((ref, row, decision))
    result = {"batch_id": batch_id, "scene_id": scene, "decisions": len(planned), "replayed": False,
              "states": dict(Counter(v["status"] for _, _, v in planned)),
              "warnings": [{"id": cat.ref(r), "warnings": v["warnings"]} for _, r, v in planned if v["warnings"]]}
    if cross_review is not None:
        result["cross_review"] = cross_review
    if brief.get("scene_type") in CAPITAL_TYPES:
        result["scene_type"] = brief["scene_type"]
    if planned:
        context = {ref:h for ref,h in history.items() if ref in by_ref and cat.eligible(by_ref[ref])
                   and current(cat, by_ref[ref], h)}
        originals = {}
        if dossier["mode"] == "review":
            originals = {ref:latest_text(cat, row, context.get(ref)) for ref, row, _ in planned}
        result["process"] = indicators(cat, rows, {ref: v for ref, _, v in planned},
                                       context=context, originals=originals)
    return BatchPlan(result, fingerprint, planned, glossary if delta else None)


def finish_batch(cat, plan, write):
    result = plan.receipt
    if result["replayed"]:
        return result
    if not write:
        return dict(result, preview=True)
    batch_id, scene = result["batch_id"], result["scene_id"]
    install_ledger(cat.conn)
    for ref, row, v in plan.decisions:
        if "cross_review" in result:
            require(cat.linked(cat.ref(row), scene) == row, "A ocorrência mudou durante a gravação da rodada.")
        cat.update_native(row, v["action"], v["text"])
        after = cat.linked(cat.ref(row), scene)
        if v["action"] == "approve":
            require(cat.approved(after) and cat.value(after, "approved") == v["text"],
                    "O Studio não reconhece a aprovação pretendida.")
            if cat.adapter == "artonelico":
                require(cat.native()[0].select_final_text(after) == (v["text"], "reviewed"),
                        "O seletor de exportação diverge do texto aprovado.")
        cat.conn.execute("""INSERT INTO ce_history(project,scene,ref,batch,status,text,note,evidence,
                         source_hash,native_after,previous) VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                         (cat.project, scene, ref, batch_id, v["status"], v["text"], v["note"],
                          pack(v["evidence"]) if v["evidence"] else None, cat.source_hash(row),
                          digest(cat.native_state(after)), pack(cat.native_state(row))))
    if plan.glossary_update is not None:
        cat.conn.execute("INSERT OR REPLACE INTO ce_memory(project,data) VALUES (?,?)", (cat.project, pack(plan.glossary_update)))
    cat.conn.execute("INSERT INTO ce_batches VALUES (?,?,?,?,?,?)",
                     (cat.project, batch_id, scene, plan.fingerprint, pack(result), now()))
    return result


def apply_batch(cat, dossier, brief, batch, *, write, approve=False, accept_canon=False):
    plan = plan_batch(cat, dossier, brief, batch, approve=approve, accept_canon=accept_canon)
    return finish_batch(cat, plan, write)


def mqm_packet(cat, scene):
    history = cat.read_history(scene)
    dossier, rows = prepare(cat, scene)
    lines = []
    missing = []
    for row, source in zip(rows, dossier["block_entries"]):
        ref = cat.ref(row)
        h = history.get(pack(ref))
        if not cat.eligible(row):
            continue
        text = h["text"] if h else latest_text(cat, row, None)
        if source["missing_primary"] or not (text or "").strip() or (h and not current(cat, row, h)):
            missing.append(ref)
            continue
        lines.append({"id": ref, "primary": cat.value(row, "primary"), "support": cat.value(row, "support"),
                      "runtime": cat.value(row, "runtime"), "pt_br": text, "speaker": cat.value(row,"speaker"),
                      **{k:source[k] for k in ("_pins","addressee","duration","kind") if k in source}})
    rules = cat.profile.get("validation", {})
    return {"scene_id": scene, "review_hash": digest([dossier["scene_version"], lines, missing]),
            "languages": cat.profile["languages"], "validation": rules, "lines": lines, "missing_ids":missing}


def mqm_report(cat, report, record=False, max_penalty=None):
    require(max_penalty is None or (math.isfinite(max_penalty) and max_penalty >= 0),
            "O teto MQM deve ser finito e não negativo.")
    scene = report["scene_id"]
    packet = mqm_packet(cat, scene)
    require(report.get("review_hash") == packet["review_hash"], "Parecer desatualizado ou de outra cena.")
    known = {pack(x["id"]): x for x in packet["lines"]}
    refs = report.get("evaluated_ids")
    require(isinstance(refs, list) and refs, "Informe as ocorrências efetivamente auditadas.")
    selected = {pack(ref) for ref in refs}
    require(len(selected) == len(refs) and selected <= set(known), "IDs de avaliação duplicados, sem texto ou fora da cena.")
    count = report.get("evaluated_lines_count", len(refs))
    require(type(count) is int and count == len(refs), "Denominador MQM divergente.")
    report_type = report.get("review_type")
    require(report_type in ("independent", "self", "human"), "Declare o tipo de revisão MQM.")
    if "reviewer" in report:
        require(isinstance(report["reviewer"], str) and report["reviewer"].strip(), "Identificação do revisor inválida.")
    if report_type != "self" and table_exists(cat.conn, "ce_batches"):
        # O histórico comprova apenas as identidades declaradas nos recibos.
        reviewer = report.get("reviewer", "").strip().casefold()
        for result, in cat.conn.execute("SELECT result FROM ce_batches WHERE project=? AND scene=?",
                                         (cat.project,scene)):
            trace = json.loads(result).get("cross_review")
            if trace and any(pack(key) in selected for key in trace["evaluated_ids"]):
                require(reviewer and reviewer != trace["author"].casefold(),
                        "MQM independente exige revisor identificado e distinto do autor do bloco.")
    findings = report.get("issues")
    require(isinstance(findings, list), "issues deve ser uma lista.")
    checked = []
    critical = {}
    rows = {pack(cat.ref(r)): r for r in cat.scene_rows(scene)}
    glossary = memory(cat)
    for issue in findings:
        require(isinstance(issue, dict) and pack(issue.get("id")) in selected, "Achado fora da amostra MQM.")
        ref = pack(issue["id"])
        v = dict(issue)
        v["severity"] = str(v.get("severity", "")).strip().lower()
        if v.get("proposed_text"):
            check_text(cat, rows[ref], v["proposed_text"], glossary)
        # O verificador legado só faz sua checagem técnica opcional com uma fonte inline.
        # A comparação já usou o texto do motor e as políticas reais do projeto acima.
        v.pop("original", None)
        checked.append(v)
        if v.get("severity") == "critical":
            issue_id = digest([scene, v["id"], v.get("mqm_category"), v.get("diagnosis")])
            critical[issue_id] = (ref, v)
    words = sum(len(remover_controles_para_lint(known[k]["pt_br"],
                packet["validation"].get("bracket_tags", "all")).split()) for k in selected)
    safe = dict(report, evaluated_lines_count=len(refs), evaluated_word_count=words, issues=checked)
    valid, errors, warnings, metrics = avaliar_parecer_mqm(safe)
    metrics["evaluated_word_count"] = words
    full_review = report_type != "self" and selected == set(known) and not packet["missing_ids"]
    if not full_review:
        warnings.append("Autorrevisão ou cobertura parcial. O parecer não satisfaz o fechamento com MQM.")
    require(valid, " ".join(errors))
    penalty_failed = max_penalty is not None and metrics["penalty_per_100_lines"] > max_penalty
    report_hash = digest([report, max_penalty])
    open_now = {i["issue_id"]: i for i in open_issues(cat, scene)}
    resolutions = report.get("resolutions", [])
    require(isinstance(resolutions, list), "Resoluções MQM inválidas.")
    require(not resolutions or report_type != "self", "A resolução de críticos exige reavaliação independente ou humana.")
    if record:
        install_ledger(cat.conn)
        cat.conn.execute("""CREATE TABLE IF NOT EXISTS ce_reviews(project TEXT, scene TEXT, review_hash TEXT,
                         report_hash TEXT, payload TEXT NOT NULL, full_pass INTEGER NOT NULL,
                         PRIMARY KEY(project,scene,report_hash))""")
        existing = cat.conn.execute("SELECT 1 FROM ce_reviews WHERE project=? AND scene=? AND report_hash=?",
                                    (cat.project,scene,report_hash)).fetchone()
        if existing:
            return {"replayed": True, "metrics": metrics, "open_critical": open_issues(cat, scene),
                    "penalty_failed": penalty_failed, "warnings": warnings, "recorded": True}
    for resolution in resolutions:
        require(isinstance(resolution,dict), "Resolução MQM inválida.")
        issue_id = resolution.get("issue_id")
        old = open_now.get(issue_id)
        require(old and old["ref"] in selected and issue_id not in critical
                and isinstance(resolution.get("reason"), str) and resolution["reason"].strip(),
                "Resolução exige crítico aberto, ocorrência reavaliada e justificativa.")
        if record:
            cat.conn.execute("UPDATE ce_mqm SET resolution=? WHERE project=? AND scene=? AND issue_id=?",
                             (pack({"report": report_hash, **resolution}), cat.project, scene, issue_id))
        open_now.pop(issue_id)
    for issue_id, (ref, finding) in critical.items():
        open_now[issue_id] = {"issue_id": issue_id, "ref": ref, "finding": pack(finding)}
        if record:
            cat.conn.execute("""INSERT INTO ce_mqm VALUES (?,?,?,?,?,?,NULL,?)
                             ON CONFLICT(project,scene,issue_id) DO UPDATE SET resolution=NULL,
                             report_hash=excluded.report_hash,finding=excluded.finding""",
                             (cat.project, scene, issue_id, ref, report_hash, pack(finding), now()))
    if record:
        cat.conn.execute("INSERT INTO ce_reviews VALUES (?,?,?,?,?,?)",
                         (cat.project, scene, packet["review_hash"], report_hash, pack(report),
                          int(full_review and not open_now and not penalty_failed)))
    return {"metrics": metrics, "warnings": warnings, "open_critical": list(open_now.values()),
            "penalty_failed": penalty_failed, "recorded": record}


def status(cat, scene, require_mqm=False, waive_mqm=None):
    history = cat.read_history(scene)
    rows = cat.scene_rows(scene, allow_empty=bool(history))
    counts = Counter()
    pending = []
    present = {pack(cat.ref(row)) for row in rows}
    stale = [json.loads(ref) for ref in history if ref not in present]
    decisions = []
    valid = {}
    for r in rows:
        ref = cat.ref(r)
        if not cat.eligible(r):
            if pack(ref) in history:
                stale.append(ref)
            counts["excluded"] += 1
            continue
        counts["eligible"] += 1
        counts["native_approved"] += int(cat.approved(r))
        h = history.get(pack(ref))
        if not h:
            counts["unprocessed"] += 1
            if cat.value(r, "status") in cat.profile.get("pending_states", ["pendente_verificacao_ingame"]):
                pending.append({"id":ref, "status":"pending_ingame", "note":"Pendência legada do catálogo."})
            continue
        decisions.append({"id":ref, "status":h["status"], "batch":h["batch"]})
        if not current(cat, r, h):
            stale.append(ref)
            continue
        counts[h["status"]] += 1
        valid[pack(ref)] = h
        if h["status"] in ("pending_ingame","pending_source"):
            pending.append({"id":ref, "status":h["status"], "note":h["note"], "text":h["text"]})
        if (h["status"] in ("kept","approved","verified_lqa") and cat.approved(r)
                and cat.value(r, "approved") == h["text"]):
            counts["approved_current"] += 1
    issues = open_issues(cat, scene)
    audited = False
    if rows and table_exists(cat.conn, "ce_reviews"):
        packet = mqm_packet(cat, scene)
        review = cat.conn.execute("""SELECT full_pass,payload FROM ce_reviews WHERE project=? AND scene=?
                                   AND review_hash=? ORDER BY rowid DESC LIMIT 1""",
                                  (cat.project, scene, packet["review_hash"])).fetchone()
        audited = bool(review and review[0] and not packet["missing_ids"]
                       and json.loads(review[1]).get("review_type") in ("independent","human"))
    last = None
    capital = False
    if table_exists(cat.conn, "ce_batches"):
        for batch_id, result in cat.conn.execute(
                "SELECT id,result FROM ce_batches WHERE project=? AND scene=? ORDER BY rowid DESC",
                (cat.project, scene)):
            last = last or batch_id
            if json.loads(result).get("scene_type") in CAPITAL_TYPES:
                capital = True
                break
    if waive_mqm is not None:
        require(waive_mqm.strip() and capital and not require_mqm, "Registre a dispensa explícita da cena capital.")
    required = require_mqm or (capital and not waive_mqm)
    complete = bool(counts["eligible"]) and not (stale or issues or counts["unprocessed"] or (required and not audited))
    return {"scene_id":scene, "counts":dict(counts), "last_batch":last, "decisions":decisions, "pending":pending,
            "process": indicators(cat, rows, valid), "capital_scene": capital, "mqm_required": required,
            "mqm_waiver": waive_mqm,
            "stale":stale, "open_critical":issues, "mqm_current":audited, "decisions_complete":complete,
            "approvals_complete":complete and counts["approved_current"] == counts["eligible"] and not pending}


def audit_canon(cat, scene=None):
    scenes = [scene] if scene is not None else [str(r[0]) for r in cat.conn.execute(
        f"SELECT DISTINCT {ident(cat.fields['scene'])} FROM {cat.table} ORDER BY 1")]
    if scene is None and table_exists(cat.conn, "ce_history"):
        scenes = sorted(set(scenes).union(r[0] for r in cat.conn.execute(
            "SELECT DISTINCT scene FROM ce_history WHERE project=?", (cat.project,))))
    glossary = memory(cat)
    index = compilar_indice_terminologia(glossary)
    stale, terms = [], []
    covered = legacy = 0
    for s in scenes:
        history = cat.read_history(s)
        rows = cat.scene_rows(s, allow_empty=bool(history))
        present = {pack(cat.ref(row)) for row in rows}
        stale.extend(json.loads(ref) for ref in history if ref not in present)
        for row in rows:
            ref = cat.ref(row)
            h = history.get(pack(ref))
            if not cat.eligible(row):
                if h:
                    stale.append(ref)
                continue
            if h:
                covered += 1
                if not current(cat,row,h):
                    stale.append(ref)
            elif cat.approved(row):
                legacy += 1
            text = h["text"] if h else cat.value(row,"approved") if cat.approved(row) else None
            if text:
                for notice in auditar_dossie_terminologia(cat.value(row,"primary") or "",text,glossary,_indice=index):
                    terms.append({"id":ref,"notice":notice})
    return {"tracked":covered,"native_approved_without_codex_snapshot":legacy,"stale":stale,"term_findings":terms}
