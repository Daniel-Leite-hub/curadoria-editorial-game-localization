"""Regressões do protocolo editorial na CLI instalada do Codex."""
import unittest

import test_codex


class TestRegras(unittest.TestCase):
    def setUp(self):
        fx = self.fx = test_codex.TestCatalogoCodex()
        self.addCleanup(fx.doCleanups)
        fx.setUp()

    def capital(self):
        f = self.fx
        f.prepare()
        f.save("brief", dict(f.brief, scene_type="prologo"))
        f.run_batch([f.decision(key=k) for k in (1,2,3)])
        return f.packet()

    def test_cena_capital_inclui_mqm_independente(self):
        f = self.fx
        p = self.capital()
        self.assertTrue(f.cli("close","--scene","A",expected=1)["mqm_required"])
        partial = f.report(p,evaluated_ids=[["A",1]])
        f.review(partial,"--record")
        f.cli("close","--scene","A",expected=1)
        f.review(f.report(p,review_type="self"),"--record")
        self.assertFalse(f.cli("close","--scene","A",expected=1)["mqm_current"])
        record = f.review(f.report(p,review_type="independent",reviewer="auditor",evaluated_word_count=999),"--record")
        self.assertEqual(record["metrics"]["evaluated_word_count"],9)
        self.assertTrue(f.cli("close","--scene","A")["mqm_current"])
        f.prepare()
        f.run_batch([f.decision(text="A lua surgiu.")])
        self.assertTrue(f.cli("close","--scene","A",expected=1)["mqm_required"])

    def test_dispensa_documentada_nao_quita_critico(self):
        f = self.fx
        p = self.capital()
        f.cli("close","--scene","A","--waive-mqm"," ",expected=2)
        waiver = ("close","--scene","A","--waive-mqm","Dispensa expressa para o ensaio")
        self.assertFalse(f.cli(*waiver)["mqm_required"])
        self.assertTrue(f.cli("status","--scene","A")["mqm_required"])
        issue = {"id":["A",1],"severity":"critical","criterion":11,"mqm_category":"Accuracy/Spoiler-Ambiguity",
                 "diagnosis":"Revela a identidade.","proposed_text":"Lá em cima."}
        f.review(f.report(p,[issue]),"--record",expected=1)
        issue_id = f.cli("status","--scene","A")["open_critical"][0]["issue_id"]
        f.review(f.report(p, review_type="self",resolutions=[{"issue_id":issue_id,"reason":"Revi."}]),
                 "--record",expected=2)
        self.assertTrue(f.cli(*waiver,expected=1)["open_critical"])

    def test_pendencias_sem_texto_nao_herdam_rascunho_em_mqm(self):
        f = self.fx
        f.sql("UPDATE entries SET original='' WHERE scene_id='A' AND id=3")
        f.prepare()
        f.run_batch([f.decision("pending_ingame","",1,note="Ver a cor do ícone."),
                     f.decision(key=2), f.decision("pending_source","",3,note="Buscar o original.")])
        p = f.packet()
        self.assertEqual(p["missing_ids"],[["A",1],["A",3]])
        self.assertEqual([r["id"] for r in p["lines"]],[["A",2]])
        f.review(f.report(p),"--record")
        self.assertFalse(f.cli("close","--scene","A")["mqm_current"])
        f.cli("close","--scene","A","--require-mqm",expected=1)

    def test_controles_literais_preservam_marcadores_e_permitem_traducao(self):
        f = self.fx
        f.profile["validation"]["literal_controls"] = ["@i","@/i"]
        f.save("perfil",f.profile)
        f.sql("UPDATE entries SET text_en='How do I @imove@/i this?' WHERE id=1")
        f.prepare()
        f.run_batch([f.decision(text="Como faço isso se @imexer@/i?")],command="check")
        for value in ("Como faço isso se mexer?", "@/iMexa@i!", "@iMexa!", "@iMexa@/i @ijá@/i!"):
            self.assertIn("literais",f.run_batch([f.decision(text=value)],command="check",expected=2))

    def test_passagem_de_contexto_nao_aceita_campos_vazios(self):
        f = self.fx
        f.prepare()
        handoff = dict(last_scene_id="A",last_line_id=["A",3],location_and_situation="No cais.",
                       emotional_state="Calma.",active_hooks=[])
        for change in (dict(emotional_state=" "), dict(active_hooks=[""]), dict(location_and_situation="")):
            f.run_batch([],glossary_delta={"last_scene_handoff":dict(handoff, **change)},expected=2)
        f.run_batch([],glossary_delta={"last_scene_handoff":handoff})
        f.prepare()
        self.assertEqual(f.dossier["recency_anchor"]["last_scene_handoff"],handoff)

    def test_ecos_entre_lotes_sem_saltar_lacunas(self):
        f = self.fx
        f.sql("UPDATE entries SET links=''")
        for k,line in ((1,"Ele falou calmamente."),(3,"Francamente, não acredito.")):
            f.prepare()
            f.run_batch([f.decision(text=line,key=k)])
        self.assertEqual(f.cli("status","--scene","A")["process"]["echoes"],[])
        f.prepare()
        batch = f.run_batch([f.decision(text="Certamente.",key=2)])
        alerts = f.cli("close","--scene","A")["process"]["echoes"]
        self.assertEqual([e["to"] for e in alerts],[["A",2],["A",3]])
        self.assertEqual(batch["process"]["echoes"],alerts)
        f.sql("UPDATE entries SET text_en='Sun' WHERE id=2")
        self.assertEqual(f.cli("status","--scene","A")["process"]["echoes"],[])

    def test_edicao_minima_so_na_revisao(self):
        f = self.fx
        for mode in ("review","direct"):
            f.prepare(mode)
            preview = f.run_batch([f.decision(text="Texto anterior.")],command="check")
            self.assertEqual(preview["process"].get("small_edit_ids"),[["A",1]] if mode=="review" else None)

    def test_direto_nao_aceita_rascunho_oculto(self):
        f = self.fx
        f.prepare("direct")
        self.assertIn("explícito",f.run_batch([f.decision("keep","",3)],expected=2))
        f.run_batch([f.decision("keep","Texto anterior.",1)],command="check")

    def test_alertas_de_fadiga_expansao_e_cps(self):
        f = self.fx
        for k in range(4,21):
            f.sql("INSERT INTO entries(scene_id,id,locked,kind) VALUES('A',?,0,'dialogue')",k)
        f.sql("""UPDATE entries SET original='空には満月がある。',text_en='The full moon.',draft='Lua.',
                 curation_status='draft',approved_text='',ms=1000 WHERE scene_id='A'""")
        f.prepare()
        items = [f.decision(text="Olhe para a lua cheia no céu.",key=k) for k in range(1,11)]
        items.extend(f.decision("keep","",key=k) for k in range(11,21))
        metrics = f.run_batch(items,command="check")["process"]
        self.assertEqual(metrics["kept_rate_halves"],[0,1])
        self.assertEqual(len(metrics["expansion_vs_runtime"]["outliers"]),10)
        self.assertEqual(len(metrics["cps_above_limit"]),10)
        self.assertEqual(len(metrics["warnings"]),3)
        f.run_batch(items)
        closing = f.cli("close","--scene","A")["process"]
        self.assertEqual({k:metrics[k] for k in closing},closing)
