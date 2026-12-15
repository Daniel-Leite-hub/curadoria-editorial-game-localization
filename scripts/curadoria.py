"""Curadoria editorial por perfil SQLite, com revisão cruzada e histórico. Python 3.10+."""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

from catalogo import Catalog, backup, open_db, read_json, require, write_json
from blocos import review_packet, run_round
from cena import memory, prepare, validate_brief, verify_dossier
from fluxo import apply_batch, audit_canon, mqm_packet, mqm_report, status
from gerenciador_spotlight import consultar_glossario_mestre
from validador_editorial import VERSION, configurar_saida_utf8


def parser():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--version", action="version", version=f"%(prog)s {VERSION}")
    p.add_argument("--db", required=True, help="Catálogo SQLite existente")
    p.add_argument("--profile", default="entries", help="Perfil JSON, entries ou artonelico")
    p.add_argument("--studio-root", help="Pasta confiável que contém artonelico_tool")
    cmds = p.add_subparsers(dest="cmd", required=True)
    cmds.add_parser("backup", help="Cópia consistente do catálogo, inclusive em WAL").add_argument("--out", required=True)
    scene = cmds.add_parser("prepare", help="Gerar dossiê e, opcionalmente, modelo de lote")
    scene.add_argument("--scene", required=True)
    scene.add_argument("--mode", choices=("direct","review"), default="direct")
    scene.add_argument("--context", help="JSON de vínculos de contexto confirmados")
    scene.add_argument("--template", help="Destino JSON do modelo de lote")
    scene.add_argument("--out", required=True)
    brief = cmds.add_parser("validate-brief")
    brief.add_argument("--dossier", required=True)
    brief.add_argument("--brief", required=True)
    packet = cmds.add_parser("review-block", help="Preparar revisão cruzada antes da gravação")
    for field in ("dossier", "brief", "batch", "out"):
        packet.add_argument("--" + field, required=True)
    for name in ("check-blocks", "apply-blocks"):
        sub = cmds.add_parser(name, help="Conferir ou gravar uma rodada com revisão cruzada")
        sub.add_argument("--plan", required=True)
        sub.add_argument("--block", help="Etapa atual de um plano narrativo sequencial")
        sub.add_argument("--out")
    for name in ("check","apply"):
        sub = cmds.add_parser(name)
        sub.add_argument("--dossier", required=True)
        sub.add_argument("--brief", required=True)
        sub.add_argument("--batch", required=True)
        sub.add_argument("--approve", action="store_true", help="Permitir as aprovações solicitadas no lote")
        sub.add_argument("--accept-canon-change", action="store_true")
        sub.add_argument("--out")
    for name in ("status","close","export-lqa","mqm-input"):
        sub = cmds.add_parser(name)
        sub.add_argument("--scene", required=True)
        sub.add_argument("--out", required=name in ("export-lqa","mqm-input"))
        if name == "close":
            sub.add_argument("--level", choices=("decisions","approved"), default="decisions")
            mqm_policy = sub.add_mutually_exclusive_group()
            mqm_policy.add_argument("--require-mqm", action="store_true")
            mqm_policy.add_argument("--waive-mqm", help="Dispensa expressa do usuário para esta conferência")
    mqm = cmds.add_parser("mqm-report")
    mqm.add_argument("--report", required=True)
    mqm.add_argument("--record", action="store_true")
    mqm.add_argument("--max-penalty-100", type=float)
    mqm.add_argument("--out")
    audit = cmds.add_parser("audit-canon")
    audit.add_argument("--scene")
    audit.add_argument("--out")
    lookup = cmds.add_parser("query-glossary")
    lookup.add_argument("--query", required=True)
    lookup.add_argument("--section", choices=("all","terms","characters","leitmotivs"), default="all")
    lookup.add_argument("--limit", type=int, default=20)
    cmds.add_parser("export-glossary").add_argument("--out", required=True)
    return p


def template(dossier):
    return {"batch_id": "", "scene_id": dossier["scene_id"], "scene_version": dossier["scene_version"],
            "decisions": [{"id":e["id"], "expected":e["expected"], "action":"", "text":"", "note":""}
                          for e in dossier["block_entries"] if e["eligible"]]}


