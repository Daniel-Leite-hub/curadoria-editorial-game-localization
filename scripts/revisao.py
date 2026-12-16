"""Revisão editorial 7.4. Registro por versão e por ocorrência, sem alterar o texto."""
from __future__ import annotations

import json

from catalogo import digest, now, pack, require, table_exists
from validador_editorial import ecos_lexicais, remover_controles_para_lint

PROTOCOL = "7.4"
UNKNOWN = {"", "?", "unknown", "inherit", "self", "desconhecido", "indisponível"}


def name(value):
    require(isinstance(value, str) and value.strip(), "Identificação ou justificativa vazia.")
    return value.strip().casefold()


def covered(keys, expected):
    require(isinstance(keys, list) and sorted(map(pack, keys)) == sorted(map(pack, expected)),
            "A cobertura deve incluir cada chave uma única vez.")


def voice_example(cat, ref):
    row = cat.linked(ref)
    scene = cat.value(row, "scene")
    h = cat.read_history(scene).get(pack(ref))
    if h:
        require(h["source_hash"] == cat.source_hash(row) and h["native_after"] == digest(cat.native_state(row))
                and h["status"] in ("proposed", "approved", "verified_lqa", "kept"),
                f"Referência de voz desatualizada ou pendente em {ref}.")
        text = h["text"]
    else:
        text = cat.value(row, "approved") if cat.approved(row) else None
    require(isinstance(text, str) and text.strip() and cat.eligible(row), f"Exemplo indisponível em {ref}.")
    speaker = cat.value(row, "speaker")
    return {"id": cat.ref(row), "speaker": str(speaker) if speaker is not None else "",
            "addressee": cat.value(row, "addressee"), "primary": cat.value(row, "primary"),
            "source_hash": cat.source_hash(row), "pt_br": text}


def voice_bank(cat, bank, entries):
    """Uma validação de voz é específica à versão e nunca altera o estado de exportação."""
    require(isinstance(bank, dict) and isinstance(bank.get("samples"), list), "Banco de vozes inválido.")
    cast = {str(e.get(k)) for e in entries for k in ("speaker", "addressee") if e.get(k) is not None}
    targets = {pack(e["id"]) for e in entries}
    seen = set()
    result = {"validated": {}, "candidates": {}}
    for sample in bank["samples"]:
        require(isinstance(sample, dict), "Exemplo de voz inválido.")
        ref = sample["id"]
        key = pack(ref)
        require(key not in seen, f"Exemplo repetido em {ref}.")
        seen.add(key)
        if key in targets or sample["speaker"] not in cast:
            continue
        live = voice_example(cat, ref)
        require(all(sample.get(k) == v for k, v in live.items()), f"Revalidar a voz em {ref}.")
        kind = sample["status"]
        require(kind in ("validated", "candidate"), "Estado de voz inválido.")
        if kind == "validated":
            for field in ("validated_by", "trait", "situation", "evidence"):
                name(sample.get(field))
            require(sample.get("version") == digest(live), f"Validação de voz de outra versão em {ref}.")
        group = "validated" if kind == "validated" else "candidates"
        result[group].setdefault(live["speaker"], []).append(sample)
    return result


def protocol(cat, scene):
    if not table_exists(cat.conn, "ce_batches"):
        return False
    return any(json.loads(r[0]).get("review_protocol") == PROTOCOL for r in cat.conn.execute(
        "SELECT result FROM ce_batches WHERE project=? AND scene=?", (cat.project, scene)))


def events(cat, scene, stage=None, version=None):
    if not table_exists(cat.conn, "ce_editorial_log"):
        return []
    sql = "SELECT * FROM ce_editorial_log WHERE project=? AND scene=?"
    params = [cat.project, scene]
    for key, value in (("stage", stage), ("version", version)):
        if value is not None:
            sql += f" AND {key}=?"
            params.append(value)
    result = []
    for row in cat.conn.execute(sql + " ORDER BY seq", params):
        item = dict(row)
        item["payload"] = json.loads(item["payload"])
        require(item["stamp"] == digest([cat.project, scene, item["stage"], item["version"], item["payload"]]),
                "Histórico de revisão inconsistente.")
        result.append(item)
    return result


def history(cat, scene):
    reports = []
    if table_exists(cat.conn, "ce_reviews"):
        for row in cat.conn.execute("""SELECT review_hash, report_hash, payload, full_pass FROM ce_reviews
                                  WHERE project=? AND scene=? ORDER BY rowid""", (cat.project, scene)):
            reports.append(dict(review_hash=row[0], report_hash=row[1], report=json.loads(row[2]),
                                full_pass_at_record=bool(row[3])))
    return {"scene_id": scene, "events": events(cat, scene), "mqm": reports}


