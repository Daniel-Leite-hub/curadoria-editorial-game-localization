"""Protocolo 7.4. Todos os pareceres de teste usam material controlado."""
import unittest
from unittest.mock import patch

import test_integral
import calibrar
import revisao
from catalogo import digest, read_json
from validador_editorial import ecos_lexicais


class Revisao(unittest.TestCase):
    def start(self, text=None):
        fx = test_integral.TestIntegral()
        self.addCleanup(fx.doCleanups)
        fx.setUp()
        if text:
            fx.text = text
        fx.prepare()
        fx.run_cli("seal")
        return fx

    def test_eco_exibe_trecho_flexoes_contracoes_e_acento(self):
        text = calibrar.packet()["lines"][6]["pt_br"]
        alert, = ecos_lexicais(text)
        self.assertEqual(alert["words"], ["aquele", "naquela", "aquela"])
        self.assertTrue(alert["excerpt"] in text)
        self.assertTrue(ecos_lexicais("Àquelas alturas, aquilo era daquelas coisas."))
        self.assertTrue(ecos_lexicais("Esse? Nessa? Isso?"))
        self.assertFalse(ecos_lexicais("Esta pergunta está certa? Está."))
        self.assertFalse(ecos_lexicais("Esta " + "casa " * 10 + "desta rua é esta."))

    def test_eco_expressivo_mantido_com_justificativa(self):
        fx = self.start("É isso, isso, é isso mesmo!")
        r = fx.oral()
        fx.run_cli("record-review", 2)
        r["echo_decisions"] = [dict(id=i, decision="keep", reason="Ênfase do reencontro.")
                               for i in r["evaluated_ids"]]
        fx.f.save("oral", r)
        fx.run_cli("record-review")
        fx.run_cli("apply")

    def test_achado_preservado_idempotente_parecer_antigo_nao_libera(self):
        fx = self.start()
        f = fx.f
        r = fx.oral(issues=[dict(id=["A", 1], diagnosis="Transição truncada.")],
                    responses=[dict(decision="revise", reason="Completar a pergunta.")])
        fx.run_cli("record-review")
        fx.run_cli("record-review")
        self.assertFalse(read_json(f.path("receipt"))["complete"])
        fx.run_cli("review-block", 2)
        fx.batch["decisions"][0]["text"] += " E depois?"
        fx.run_cli("record-review", 2)
        fx.oral()
        fx.run_cli("record-review")
        fx.run_cli("apply")
        f.cli("review-history", "--scene", "A", "--out", f.path("history"))
        events = read_json(f.path("history"))["events"]
        self.assertEqual(len(events), 2)
        self.assertEqual(events[0]["payload"]["report"], r)
        self.assertTrue(events[1]["payload"]["complete"])
        f.sql("UPDATE ce_editorial_log SET payload='{}' WHERE seq=1")
        f.cli("review-history", "--scene", "A", "--out", f.path("history"), expected=2)

    def test_auditor_nao_pode_reescrever_leitura(self):
        fx = self.start()
        fx.oral()
        fx.run_cli("record-review")
        fx.run_cli("apply")
        first, packet = fx.blind()
        for edit in (dict(source_reading="Mudei depois."), dict(pt_br="Prévia."), dict(reviewer="LEITOR")):
            fx.f.save("initial", dict(first, **edit))
            fx.f.cli("mqm-input", "--scene", "A", "--reading", fx.f.path("initial"),
                     "--out", fx.f.path("blocked"), expected=2)
        self.assertFalse(fx.f.path("blocked").exists())
        self.assertTrue(packet["reading_stamp"])

    def test_explicitar_consulta_ou_inventar_fato(self):
        lines = calibrar.packet()["lines"][5:6]
        item = dict(id="c06", omission="ok", addition="explicit", intent="ok", source="お嬢様？",
                    pt="O que acha", effect="A interrogação consulta a interlocutora.")
        r = dict(evaluated_ids=["c06"], issues=[], fidelity=[item])
        revisao.fidelity(lines, r)
        for bad in (dict(source="偽"), dict(pt="Volto logo."), dict(effect=""), dict(addition="issue")):
            with self.assertRaises(ValueError):
                revisao.fidelity(lines, dict(r, fidelity=[dict(item, **bad)]))
        line = dict(id=1, primary="ああ　そうしよう", pt_br="É, vamos fazer isso. O Rex já contou tudo.")
        item = dict(id=1, omission="ok", addition="ok", intent="ok", source="そうしよう",
                    effect="A concordância não informa o que Rex já disse.")
        r = dict(evaluated_ids=[1], fidelity=[item], issues=[dict(id=1, mqm_category="Accuracy/Addition")])
        with self.assertRaises(ValueError):
            revisao.fidelity([line], r)
        item["addition"] = "issue"
        revisao.fidelity([line], r)

    def test_ancora_por_versao_sem_promocao_automatica(self):
        row = dict(id=["B",1], speaker="Nia", addressee="Rex", primary="何で", source_hash="v1", pt_br="Por quê?")
        entry = dict(id=["A",2], speaker="Nia")
        item = dict(row, version=digest(row), status="candidate")
        def bank():
            return revisao.voice_bank(None, dict(samples=[item]), [entry])
        with patch.object(revisao, "voice_example", return_value=row):
            self.assertFalse(bank()["validated"])
            item["status"] = "validated"
            with self.assertRaises(ValueError):
                bank()
            item.update(validated_by="Revisora", trait="Direta", evidence="何で", situation="Reencontro")
            self.assertEqual(bank()["validated"]["Nia"], [item])
            for field in ("version", "speaker", "primary", "pt_br", "addressee"):
                old = item[field]
                item[field] = "Outra"
                if field == "speaker":
                    self.assertFalse(bank()["validated"])
                else:
                    with self.assertRaises(ValueError):
                        bank()
                item[field] = old
            entry["id"] = row["id"]
            self.assertFalse(bank()["validated"])

    def test_escolha_sem_despacho_e_sem_modelo_nao_autorizado(self):
        select = revisao.select_auditor
        self.assertEqual(select("A", ["a","B","C"], ["a","C"]), dict(model="C", reread=False))
        self.assertEqual(select("A", ["a","B"], ["C"]), dict(model="inherit", reread=True))
        self.assertTrue(select("inherit", ["C"], ["C"])["reread"])
        self.assertEqual(revisao.model_policy(dict(review_type="human")), "human")

    def test_calibracao_sem_gabarito_no_pacote(self):
        p = calibrar.packet()
        self.assertTrue(all(set(x) == {"id","primary","support","pt_br"} for x in p["lines"]))
        r = dict(version=p["version"], reviewer="Auditor", model="A",
                 answers=[dict(id=i, label=label, reason="Ensaio.") for i, _, _, _, label in calibrar.CASES])
        self.assertEqual(calibrar.score(r)["correct"], 12)
        r["answers"][2]["label"] = "echo"
        self.assertEqual(calibrar.score(r)["false_positives"], 1)
        r["answers"].pop()
        with self.assertRaises(ValueError):
            calibrar.score(r)


if __name__ == "__main__":
    unittest.main()
