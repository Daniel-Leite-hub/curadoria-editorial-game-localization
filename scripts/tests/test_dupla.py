"""Testes offline do modo opcional. Nunca iniciar um provedor real."""
import json
from pathlib import Path
import sys
import tempfile
import os
import uuid
import shutil
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import dupla


class TestDupla(unittest.TestCase):
    def setUp(self):
        base = Path(os.environ.get("CURADORIA_TEST_TMP", tempfile.gettempdir())).resolve()
        self.root = base / ("dupla-teste-" + uuid.uuid4().hex)
        self.root.mkdir()
        self.addCleanup(shutil.rmtree, self.root)
        self.rows = [dict(id=[n], original=ja, runtime_text=rt, eligible=True)
                     for n, ja, rt in [(1,"ブレイド","A Blade"), (2,"秘密","[ML:undisp ]Oof!"),
                                       (3,"[ML:undisp ]ああっ","Ah!\nHey!")]]
        self.d = dict(scene_id="B", scene_version="1", languages={"primary":"ja"},
                      block_entries=self.rows, secret="NOT_SHARED")
        self.rules = dict(terms={"ブレイド":{"pt":"Blade","gender":"f"}})
        self.rows[0]["automatic"] = "NOT_SHARED"
        self.pairs = [[1,"Uma Blade"],[3,"Ah!\nEi!"]]
        self.mock = patch.object(dupla, "request", return_value=dict(
            response=json.dumps(self.pairs), usage={"total_tokens":12}))
        self.call = self.mock.start()
        self.addCleanup(self.mock.stop)

    def run_mode(self, send=True, batch=None):
        return dupla.execute(self.d, self.rules, self.root, send, batch)

    def test_local(self):
        self.run_mode(False)
        self.call.assert_not_called()
        data = dupla.read_json(self.root/"pedido.json")["prompt"]
        for private in ("NOT_SHARED","秘密","Oof!", "Hey!"):
            self.assertNotIn(private, data)
        self.assertIn("ああっ", data)
        self.assertIn('"Blade","f"', data)

    def test_reuse(self):
        self.run_mode()
        self.run_mode()
        self.assertEqual(self.call.call_count, 1)
        result = dupla.read_json(self.root/"gemini.json")["gemini"]
        self.assertEqual(result[1]["text"],"[ML:undisp ]Oof!")
        self.assertFalse(result[2]["literal"])

    def test_source_change(self):
        self.run_mode()
        self.rows[0]["original"] += "！"
        with self.assertRaises(ValueError):
            self.run_mode()
        self.assertEqual(self.call.call_count, 1)

    def test_no_retry(self):
        self.call.side_effect = ValueError("cota")
        with self.assertRaises(ValueError):
            self.run_mode()
        with self.assertRaises(FileExistsError):
            self.run_mode()
        self.assertEqual(self.call.call_count, 1)

    def test_compare(self):
        self.run_mode()
        batch = dict(scene_id="B", scene_version="1", decisions=[
            dict(id=[i],text=v) for i,v in enumerate(["Um Blade","Ah!","Ah!\nEi!"],1)])
        self.run_mode(False,batch)
        result = dupla.read_json(self.root/"comparacao.json")
        self.assertTrue(result["gpt"][0]["warnings"])
        self.assertEqual(result["restored_gpt"],[2])
        self.assertEqual(result["differences"],[[1]])
        self.assertEqual(self.call.call_count,1)

    def test_order(self):
        for invalid in [self.pairs[::-1], self.pairs[:1], self.pairs*2, [[1,""],self.pairs[1]]]:
            with self.assertRaises(ValueError):
                dupla.validate(self.rows,{2:"literal"},invalid,{})

    def test_controls(self):
        for bad in ["Ah! Ei!", "Ah!\n", "Ah!\n[ML:undisp ]Ei!", "Ah!\n[VAR]Ei!"]:
            with self.assertRaises(ValueError):
                dupla.validate(self.rows,{2:"literal"},[self.pairs[0],[3,bad]],{})

    def test_selection(self):
        self.rules["ids"] = [[2]]
        self.run_mode()
        self.call.assert_not_called()

    def test_missing(self):
        self.rows[2]["missing_primary"] = True
        with self.assertRaises(ValueError):
            self.run_mode()
        self.call.assert_not_called()

    def test_guard(self):
        path = self.root/".gemini/config/config.json"
        for settings in [{},{"useAiCredits":True},{"useAiCredits":False,"enableAdc":True}]:
            dupla.write_json(path,dict(userSettings=settings))
            with self.assertRaises(ValueError):
                dupla.guard(self.root,{})
        dupla.write_json(path,dict(userSettings={"useAiCredits":False}))
        dupla.guard(self.root,{})
        with self.assertRaises(ValueError):
            dupla.guard(self.root,{"GEMINI_API_KEY":"fake"})

    def test_alert(self):
        terms = {"負荷":{"pt":"carga","avoid":["sobrecarga"]}}
        rows = dupla.validate(self.rows,{2:"literal"},[[1,"sobrecarga"], self.pairs[1]],terms)
        self.assertTrue(rows[0]["warnings"])