def append(cat, scene, stage, version, payload):
    stamp = digest([cat.project, scene, stage, version, payload])
    cat.conn.execute("""CREATE TABLE IF NOT EXISTS ce_editorial_log(
        seq INTEGER PRIMARY KEY,project TEXT NOT NULL,scene TEXT NOT NULL,stage TEXT NOT NULL,
        version TEXT NOT NULL,payload TEXT NOT NULL,stamp TEXT NOT NULL UNIQUE,created TEXT NOT NULL)""")
    cat.conn.execute("""INSERT INTO ce_editorial_log(project,scene,stage,version,payload,stamp,created)
        VALUES (?,?,?,?,?,?,?) ON CONFLICT(stamp) DO NOTHING""",
        (cat.project,scene,stage,version,pack(payload),stamp,now()))
    return stamp


def oral_input(packet):
    lines = []
    for item in packet["lines"]:
        text = item.get("pt_br") or ""
        hidden = text.startswith(("[ML:undisp ]", "[ML:undisp]"))
        clean = "" if hidden else remover_controles_para_lint(text, "all")
        lines.append({"id": item["id"], "speaker": item.get("speaker"), "pt_br": clean,
                      "echoes": ecos_lexicais(clean)})
    return {"scene_id": packet["scene_id"], "review_hash": packet["review_hash"], "lines": lines}


def fidelity(lines, report):
    """O revisor interpreta. A ferramenta confere cobertura, evidência e consistência."""
    by_id = {pack(r["id"]): r for r in lines}
    checks = report.get("fidelity")
    require(isinstance(checks, list) and all(isinstance(r, dict) for r in checks),
            "Registre omissões, acréscimos e intenção em fidelity.")
    covered([r["id"] for r in checks], report["evaluated_ids"])
    issues = {pack(i["id"]) for i in report["issues"]}
    for item in checks:
        ref = pack(item["id"])
        line = by_id[ref]
        source = line.get("primary", line.get("original")) or ""
        for field in ("omission", "addition", "intent"):
            allowed = ("ok", "issue", "explicit") if field == "addition" else ("ok", "issue")
            require(item.get(field) in allowed, f"Revisão de {field} ausente ou inválida em {ref}.")
            if item[field] == "issue":
                require(ref in issues, f"Registre o achado de {field} em {ref}.")
        for issue in report["issues"]:
            if pack(issue["id"]) == ref:
                field = {"Accuracy/Omission": "omission", "Accuracy/Addition": "addition"}.get(
                    str(issue.get("mqm_category", "")).strip())
                require(not field or item[field] == "issue", f"Achado incompatível com fidelity em {ref}.")
        if item["addition"] == "explicit" or (ref in issues and source):
            name(item.get("effect"))
            name(item.get("source"))
            require(item["source"] in source, f"Cite o trecho exato da fonte em {ref}.")
        if item["addition"] == "explicit":
            name(item.get("pt"))
            require(item["pt"] in (line.get("pt_br") or ""), f"Explicitação ausente da tradução em {ref}.")


def require_stage(cat, scene, version, stage):
    found = events(cat, scene, stage, version)
    require(found and found[-1]["payload"]["complete"], f"Revisão {stage} pendente para esta versão.")
    return found[-1]


def record_review(cat, packet, author, stage, report):
    require(stage in ("oral", "cross"), "Etapa desconhecida.")
    scene, version = packet["scene_id"], packet["review_hash"]
    require(report.get("review_hash") == version, "Parecer de outra versão.")
    reviewer = name(report.get("reviewer"))
    require(reviewer != name(author), "O autor não pode revisar o próprio texto.")
    covered(report.get("evaluated_ids"), [x["id"] for x in packet["lines"]])
    issues = report.get("issues")
    require(isinstance(issues, list), "Declare issues, inclusive quando vazio.")
    for issue in issues:
        require(isinstance(issue, dict) and issue.get("id") in report["evaluated_ids"], "Achado fora da revisão.")
        name(issue.get("diagnosis"))
    if stage == "oral":
        material = oral_input(packet)
        name(report.get("reading"))
        echoed = [line["id"] for line in material["lines"] if line["echoes"]]
        answers = report.get("echo_decisions", [])
        require(isinstance(answers, list), "Descreva a decisão sobre os ecos.")
        covered([a["id"] for a in answers], echoed)
        for answer in answers:
            name(answer.get("reason"))
            require(answer.get("decision") in ("keep", "revise"), "Classifique o eco.")
            if answer["decision"] == "revise":
                require(any(i["id"] == answer["id"] for i in issues), "Registre a revisão do eco como achado.")
    else:
        material = packet
        oral = require_stage(cat, scene, version, "oral")
        require(reviewer != name(oral["payload"]["report"]["reviewer"]), "Separe revisão oral e cruzada.")
        fidelity(packet["lines"], report)
    responses = report.get("responses", [])
    require(isinstance(responses, list) and len(responses) == len(issues),
            "A coordenação deve responder a cada achado na ordem.")
    for response in responses:
        require(isinstance(response, dict) and response.get("decision") in ("keep", "revise"),
                "Informe keep ou revise e a justificativa.")
        name(response.get("reason"))
    complete = not any(r["decision"] == "revise" for r in responses)
    if stage == "cross" and issues:
        complete = False  # Uma nova revisão limpa é necessária para o plano de blocos.
    payload = {"author": author, "packet": material, "report": report, "complete": complete}
    stamp = append(cat, scene, stage, version, payload)
    return {"stamp": stamp, "stage": stage, "complete": complete, "issues": len(issues)}


