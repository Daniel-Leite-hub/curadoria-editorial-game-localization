"""Exercício offline da CLI 7.2 com dois autores simulados e uma cena do catálogo de exemplo."""
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
from contextlib import closing
from pathlib import Path

DEMO = Path(__file__).resolve().parent
CLI = DEMO.parent / "scripts" / "curadoria.py"
SOURCE = DEMO / "catalogo_demo.sqlite"
SCENE = "SCN_01_EMBOSCADA"


def read(path):
    return path.read_text(encoding="utf-8")


def run(folder):
    db = folder / "review.sqlite"

    def save(name, content):
        (folder / name).write_text(json.dumps(content, ensure_ascii=False, indent=2), encoding="utf-8")

    def cli(*args, expected=0, source=db):
        proc = subprocess.run([sys.executable, "-B", str(CLI), "--db", str(source), *args],
                              cwd=folder, capture_output=True, text=True, encoding="utf-8",
                              env={**os.environ, "PYTHONIOENCODING":"utf-8"})
        if proc.returncode != expected:
            raise RuntimeError(f"{args} retornou {proc.returncode}\n{proc.stderr}\n{proc.stdout}")
        return json.loads(proc.stdout) if proc.stdout else proc.stderr

    cli("backup", "--out", db.name, source=SOURCE)
    print("1. Cópia consistente do catálogo. Autores e pareceres simulados, sem serviços externos.")
    brief = json.loads(read(DEMO / "scene_brief_demo.json"))
    brief["scene_type"] = "plot_twist"
    for item in [brief["turning_point"], *brief["ja_en_divergence_watch"]]:
        item["line_id"] = [SCENE, item["line_id"]]
    decisions = json.loads(read(DEMO / "sublote_aprovado_demo.json"))["decisions"]
    by_id = {item["id"]:item for item in decisions}
    plan = {"sequential":True, "blocks":[]}
    for name, author, keys in (("B01","Ana",[101,102,103]), ("B02","Beto",[104,105,106])):
        part = {field:f"{name}-{field}.json" for field in ("batch","brief","dossier","review")}
        part["ids"] = [[SCENE, k] for k in keys]
        plan["blocks"].append({"id":name,"author":author,"parts":[part]})
    save("plan.json", plan)
    for i, block in enumerate(plan["blocks"]):
        part = block["parts"][0]
        name = block["id"]
        cli("prepare", "--scene", SCENE, "--mode", "direct", "--out", part["dossier"], "--template", "template.json")
        batch = json.loads(read(folder / "template.json"))
        brief["scene_version"] = batch["scene_version"]
        save(part["brief"], brief)
        batch["batch_id"] = f"demo-{name}"
        batch["decisions"] = [d for d in batch["decisions"] if d["id"] in part["ids"]]
        for d in batch["decisions"]:
            candidate = by_id[d["id"][1]]
            d.update(action="pending_ingame" if candidate["action"]=="pending_ingame" else "propose",
                     text=candidate["approved_text"], note=candidate["note"])
        save(part["batch"], batch)
        cli("review-block", "--dossier", part["dossier"], "--brief", part["brief"],
            "--batch", part["batch"], "--out", "packet.json")
        packet = json.loads(read(folder / "packet.json"))
        assert all("current" not in row and "editorial" not in row and "note" not in row for row in packet["lines"])
        review = {"reviewer":plan["blocks"][1-i]["author"], "review_hash":packet["review_hash"],
                  "evaluated_ids":[row["id"] for row in packet["lines"]], "issues":[]}
        flags = ("--plan","plan.json","--block",name)
        if i == 0:
            save(part["review"], dict(review, reviewer=block["author"]))
            assert "Revisor" in cli("check-blocks", *flags, expected=2)
            print("2. Autorrevisão recusada antes da gravação.")
        save(part["review"], review)
        preview = cli("check-blocks", *flags)
        assert preview["preview"] and preview["decisions"] == 3
        receipt = cli("apply-blocks", *flags)
        assert not receipt["receipts"][0]["replayed"]
        replay = cli("apply-blocks", *flags)
        assert replay["receipts"][0]["replayed"]
        print(f"{i+3}. {name} escrito por {block['author']}, revisado por {review['reviewer']}. "
              "Três decisões gravadas. Repetição sem duplicação.")

    pending = cli("close", "--scene", SCENE, expected=1)
    assert pending["mqm_required"] and not pending["mqm_current"]
    print("5. Cena capital bloqueada até a auditoria MQM independente.")
    cli("mqm-input","--scene",SCENE,"--out","blind.json")
    blind = json.loads(read(folder / "blind.json"))
    save("mqm.json", {"scene_id":SCENE, "review_hash":blind["review_hash"], "review_type":"independent",
                      "reviewer":"auditor-simulado", "evaluated_ids":[r["id"] for r in blind["lines"]], "issues":[]})
    cli("mqm-report","--report","mqm.json","--record")
    closed = cli("close","--scene",SCENE,"--level","decisions")
    assert closed["mqm_current"] and closed["decisions_complete"] and not closed["approvals_complete"]
    assert closed["counts"]["proposed"] == 5 and closed["pending"][0]["id"] == [SCENE,106]
    with closing(sqlite3.connect(db.as_uri()+"?mode=ro", uri=True)) as conn:
        assert conn.execute("SELECT count(*) FROM ce_history").fetchone()[0] == 6
        assert conn.execute("SELECT count(*) FROM entries WHERE scene_id=? AND approved_text<>''",
                            (SCENE,)).fetchone()[0] == 0
        assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    print("6. MQM simulado concluído. Cinco propostas, uma pendência visual e zero aprovações novas.")


if __name__ == "__main__":
    before = hashlib.sha256(SOURCE.read_bytes()).digest()
    with tempfile.TemporaryDirectory(prefix="curadoria-review-") as tmp:
        run(Path(tmp))
    assert hashlib.sha256(SOURCE.read_bytes()).digest() == before