def dispatch(cat, a):
    command = a.cmd
    if command in ("check-blocks", "apply-blocks"):
        return run_round(cat, a.plan, write=command == "apply-blocks", output=a.out, block=a.block), True
    if command == "review-block":
        dossier, brief, batch = read_json(a.dossier), read_json(a.brief), read_json(a.batch)
        packet = review_packet(dossier, brief, batch)
        apply_batch(cat, dossier, brief, batch, write=False)
        return packet, True
    if command == "prepare":
        dossier, _ = prepare(cat, a.scene, a.mode, read_json(a.context) if a.context else None)
        if a.template:
            write_json(a.template, template(dossier))
        return dossier, True
    if command == "validate-brief":
        fresh, _ = verify_dossier(cat, read_json(a.dossier))
        validate_brief(read_json(a.brief), fresh)
        return {"valid": True, "scene_id": fresh["scene_id"]}, True
    if command in ("check","apply"):
        report = apply_batch(cat, read_json(a.dossier), read_json(a.brief), read_json(a.batch),
                             write=command == "apply", approve=a.approve, accept_canon=a.accept_canon_change)
        return report, True
    if command in ("status","close","export-lqa"):
        report = status(cat, a.scene, getattr(a,"require_mqm",False), getattr(a,"waive_mqm",None))
        if command == "export-lqa":
            return {"scene_id": a.scene, "pending": [p for p in report["pending"] if p["status"] == "pending_ingame"]}, True
        if command == "close":
            audit = audit_canon(cat, a.scene)
            report["term_findings"] = audit["term_findings"]
            strict = cat.profile.get("validation", {}).get("strict_terms")
            complete = report["approvals_complete"] if a.level == "approved" else report["decisions_complete"]
            return report, complete and not (strict and audit["term_findings"])
        return report, True
    if command == "mqm-input":
        return mqm_packet(cat, a.scene), True
    if command == "mqm-report":
        result = mqm_report(cat, read_json(a.report), a.record, a.max_penalty_100)
        return result, not (result["open_critical"] or result.get("penalty_failed"))
    if command == "audit-canon":
        result = audit_canon(cat, a.scene)
        return result, not (result["stale"] or result["term_findings"])
    glossary = memory(cat)
    if command == "export-glossary":
        return glossary, True
    require(a.limit > 0, "O limite da consulta deve ser positivo.")
    return consultar_glossario_mestre(glossary, a.query, a.section, a.limit), True


def main(argv=None):
    configurar_saida_utf8()
    a = parser().parse_args(argv)
    try:
        profile_path = (Path(__file__).resolve().parents[1] / "profiles" / (a.profile+".json")
                        if a.profile in ("artonelico","entries") else Path(a.profile))
        inputs = [a.db, profile_path, *(v for k,v in vars(a).items() if k in ("dossier","batch","brief","report","context","plan") and v)]
        outputs = [Path(v).resolve() for k,v in vars(a).items() if k in ("out","template") and v]
        require(len(set(outputs)) == len(outputs) and not set(outputs).intersection(Path(v).resolve() for v in inputs),
                "Escolha arquivos de saída distintos das entradas.")
        if a.cmd != "backup":
            require(all(path.suffix.lower() == ".json" for path in outputs), "As saídas de dados devem usar .json.")
        if a.cmd == "backup":
            print(json.dumps(backup(a.db, a.out), ensure_ascii=False))
            return 0
        write = a.cmd in ("apply", "apply-blocks") or (a.cmd == "mqm-report" and a.record)
        with closing(open_db(a.db, write=write)) as conn, conn:
            conn.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            cat = Catalog(conn, a.db, read_json(profile_path), a.studio_root)
            result, ok = dispatch(cat, a)
        if getattr(a, "out", None):
            write_json(a.out, result)
            print(json.dumps({"output":str(Path(a.out).resolve()),"passed":bool(ok)}, ensure_ascii=False))
        else:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if ok else 1
    except (ValueError, OSError, sqlite3.Error, KeyError, TypeError, ImportError) as exc:
        print(f"Curadoria: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
