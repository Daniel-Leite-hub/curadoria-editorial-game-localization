"""Exercício offline da CLI 7.4.0 com autores, leitor de PT-BR e auditor simulados e uma cena do catálogo de exemplo."""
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

    profile = json.loads(read(DEMO.parent / "profiles" / "entries.json"))
    profile["columns"].update(speaker="speaker", addressee="addressee", duration="duration_ms")
    profile["validation"].update(duration_unit="ms", max_line_chars=42)
    save("profile.json", profile)

    def cli(*args, expected=0, source=db):
        proc = subprocess.run([sys.executable, "-B", str(CLI), "--db", str(source), "--profile", "profile.json", *args],
                              cwd=folder, capture_output=True, text=True, encoding="utf-8",
                              env={**os.environ, "PYTHONIOENCODING":"utf-8"})
        if proc.returncode != expected:
            raise RuntimeError(f"{args} retornou {proc.returncode}\n{proc.stderr}\n{proc.stdout}")
        return json.loads(proc.stdout) if proc.stdout else proc.stderr

    cli("backup", "--out", db.name, source=SOURCE)
    print("1. Cópia consistente do catálogo. Autores e pareceres simulados, sem serviços externos.")
    brief = json.loads(read(DEMO / "scene_brief_demo.json"))
    brief.update(scene_type="plot_twist", axis="dialogue", continuity_note="Abertura do recorte de ensaio.",
                 units=[{"ids": [[SCENE, k] for k in keys], "reading": reading} for keys, reading in (
                     ([101, 102], "A denúncia é interrompida e o guarda responde com urgência."),
                     ([103, 104], "As ordens de combate contrapõem urgência e cortesia."),
                     ([105, 106], "A promessa de resgate e o alívio da chegada mudam o tom."))])
    arcs = brief["character_arcs"]
    arcs["Mensageiro"] = {"incidental_reason": "Revela o mandante antes da interrupção."}
    arcs["Guarda"] = {"entry_state": "Em alerta", "exit_state": "Alívio", "knowledge": "Viu a chegada.",
                      "voice": "Resposta imediata e depois mais calorosa."}
    for name, target, voice in (("Aldric", "Bram e depois o aliado", "Ordem direta e promessa firme."),
                                ("Bram", "Aliado armado", "Cortesia sob pressão.")):
        arcs[name] = dict(arcs.pop(name.lower()), voice=voice, knowledge="Testemunhou a emboscada.")
        brief["interlocution_map"].append({"speaker": name, "direct_addressee": target,
                                          "gender_and_number": "Singular, sem pressupor gênero."})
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
        cli("prepare", "--scene", SCENE, "--mode", "direct", "--integral", "--out", part["dossier"], "--template", "template.json")
        batch = json.loads(read(folder / "template.json"))
        brief["scene_version"] = batch["scene_version"]
        brief["author"] = block["author"]
        save("reading.json", brief)
        cli("validate-brief", "--dossier", part["dossier"], "--brief", "reading.json")
        batch["batch_id"] = f"demo-{name}"
        batch["decisions"] = [d for d in batch["decisions"] if d["id"] in part["ids"]]
        for d in batch["decisions"]:
            candidate = by_id[d["id"][1]]
            d.update(action="pending_ingame" if candidate["action"]=="pending_ingame" else "propose",
                     text=candidate["approved_text"], note=candidate["note"])
        save(part["batch"], batch)
        cli("seal", "--dossier", part["dossier"], "--brief", "reading.json",
            "--batch", part["batch"], "--out", part["brief"])
        args = ("--dossier", part["dossier"], "--brief", part["brief"], "--batch", part["batch"])
        cli("oral-input", *args, "--out", "oral.json")
        oral = json.loads(read(folder / "oral.json"))
        save("oral-report.json", dict(reviewer="leitor-simulado", review_hash=oral["review_hash"],
             reading="A resposta curta contrasta com as ordens.", evaluated_ids=part["ids"], issues=[]))
        cli("record-review", *args, "--stage", "oral", "--report", "oral-report.json", "--out", "receipt.json")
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
        review["fidelity"] = [dict(id=k, omission="ok", addition="ok", intent="ok") for k in part["ids"]]
        save(part["review"], review)
        cli("record-review", *args, "--stage", "cross", "--report", part["review"], "--out", "receipt.json")
        preview = cli("check-blocks", *flags)
        assert preview["preview"] and preview["decisions"] == 3
        receipt = cli("apply-blocks", *flags)
        assert not receipt["receipts"][0]["replayed"]
        replay = cli("apply-blocks", *flags)
        assert replay["receipts"][0]["replayed"]
        print(f"{i+3}. {name} escrito por {block['author']}, revisado por {review['reviewer']}. "
              "Leitura oral e revisão cruzada registradas. Três decisões gravadas sem duplicação.")

    pending = cli("close", "--scene", SCENE, expected=1)
    assert pending["mqm_required"] and not pending["mqm_current"]
    print("5. Fechamento bloqueado até a auditoria MQM independente de toda a cena.")
    cli("export-fit", "--scene", SCENE, "--out", "fit.json")
    assert json.loads(read(folder / "fit.json"))["evaluated"] == 6
    cli("mqm-input", "--scene", SCENE, "--sources-only", "--out", "sources.json")
    sources = json.loads(read(folder / "sources.json"))
    assert all("pt_br" not in line for line in sources["lines"])
    save("reading-audit.json", dict(scene_id=SCENE, reviewer="auditor-simulado",
        source_hash=sources["source_hash"], source_reading="O corte interrompe a denúncia. A resposta de 102 é seca.",
        evaluated_ids=[r["id"] for r in sources["lines"]]))
    cli("mqm-input","--scene",SCENE,"--reading","reading-audit.json","--out","blind.json")
    blind = json.loads(read(folder / "blind.json"))
    save("mqm.json", {"scene_id":SCENE, "review_hash":blind["review_hash"], "review_type":"independent",
                      "source_hash":sources["source_hash"], "source_reading":"O corte interrompe a denúncia. A resposta de 102 é seca.",
                      "reading_stamp":blind["reading_stamp"],
                      "fidelity":[dict(id=r["id"], omission="ok", addition="ok", intent="ok") for r in blind["lines"]],
                      "coordination":{"reread":"Revisados o corte em 101 e a resposta de 102."},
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
    print("6. Leitura das fontes registrada antes da comparação com o PT-BR. MQM simulado concluído.")
    print("Cinco propostas, uma pendência visual e zero aprovações novas.")


if __name__ == "__main__":
    before = hashlib.sha256(SOURCE.read_bytes()).digest()
    with tempfile.TemporaryDirectory(prefix="curadoria-review-") as tmp:
        run(Path(tmp))
    assert hashlib.sha256(SOURCE.read_bytes()).digest() == before
