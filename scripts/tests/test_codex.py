"""Exercita a CLI pública, reabrindo o catálogo SQLite entre operações."""
import contextlib
import hashlib
import io
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest
import uuid
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))
from catalogo import read_json, write_json
from curadoria import main


class TestCatalogoCodex(unittest.TestCase):
    def setUp(self):
        self.base = Path(os.environ.get("CURADORIA_TEST_TMP", tempfile.gettempdir())).resolve()
        self.root = self.base / ("curadoria-teste-" + uuid.uuid4().hex)
        self.root.mkdir()
        self.addCleanup(self.cleanup_files)
        self.db = self.root / "catalogo.db"
        self.profile = read_json(SCRIPTS.parent / "profiles" / "entries.json")
        self.profile["columns"].update(locked="locked", kind="kind", draft="draft", automatic="automatic",
                                       speaker="speaker", links="links", duration="ms", runtime="text_en",
                                       approval_hash="approval_hash")
        self.profile["languages"]["runtime"] = "en"
        self.profile["validation"].update(duration_unit="ms", max_cps=17, bracket_tags="heuristic")
        self.save("perfil", self.profile)
        with contextlib.closing(sqlite3.connect(self.db)) as conn, conn:
            conn.execute("""CREATE TABLE entries (scene_id TEXT, id INTEGER, original TEXT, text_en TEXT,
                         approved_text TEXT, curation_status TEXT, locked INTEGER, kind TEXT, draft TEXT,
                         automatic TEXT, speaker INTEGER, links TEXT, ms INTEGER, text_es TEXT,
                         provider_raw TEXT, approval_hash TEXT, UNIQUE(scene_id,id))""")
            for scene, key in (("A", 1), ("A", 2), ("A", 3), ("B", 1)):
                old = "Texto anterior." if key != 3 else ""
                state = "approved_validated" if old else "unreviewed"
                hash_old = hashlib.sha256(old.encode()).hexdigest() if old else ""
                link = json.dumps([["B",1], ["A",1]]) if scene == "A" and key == 1 else ""
                conn.execute("INSERT INTO entries VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (
                    scene, key, "月", "Moon", old, state, 0, "dialogue", "DRAFT_SENSITIVE",
                    "MT_SENSITIVE", 0, link, 5000, "TERCEIRA_LINGUA", "RESPOSTA_BRUTA", hash_old))

    def cleanup_files(self):
        path = self.root.resolve()
        if path.parent == self.base and path.name.startswith("curadoria-teste-"):
            shutil.rmtree(path)

    def path(self, name):
        return self.root / (name + ".json")

    def save(self, name, obj):
        write_json(self.path(name), obj)

    def sql(self, statement, *params):
        with contextlib.closing(sqlite3.connect(self.db)) as conn, conn:
            return conn.execute(statement, params).fetchall()

    def cli(self, *args, expected=0):
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            result = main(["--db", str(self.db), "--profile", str(self.path("perfil")), *map(str,args)])
        self.assertEqual(result, expected, stderr.getvalue() + stdout.getvalue())
        return json.loads(stdout.getvalue()) if stdout.getvalue() else stderr.getvalue()

    def prepare(self, mode="review", context=None):
        flags = []
        if context:
            self.save("context", context)
            flags = ["--context", self.path("context")]
        self.cli("prepare", "--scene", "A", "--mode", mode, "--out", self.path("d"),
                 "--template", self.path("t"), *flags)
        self.dossier = read_json(self.path("d"))
        self.batch = read_json(self.path("t"))
        self.batch["batch_id"] = uuid.uuid4().hex
        self.brief = read_json(SCRIPTS.parent / "examples" / "brief.json")
        self.brief.update(scene_id="A", scene_version=self.dossier["scene_version"])
        self.brief["turning_point"]["line_id"] = ["A", 2]
        self.save("brief", self.brief)

    def decision(self, action="propose", text="Olha a lua.", key=1, **fields):
        item = self.batch["decisions"][key-1]
        return dict(item, action=action, text=text, **fields)

    def run_batch(self, items, *flags, command="apply", expected=0, **extra):
        payload = dict(self.batch, decisions=items, **extra)
        self.save("lote", payload)
        return self.cli(command, "--dossier", self.path("d"), "--brief", self.path("brief"),
                        "--batch", self.path("lote"), *flags, expected=expected)

    def packet(self):
        self.cli("mqm-input", "--scene", "A", "--out", self.path("mqm"))
        return read_json(self.path("mqm"))

    def report(self, packet, issues=None, **fields):
        return dict({"scene_id": "A", "review_hash": packet["review_hash"], "review_type":"human",
                     "evaluated_ids":[line["id"] for line in packet["lines"]], "issues":issues or []}, **fields)

    def review(self, report, *flags, expected=0):
        self.save("parecer", report)
        return self.cli("mqm-report", "--report", self.path("parecer"), *flags, expected=expected)

    def test_preview_and_replay_preserve_approved_and_other_scene(self):
        self.prepare()
        items = [self.decision()]
        self.assertTrue(self.run_batch(items, command="check")["preview"])
        self.assertFalse(self.sql("SELECT name FROM sqlite_master WHERE name LIKE 'ce_%'"))
        self.run_batch(items)
        self.assertTrue(self.run_batch(items)["replayed"])
        self.assertEqual(self.sql("SELECT count(*) FROM ce_history"), [(1,)])
        self.assertEqual(self.sql("SELECT approved_text,curation_status FROM entries WHERE id=1"),
                         [("Texto anterior.", "approved_validated")] * 2)
        self.run_batch([self.decision(text="Outra proposta.")], expected=2)
        self.prepare()
        self.run_batch([self.decision("approve")], expected=2)
        self.run_batch([self.decision("approve")], "--approve")
        self.assertEqual(self.sql("SELECT scene_id,approved_text FROM entries WHERE id=1 ORDER BY scene_id"),
                         [("A","Olha a lua."), ("B","Texto anterior.")])

    def test_marcador_aprovado_vazio_preservado_no_perfil_generico(self):
        self.sql("UPDATE entries SET approved_text='',approval_hash='' WHERE id=1")
        self.prepare()
        self.run_batch([self.decision()])
        self.assertEqual(self.sql("SELECT draft,approved_text,curation_status FROM entries WHERE scene_id='A' AND id=1"),
                         [("DRAFT_SENSITIVE","","approved_validated")])
        self.assertEqual(self.cli("status","--scene","A")["counts"]["proposed"], 1)

    def test_draft_without_native_approval(self):
        self.prepare()
        self.run_batch([self.decision(key=3)])
        self.assertEqual(self.sql("SELECT draft,approved_text,curation_status FROM entries WHERE id=3"),
                         [("Olha a lua.", "", "draft")])

    def test_direct_projection_and_verified_branches(self):
        self.prepare()
        self.run_batch([], glossary_delta={"terms":{"lua":{"source_ja":"月","source_es":"TERCEIRA_LINGUA",
                                                           "canonical_pt":"lua","draft":"DRAFT_SENSITIVE"}}})
        self.prepare("direct", {"lead_in":[["B",1]], "branches":[["B",1]], "evidence":"Destinos no roteiro."})
        data = json.dumps(self.dossier, ensure_ascii=False)
        for forbidden in ("DRAFT_SENSITIVE", "MT_SENSITIVE", "TERCEIRA_LINGUA", "RESPOSTA_BRUTA", '"current"'):
            self.assertNotIn(forbidden, data)
        self.assertEqual(self.dossier["block_entries"][0]["speaker"], "0")
        self.assertTrue(self.dossier["block_entries"][0]["_pins"])
        self.assertEqual(self.dossier["choice_links"][0]["to"], ["B",1])
        self.prepare("review")
        self.assertIn("MT_SENSITIVE", json.dumps(self.dossier))
        self.assertNotIn("RESPOSTA_BRUTA", json.dumps(self.dossier))
        self.save("context", {"branches":[["B",1]]})
        self.cli("prepare", "--scene","A","--context",self.path("context"),"--out", self.path("bad"), expected=2)

    def test_source_changes_invalidate_scene(self):
        for field in ("original", "text_en"):
            self.prepare()
            self.sql("UPDATE entries SET "+field+"="+field+"||'x' WHERE scene_id='A' AND id=2")
            self.run_batch([self.decision()], expected=2)
        self.assertFalse(self.sql("SELECT name FROM sqlite_master WHERE name='ce_history'"))

    def test_concurrent_editor_and_atomic_rollback(self):
        self.prepare()
        self.sql("UPDATE entries SET draft='Edição concorrente' WHERE scene_id='A' AND id=2")
        self.run_batch([self.decision(), self.decision(key=2)], expected=2)
        self.assertFalse(self.sql("SELECT name FROM sqlite_master WHERE name='ce_history'"))
        self.prepare()
        self.sql("""CREATE TRIGGER aborto BEFORE UPDATE OF approved_text ON entries WHEN NEW.id=2
                    BEGIN SELECT RAISE(ABORT,'falha de escrita simulada'); END""")
        self.run_batch([self.decision("approve"),self.decision("approve",key=2)], "--approve", expected=2)
        self.assertEqual(self.sql("SELECT approved_text FROM entries WHERE id=1 AND scene_id='A'"), [("Texto anterior.",)])
        self.assertFalse(self.sql("SELECT name FROM sqlite_master WHERE name='ce_batches'"))

    def test_duplicate_out_of_scope_and_locked(self):
        self.prepare()
        item = self.decision()
        self.run_batch([item,item], expected=2)
        self.run_batch([dict(item,id=["B",1])],expected=2)
        self.sql("UPDATE entries SET locked=1 WHERE scene_id='A' AND id=1")
        self.run_batch([item],expected=2)
        self.assertFalse(self.sql("SELECT name FROM sqlite_master WHERE name='ce_history'"))

    def test_deleted_or_reclassified_occurrence_shown_in_audit(self):
        self.prepare()
        self.run_batch([self.decision(),self.decision(key=2)])
        self.sql("DELETE FROM entries WHERE scene_id='A' AND id=1")
        self.sql("UPDATE entries SET locked=1 WHERE scene_id='A' AND id=2")
        self.assertCountEqual(self.cli("status","--scene","A")["stale"], [["A",1],["A",2]])
        self.sql("DELETE FROM entries WHERE scene_id='A'")
        self.assertCountEqual(self.cli("audit-canon",expected=1)["stale"], [["A",1],["A",2]])

    def test_brief_and_divergence_reference_real_occurrences(self):
        self.prepare()
        self.brief["turning_point"]["line_id"] = ["B",1]
        self.save("brief", self.brief)
        self.run_batch([self.decision()], expected=2)
        self.brief["turning_point"]["line_id"] = ["A",1]
        self.brief["ja_en_divergence_watch"] = [{"line_id":["B",1],"ja_nuance":"a","en_divergence":"b","pt_strategy":"c"}]
        self.save("brief",self.brief)
        self.run_batch([self.decision()],expected=2)

    def test_canonical_delta_cannot_erase_or_silently_replace_term(self):
        self.prepare()
        self.run_batch([],glossary_delta={"terms":{"Moon":{"canonical_pt":"Lua","source_ja":"月"}}})
        self.prepare()
        for value in ("Lua Cheia", "", None):
            self.run_batch([],glossary_delta={"terms":{"Moon":{"canonical_pt":value}}},expected=2)
        self.run_batch([],"--accept-canon-change",glossary_delta={"terms":{"Moon":{"canonical_pt":"Satélite"}},
                                                                "canon_change_reason":"Decisão editorial de teste."})
        self.cli("export-glossary","--out",self.path("glossario"))
        self.assertEqual(read_json(self.path("glossario"))["metadata"]["canon_change_log"][0]["old"], "Lua")
        self.assertEqual(self.cli("query-glossary","--query","Moon","--limit","1")["total_matches"],1)

    def test_missing_primary_and_lqa_transitions(self):
        self.sql("UPDATE entries SET original='' WHERE id=2")
        self.prepare()
        self.run_batch([self.decision(key=2)], expected=2)
        self.run_batch([self.decision("pending_source","",2,note="Falta a fonte da fala."),
                        self.decision("pending_ingame","",note="Verificar o referente em tela.")])
        self.prepare()
        self.run_batch([self.decision("approve","Texto anterior.")],"--approve",expected=2)
        self.run_batch([self.decision("resolve_lqa","Texto anterior.")],expected=2)
        evidence = {"scene_id":"A","build":"fixture","observation":"Observação simulada para testar o contrato."}
        self.run_batch([self.decision("resolve_lqa","Texto anterior.",3,evidence=evidence)],expected=2)
        self.run_batch([self.decision("resolve_lqa","Texto anterior.",evidence=evidence)])
        self.assertEqual(self.cli("status","--scene","A")["counts"]["verified_lqa"],1)
        self.cli("export-lqa","--scene","A","--out",self.path("lqa"))
        self.assertEqual(read_json(self.path("lqa"))["pending"],[])

    def test_mqm_rejects_unknown_ids_and_forged_runtime(self):
        self.sql("UPDATE entries SET text_en='Moon {player}' WHERE id=1")
        p = self.packet()
        self.review(self.report(p,evaluated_ids=[["B",1]]),expected=2)
        self.review(self.report(p,evaluated_lines_count=100),expected=2)
        issue = {"id":["A",1],"severity":"major","criterion":2,"mqm_category":"Markup/Tags",
                 "diagnosis":"Controle omitido.","original":"Fonte inventada.","proposed_text":"Lua."}
        self.review(self.report(p,[issue]),"--record",expected=2)
        self.assertFalse(self.sql("SELECT name FROM sqlite_master WHERE name='ce_reviews'"))

    def test_mqm_critical_persists_until_targeted_resolution(self):
        self.prepare()
        self.run_batch([self.decision("keep","",1),self.decision("keep","",2),self.decision(key=3)])
        p = self.packet()
        issue = {"id":["A",1],"severity":"CRITICAL","criterion":11,"mqm_category":"Accuracy/Spoiler-Ambiguity",
                 "diagnosis":"Ambiguidade comprometida.","proposed_text":"Olha a lua."}
        recorded = self.review(self.report(p,[issue]),"--record",expected=1)
        critical = recorded["open_critical"][0]["issue_id"]
        self.prepare()
        self.run_batch([self.decision("approve","Texto anterior.")],"--approve",expected=2)
        self.review(self.report(p),"--record",expected=1)
        self.cli("close","--scene","A","--level","decisions",expected=1)
        self.review(self.report(p,evaluated_ids=[["A",2]],resolutions=[{"issue_id":critical,"reason":"Revi."}]),
                    "--record",expected=2)
        self.review(self.report(p,resolutions=[{"issue_id":critical,"reason":"Reavaliação desta ocorrência."}]),"--record")
        self.cli("close","--scene","A","--level","decisions","--require-mqm")
        self.prepare()
        self.run_batch([self.decision(text="O luar apareceu.")])
        self.cli("close","--scene","A","--require-mqm",expected=1)

    def test_strict_terms_and_external_glossary_change(self):
        self.profile["validation"]["strict_terms"] = True
        self.save("perfil", self.profile)
        self.prepare()
        self.run_batch([], glossary_delta={"terms":{"lua":{"canonical_pt":"Lua", "source_ja":"月"}}})
        self.run_batch([self.decision(text="Olhe para o céu.")], command="check", expected=2)
        self.prepare()
        self.run_batch([self.decision(text="Olhe para o céu.")], command="check", expected=2)
        self.run_batch([self.decision(text="Olhe para a Lua.")], command="check")

    def test_invalid_output_is_rejected_before_writing(self):
        self.prepare()
        self.run_batch([self.decision()], "--out", self.root / "recibo.txt", expected=2)
        self.assertFalse(self.sql("SELECT name FROM sqlite_master WHERE name='ce_history'"))

    def test_mqm_threshold_replay_keeps_failure(self):
        p = self.packet()
        issue = {"id":["A",1],"severity":"minor","criterion":6,"mqm_category":"Fluency/Grammar","diagnosis":"Concordância."}
        report = self.report(p,[issue])
        self.review(report,"--record","--max-penalty-100","0",expected=1)
        self.assertTrue(self.review(report,"--record","--max-penalty-100","0",expected=1)["penalty_failed"])
        self.review(report,"--record","--max-penalty-100","100")

    def test_runtime_cps_and_accessible_track(self):
        self.sql("UPDATE entries SET text_en='Moon {player}',ms=100 WHERE id=1")
        self.prepare()
        self.run_batch([self.decision(text="Lua.")],expected=2)
        text = "É você, {player}."
        result = self.run_batch([self.decision(text=text)],command="check")
        self.assertIn("[CPS]", str(result["warnings"]))
        self.profile["validation"]["strict_cps"] = True
        self.save("perfil", self.profile)
        self.prepare()
        self.run_batch([self.decision(text=text)],command="check",expected=2)
        self.profile["validation"].update(strict_cps=False,sdh_kinds=["sdh"])
        self.save("perfil",self.profile)
        self.prepare()
        self.run_batch([self.decision(text="(risos)",key=2)],command="check",expected=2)
        self.sql("UPDATE entries SET kind='sdh' WHERE id=2")
        self.prepare()
        self.run_batch([self.decision(text="(risos)",key=2)],command="check")

    def test_schema_guard_and_consistent_wal_backup(self):
        self.profile["columns"]["draft"] = "original"
        self.save("perfil",self.profile)
        self.cli("status","--scene","A",expected=2)
        with contextlib.closing(sqlite3.connect(self.db)) as writer:
            writer.execute("PRAGMA journal_mode=WAL")
            writer.execute("UPDATE entries SET original='dados no WAL' WHERE id=2")
            writer.commit()
            target = self.root / "backup.db"
            self.cli("backup","--out",target)
            with contextlib.closing(sqlite3.connect(target)) as dst:
                self.assertEqual(dst.execute("SELECT original FROM entries WHERE id=2").fetchone()[0], "dados no WAL")
                self.assertEqual(dst.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.cli("backup","--out",target,expected=2)
