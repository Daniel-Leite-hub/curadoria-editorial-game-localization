"""Integração opcional com o Studio real. Cada teste cria sua própria cópia SQLite."""
import hashlib
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest
import uuid
from contextlib import closing
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))
from catalogo import Catalog, backup, open_db, read_json
from cena import prepare
from fluxo import apply_batch


@unittest.skipUnless(os.environ.get("CURADORIA_ARTONELICO_CATALOGO") and os.environ.get("CURADORIA_ARTONELICO_STUDIO"),
                     "Integração requer uma cópia do catálogo e o código do Studio de Ar tonelico.")
class TestStudioArTonelico(unittest.TestCase):
    scene_id = "Event/58.evd"

    def setUp(self):
        base = Path(os.environ.get("CURADORIA_TEST_TMP", tempfile.gettempdir())).resolve()
        self.folder = base / ("curadoria-nativo-" + uuid.uuid4().hex)
        self.folder.mkdir()
        self.addCleanup(self.cleanup, base)
        self.db = self.folder / "clone.atproj"
        backup(os.environ["CURADORIA_ARTONELICO_CATALOGO"], self.db)
        self.conn = open_db(self.db, write=True)
        self.addCleanup(self.conn.close)
        self.cat = Catalog(self.conn, self.db, read_json(SCRIPTS.parent / "profiles" / "artonelico.json"),
                           os.environ["CURADORIA_ARTONELICO_STUDIO"])
        self.studio = self.cat.native()[0]

    def cleanup(self, base):
        if self.folder.resolve().parent == base and self.folder.name.startswith("curadoria-nativo-"):
            shutil.rmtree(self.folder)

    def row(self, index):
        return self.cat.linked([self.scene_id, index], self.scene_id)

    def batch(self, decisions, approve=False):
        with self.conn:
            self.conn.execute("BEGIN IMMEDIATE")
            dossier, _ = prepare(self.cat, self.scene_id, "review")
            brief = read_json(SCRIPTS.parent / "examples" / "brief.json")
            brief.update(scene_id=self.scene_id, scene_version=dossier["scene_version"])
            brief["turning_point"]["line_id"] = [self.scene_id, 3]
            by_index = {r["id"][1]: r for r in dossier["block_entries"]}
            items = [{"id":by_index[i]["id"],"expected":by_index[i]["expected"],"action":act,"text":text}
                     for i, act, text in decisions]
            batch = {"batch_id":uuid.uuid4().hex,"scene_id":self.scene_id,"scene_version":dossier["scene_version"],
                     "decisions":items}
            return apply_batch(self.cat, dossier, brief, batch, write=True, approve=approve)

    def test_rascunho_e_aprovacao_pelo_seletor_real(self):
        initial = self.row(0)
        self.studio.save_text(self.conn, initial["id"], initial["translation"], "Texto de ensaio.")
        self.batch([(0, "propose", "É... acho que tá difícil...")])
        draft = self.row(0)
        self.assertEqual(draft["review_status"], "draft")
        self.assertEqual(draft["reviewed"], "É... acho que tá difícil...")
        self.assertNotEqual(self.studio.select_final_text(draft)[1], "reviewed")
        self.batch([(0, "approve", draft["reviewed"])], approve=True)
        confirmed = self.row(0)
        self.assertEqual(self.studio.select_final_text(confirmed), (draft["reviewed"], "reviewed"))
        self.assertEqual(confirmed["review_origin"], "curadoria-codex")
        self.assertEqual(confirmed["reviewed_hash"], hashlib.sha256(draft["reviewed"].encode()).hexdigest())
        with closing(open_db(self.db)) as new_reader:
            self.assertEqual(new_reader.execute("SELECT review_origin FROM dialogues WHERE id=?", (confirmed["id"],)).fetchone()[0],
                             "curadoria-codex")

    def test_marcador_aprovado_sem_revisao_preserva_fallback_e_estado_bruto(self):
        self.scene_id = "Event/85.evd"
        # Reproduza o marcador legado na cópia, mesmo se o catálogo original já tiver sido saneado.
        self.conn.execute("UPDATE dialogues SET review_status='approved', reviewed='' WHERE id=?", (self.row(0)["id"],))
        before = self.row(0)
        self.assertEqual((before["review_status"], before["reviewed"]), ("approved", ""))
        exported = self.studio.select_final_text(before)
        self.assertEqual(exported[1], "automatic")
        self.batch([(0, "propose", "Ah... olha ali...")])
        self.assertEqual(self.row(0), before)
        self.assertEqual(self.studio.select_final_text(self.row(0)), exported)
        history = self.cat.read_history(self.scene_id)
        self.assertTrue(any(h["text"] == "Ah... olha ali..." and h["status"] == "proposed"
                            for h in history.values()))

    def test_erro_na_segunda_aprovacao_desfaz_commit_nativo_e_historico(self):
        lines = [(0,"propose","É... acho que tá difícil..."),(1,"propose","Sem MP, eu não consigo cantar...")]
        self.batch(lines)
        before = [self.row(i) for i in (0,1)]
        count = self.conn.execute("SELECT count(*) FROM ce_history").fetchone()[0]
        self.conn.execute("""CREATE TRIGGER falha_simulada BEFORE UPDATE OF review_status ON dialogues
                           WHEN NEW.event_file='Event/58.evd' AND NEW.entry_index=1
                           BEGIN SELECT RAISE(ABORT,'falha nativa simulada'); END""")
        with self.assertRaisesRegex(sqlite3.IntegrityError, "falha nativa simulada"):
            self.batch([(i,"approve",v) for i,_,v in lines], approve=True)
        self.assertEqual(before,[self.row(i) for i in (0,1)])
        self.assertEqual(self.conn.execute("SELECT count(*) FROM ce_history").fetchone()[0], count)
        self.assertEqual(self.conn.execute("PRAGMA integrity_check").fetchone()[0],"ok")
