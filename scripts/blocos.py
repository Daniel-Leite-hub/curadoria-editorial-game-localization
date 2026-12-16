"""Pacotes de revisão cruzada e conferência da rodada pelo agente principal."""
from pathlib import Path

from catalogo import digest, pack, read_json, require
from fluxo import current, finish_batch, open_issues, plan_batch


def label(value, field):
    require(isinstance(value, str) and value.strip() == value and value, f"Campo inválido: {field}.")
    return value


def review_packet(dossier, brief, batch, *, individual=False):
    """A revisão vê as fontes e o candidato antes de qualquer gravação."""
    scene = dossier["scene_id"]
    for doc in (brief, batch):
        require(doc["scene_id"] == scene and doc["scene_version"] == dossier["scene_version"],
                "Cena ou versão divergente no pacote.")
    require(set(batch) == {"batch_id", "scene_id", "scene_version", "decisions"},
            "Lote delegado deve conter somente identificação e decisões.")
    batch_id = label(batch["batch_id"], "batch_id")
    targets = {pack(e["id"]): e for e in dossier["block_entries"] if e["eligible"]}
    require(isinstance(batch["decisions"], list) and batch["decisions"], "Lote sem decisões.")
    lines = []
    for item in batch["decisions"]:
        fields = {"id", "expected", "action", "text", "note"}
        if individual and isinstance(item, dict) and item.get("action") == "resolve_lqa":
            fields.add("evidence")
        require(isinstance(item, dict) and set(item) <= fields,
                "Campos inesperados em decisão delegada.")
        source = targets.pop(pack(item["id"]), None)
        require(source and item["expected"] == source["expected"], "ID duplicado, inelegível ou versão divergente.")
        action = item["action"]
        require(action in ("propose", "keep", "pending_source", "pending_ingame")
                or (individual and action == "resolve_lqa"),
                "Ação fora do escopo da curadoria delegada.")
        if action in ("keep", "propose", "resolve_lqa"):
            require(isinstance(item.get("text"), str) and item["text"].strip(),
                    "A revisão exige ver o texto efetivo de keep, propose e resolve_lqa.")
        line = {k: v for k, v in source.items() if k not in ("current", "editorial", "expected")}
        line.update(action=action, pt_br=item.get("text"))
        if action in ("pending_source", "pending_ingame"):
            line["pending_reason"] = item.get("note")
        lines.append(line)
    if dossier.get("context_spec", {}).get("review_protocol"):
        order = {pack(e["id"]): n for n, e in enumerate(dossier["block_entries"])}
        lines.sort(key=lambda line: order[pack(line["id"])])
    return {"scene_id": scene, "batch_id": batch_id, "languages": dossier["languages"], "lines": lines,
            "review_hash": digest([dossier, brief, batch])}


def checked_parts(plan_file, output=None, selected=None):
    """Vincule cada parecer ao pacote imutável e ao revisor da próxima posição."""
    path = Path(plan_file).resolve(strict=True)
    destination = Path(output).resolve() if output else None
    plan = read_json(path)
    blocks = plan["blocks"]
    require(isinstance(blocks, list) and len(blocks) >= 2, "Informe ao menos dois blocos.")
    authors = [label(b["author"], "author") for b in blocks]
    names = [label(b["id"], "id do bloco") for b in blocks]
    sequential = plan.get("sequential", False)
    require(type(sequential) is bool and sequential == (selected is not None),
            "Use --block somente em planos com sequential=true e indique a etapa atual.")
    require(not sequential or selected in names, "Etapa ausente do plano.")
    require(len(set(names)) == len(blocks) and len({a.casefold() for a in authors}) == len(blocks),
            "Cada bloco deve ter ID único e subagente distinto.")
    seen, batches = set(), set()
    parts = []
    for i, block in enumerate(blocks):
        reviewer = authors[(i + 1) % len(blocks)]
        require(isinstance(block["parts"], list) and block["parts"], "Bloco sem parcelas de cena.")
        for part in block["parts"]:
            files = [(path.parent / part[key]).resolve()
                     for key in ("dossier", "brief", "batch", "review")]
            require(destination not in files, "O recibo sobrescreveria uma entrada da rodada.")
            if sequential and i > names.index(selected):
                continue  # O dossiê futuro só será preparado após a gravação desta etapa.
            dossier, brief, batch, report = map(read_json, files)
            packet = review_packet(dossier, brief, batch)
            require(packet["batch_id"] not in batches, "batch_id repetido na rodada.")
            batches.add(packet["batch_id"])
            require(report["reviewer"] == reviewer and report["review_hash"] == packet["review_hash"],
                    f"Revisor ou versão do parecer incorreto em {names[i]}.")
            require(report["issues"] == [], "Resolva os achados e solicite nova revisão do pacote.")
            expected = {pack(line["id"]) for line in packet["lines"]}
            for keys in (part["ids"], report["evaluated_ids"]):
                require(isinstance(keys, list) and len(keys) == len(expected)
                        and {pack(k) for k in keys} == expected,
                        f"Escopo ou revisão incompleta, duplicada ou excedente em {names[i]}.")
            scoped = {(packet["scene_id"], key) for key in expected}
            require(not seen.intersection(scoped), "Uma ocorrência foi atribuída a mais de um bloco.")
            seen.update(scoped)
            trace = {"block_id": names[i], "author": authors[i], "reviewer": reviewer,
                     "review_hash": packet["review_hash"], "evaluated_ids": report["evaluated_ids"]}
            if dossier.get("context_spec", {}).get("review_protocol"):
                trace["report_hash"] = digest(report)
            if sequential:
                trace["previous_block"] = names[i-1] if i else None
            parts.append((dossier, brief, batch, trace))
    return parts


def run_round(cat, plan_file, write, output=None, block=None):
    """A transação da CLI inclui todos os lotes e seus recibos."""
    parts = checked_parts(plan_file, output, block)
    plans = []
    previous = {}
    for dossier, brief, batch, trace in parts:
        plan = plan_batch(cat, dossier, brief, batch, cross_review=trace)
        if block and trace["block_id"] != block:
            require(plan.receipt["replayed"], "Grave o bloco anterior antes de avançar na cadeia.")
            scene = dossier["scene_id"]
            if scene not in previous:
                previous[scene] = (cat.read_history(scene), {i["ref"] for i in open_issues(cat, scene)})
            history, critical = previous[scene]
            for key in trace["evaluated_ids"]:
                h = history.get(pack(key))
                row = cat.linked(key, scene)
                same_decision = h and h["batch"] == batch["batch_id"]
                if h and not same_decision and h["status"] in ("approved", "verified_lqa"):
                    # Uma aprovação posterior do mesmo texto preserva a revisão da versão original.
                    same_decision = cat.conn.execute(
                        """SELECT 1 FROM ce_history WHERE project=? AND scene=? AND ref=? AND batch=?
                           AND source_hash=? AND text=?""",
                        (cat.project,scene,pack(key),batch["batch_id"],h["source_hash"],h["text"])).fetchone()
                require(same_decision and current(cat, row, h)
                        and cat.eligible(row) and pack(key) not in critical,
                        f"Reconfira a decisão anterior e sua revisão cruzada em {key}.")
            continue
        plans.append(plan)
    receipts = [finish_batch(cat, plan, write) for plan in plans]
    return {"blocks": len({p.receipt["cross_review"]["block_id"] for p in plans}),
            "decisions": sum(r["decisions"] for r in receipts), "preview": not write, "receipts": receipts}