def check_reviews(cat, result, version, author, cross):
    scene = result["scene_id"]
    oral = require_stage(cat, scene, version, "oral")
    require(name(oral["payload"]["author"]) == name(author), "Autoria divergente da revisão oral.")
    result.update(review_protocol=PROTOCOL, oral_reviewer=oral["payload"]["report"]["reviewer"],
                  oral_stamp=oral["stamp"], review_author=author)
    if cross:
        reviewed = require_stage(cat, scene, version, "cross")
        require(reviewed["seq"] > oral["seq"] and name(reviewed["payload"]["author"]) == name(author)
                and digest(reviewed["payload"]["report"]) == cross.get("report_hash"),
                "O parecer cruzado precisa corresponder ao histórico e suceder a leitura oral.")
        result["cross_stamp"] = reviewed["stamp"]


def independent(cat, scene, reviewer):
    actor = name(reviewer)
    for result, in cat.conn.execute("SELECT result FROM ce_batches WHERE project=? AND scene=?", (cat.project,scene)):
        item = json.loads(result)
        trace = item.get("cross_review", {})
        team = (item.get("review_author"), item.get("oral_reviewer"), trace.get("author"), trace.get("reviewer"))
        require(all(not v or name(v) != actor for v in team), "Auditor participou da autoria ou revisão desta cena.")
    for event in events(cat, scene):
        if event["stage"] in ("oral", "cross"):
            require(actor not in {name(event["payload"]["report"]["reviewer"]), name(event["payload"]["author"])},
                    "O auditor já participou de uma versão da cena.")


def register_reading(cat, sources, reading):
    scene, version = sources["scene_id"], sources["source_hash"]
    require(reading.get("scene_id") == scene and reading.get("source_hash") == version,
            "Leitura de outra cena ou versão.")
    independent(cat, scene, reading.get("reviewer"))
    covered(reading.get("evaluated_ids"), [x["id"] for x in sources["lines"]])
    name(reading.get("source_reading"))
    require(set(reading) == {"reviewer", "scene_id", "source_hash", "source_reading", "evaluated_ids"},
            "A primeira leitura deve conter somente o diagnóstico das fontes.")
    for old in events(cat, scene, "blind", version):
        if name(old["payload"]["reviewer"]) == name(reading["reviewer"]):
            require(old["payload"] == reading, "A primeira leitura deste auditor já foi preservada.")
    return append(cat, scene, "blind", version, reading)


def verify_reading(cat, sources, report):
    scene = sources["scene_id"]
    independent(cat, scene, report.get("reviewer"))
    for event in events(cat, scene, "blind", sources["source_hash"]):
        reading = event["payload"]
        if event["stamp"] == report.get("reading_stamp") and reading["reviewer"] == report["reviewer"]:
            require(all(report.get(k) == reading[k] for k in ("source_hash","source_reading")),
                    "O parecer diverge da leitura inicial.")
            return
    raise ValueError("Falta leitura cega registrada antes de liberar o PT-BR para este auditor.")


def select_auditor(curator, available, authorized):
    """Prefira uma alternativa autorizada em ordem de preferência. Nunca despacha material."""
    origin = name(curator)
    allowed = {name(model) for model in authorized}
    for model in available:
        key = name(model)
        if key in allowed and key not in UNKNOWN and key != origin:
            return {"model": model, "reread": origin in UNKNOWN}
    return {"model": "inherit", "reread": True}


def model_policy(report):
    if report["review_type"] == "human":
        return "human"
    curator, auditor = (str(report.get(k) or "").strip().casefold() for k in ("curator_model", "auditor_model"))
    if curator in UNKNOWN or auditor in UNKNOWN or curator == auditor:
        return "unverified"
    return "different_declared"
