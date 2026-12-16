"""Revisão cruzada em uma cópia isolada usando apenas a CLI pública."""
import json
import unittest

import test_codex
from catalogo import read_json


class TestRodada(unittest.TestCase):
    def setUp(self):
        # Reutilize o catálogo de teste sem herdar a suíte de outro caso.
        fx = self.fx = test_codex.TestCatalogoCodex()
        self.addCleanup(fx.doCleanups)
        fx.setUp()
        fx.prepare()
        self.blocks = []
        for i in (1, 2):
            self.add_block(i, i)
        self.plan = {"blocks": self.blocks}
        self.write_plan()

    def add_block(self, i, key, suffix=""):
        fx = self.fx
        batch = dict(fx.batch, batch_id=f"lote-{i}", decisions=[fx.decision(key=key)])
        fx.save("d"+suffix, fx.dossier)
        fx.save("brief"+suffix, fx.brief)
        fx.save(f"lote{i}", batch)
        fx.cli("review-block", "--dossier", fx.path("d"+suffix), "--brief", fx.path("brief"+suffix),
               "--batch", fx.path(f"lote{i}"), "--out", fx.path(f"pacote{i}"))
        packet = read_json(fx.path(f"pacote{i}"))
        self.assertNotIn("DRAFT_SENSITIVE", json.dumps(packet))
        self.assertNotIn("current", packet["lines"][0])
        fx.save(f"parecer{i}", {"reviewer": f"agente-{3-i}", "review_hash":packet["review_hash"],
                               "evaluated_ids":[["A", key]], "issues":[]})
        self.blocks.append({"id":f"B{i}", "author":f"agente-{i}", "parts":[
            {"ids":[["A",key]],"dossier":f"d{suffix}.json","brief":f"brief{suffix}.json",
             "batch":f"lote{i}.json","review":f"parecer{i}.json"}]})

    def write_plan(self):
        self.fx.save("plano", self.plan)

    def change(self, name, **kw):
        self.fx.save(name, dict(read_json(self.fx.path(name)), **kw))

    def run_round(self, command="apply-blocks", expected=0, extra=()):
        return self.fx.cli(command, "--plan", self.fx.path("plano"), *extra, expected=expected)

    def blocked(self):
        self.run_round(expected=2)
        self.assertFalse(self.fx.sql("SELECT name FROM sqlite_master WHERE name='ce_batches'"))

    def test_previa_transacao_autoria_e_repeticao(self):
        self.assertTrue(self.run_round("check-blocks")["preview"])
        self.assertFalse(self.fx.sql("SELECT name FROM sqlite_master WHERE name='ce_history'"))
        result = self.run_round()
        self.assertEqual((result["blocks"],result["decisions"]), (2,2))
        receipts = self.fx.sql("SELECT result FROM ce_batches ORDER BY id")
        self.assertEqual([json.loads(r[0])["cross_review"]["reviewer"] for r in receipts], ["agente-2","agente-1"])
        self.assertTrue(all(r["replayed"] for r in self.run_round()["receipts"]))
        self.assertEqual(self.fx.sql("SELECT count(*) FROM ce_history"), [(2,)])

    def test_auditor_distinto_do_revisor_cruzado(self):
        self.run_round()
        f = self.fx
        report = f.report(f.packet(), evaluated_ids=[["A",1]], reviewer="AGENTE-2", review_type="independent")
        f.review(report, "--record", expected=2)
        f.review(dict(report, reviewer="auditor"), "--record")

    def test_autorrevisao_ou_autor_repetido(self):
        self.change("parecer1", reviewer="agente-1")
        self.blocked()
        self.change("parecer1", reviewer="agente-2")
        self.blocks[1]["author"] = "agente-1"
        self.write_plan()
        self.blocked()

    def test_parecer_incompleto_ou_achado_aberto(self):
        for ids in ([], [["A",1],["A",1]], [["B",1]]):
            self.change("parecer1", evaluated_ids=ids)
            self.blocked()
        self.change("parecer1", evaluated_ids=[["A",1]], issues=[{"id":["A",1], "diagnosis":"Rever."}])
        self.blocked()
        self.fx.path("parecer1").unlink()
        self.blocked()

    def test_mudanca_apos_parecer(self):
        batch = read_json(self.fx.path("lote2"))
        batch["decisions"][0]["text"] = "Texto diferente."
        self.fx.save("lote2",batch)
        self.blocked()

    def test_pacote_nao_repassa_fonte_alterada_ao_revisor(self):
        fx = self.fx
        dossier = read_json(fx.path("d"))
        dossier["block_entries"][0]["original"] = "Texto substituído fora do catálogo."
        fx.save("alterado",dossier)
        fx.cli("review-block","--dossier",fx.path("alterado"),"--brief",fx.path("brief"),
               "--batch",fx.path("lote1"),"--out",fx.path("pacote_adulterado"),expected=2)
        self.assertFalse(fx.path("pacote_adulterado").exists())

    def test_plano_nao_pode_sobrepor_arquivos(self):
        before = self.fx.path("parecer1").read_bytes()
        self.run_round(expected=2, extra=("--out", self.fx.path("parecer1")))
        self.assertEqual(self.fx.path("parecer1").read_bytes(), before)

    def test_escopo_divergente_e_ids_sobrepostos(self):
        self.blocks[1]["parts"][0]["ids"] = [["A",3]]
        self.write_plan()
        self.blocked()
        self.blocks.pop()
        self.add_block(2,1)
        self.write_plan()
        self.blocked()

    def test_comandos_privilegiados_bloqueados(self):
        for action in ("approve", "resolve_lqa"):
            self.change("lote1", decisions=[self.fx.decision(action)])
            self.fx.cli("review-block","--dossier",self.fx.path("d"),"--brief",self.fx.path("brief"),
                        "--batch",self.fx.path("lote1"),"--out",self.fx.path("invalido"),expected=2)
        self.change("lote1", decisions=[self.fx.decision()], glossary_delta={"terms":{}})
        self.blocked()

    def test_falha_no_segundo_lote_reverte_os_dois(self):
        self.fx.sql("UPDATE entries SET approved_text='',curation_status='draft' WHERE scene_id='A' AND id IN (1,2)")
        self.fx.prepare()
        self.blocks.clear()
        self.add_block(1,1)
        self.add_block(2,2)
        self.write_plan()
        self.fx.sql("""CREATE TRIGGER falha BEFORE UPDATE OF draft ON entries WHEN NEW.id=2
                       BEGIN SELECT RAISE(ABORT,'falha simulada'); END""")
        self.assertIn("falha simulada",self.run_round(expected=2))
        self.assertEqual(self.fx.sql("SELECT draft FROM entries WHERE scene_id='A' AND id=1"),[("DRAFT_SENSITIVE",)])
        self.assertFalse(self.fx.sql("SELECT name FROM sqlite_master WHERE name='ce_history'"))

    def test_revisao_desatualizada_por_edicao_externa(self):
        self.fx.sql("UPDATE entries SET draft='Concorrente' WHERE scene_id='A' AND id=2")
        self.blocked()

    def test_tres_autores_em_ciclo(self):
        self.add_block(3,3)
        self.change("parecer2",reviewer="agente-3")
        self.change("parecer3",reviewer="agente-1")
        self.write_plan()
        self.assertEqual(self.run_round()["decisions"],3)
        self.assertEqual(self.fx.sql("SELECT draft FROM entries WHERE id=3"),[("Olha a lua.",)])

    def test_autor_de_bloco_nao_assina_auditoria_independente_da_propria_fala(self):
        self.run_round()
        fx = self.fx
        packet = fx.packet()
        for reviewer in (None, "agente-1", " Agente-2 "):
            report = fx.report(packet, review_type="independent")
            if reviewer:
                report["reviewer"] = reviewer
            self.assertIn("distinto", fx.review(report, "--record", expected=2))
        fx.review(fx.report(packet, review_type="independent", reviewer="auditor"), "--record")

    def test_historia_sequencial_exige_gravacao_e_novo_dossie(self):
        self.plan["sequential"] = True
        self.write_plan()
        first, second = ("--block","B1"), ("--block","B2")
        self.blocked()
        self.run_round("check-blocks", extra=first)
        self.run_round(expected=2, extra=second)
        self.assertEqual(self.run_round(extra=first)["decisions"],1)
        self.assertIn("dossiê", self.run_round(expected=2, extra=second))
        # Preserve os arquivos de B1. A segunda etapa usa o estado posterior a B1.
        prior = self.fx.dossier
        self.fx.prepare()
        self.fx.save("d",prior)
        self.blocks.pop()
        self.add_block(2,2,"2")
        self.write_plan()
        self.assertEqual(self.run_round("check-blocks", extra=second)["blocks"],1)
        self.assertEqual(self.run_round(extra=second)["decisions"],1)
        self.assertTrue(self.run_round(extra=second)["receipts"][0]["replayed"])
        self.assertEqual(self.fx.sql("SELECT count(*) FROM ce_history"), [(2,)])

    def test_dossie_futuro_ausente_e_edicao_externa_anterior(self):
        self.plan["sequential"] = True
        self.write_plan()
        report = read_json(self.fx.path("parecer2"))
        self.fx.path("parecer2").unlink()
        self.run_round(extra=("--block","B1"))
        self.fx.save("parecer2", report)
        self.fx.sql("UPDATE entries SET draft='Outra versão' WHERE scene_id='A' AND id=1")
        self.assertIn("anterior",self.run_round(expected=2,extra=("--block","B2")))
