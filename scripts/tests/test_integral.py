"""Regressões da leitura, preservação, continuidade e auditoria em catálogos isolados."""
import json
import unittest

import test_codex
from catalogo import read_json


class TestIntegral(unittest.TestCase):
    text = "Você também ouviu o sino tocar lá no cais?"

    def setUp(self):
        f = self.f = test_codex.TestCatalogoCodex()
        self.addCleanup(f.doCleanups)
        f.setUp()
        f.sql("UPDATE entries SET draft='', approved_text='', curation_status='unreviewed', approval_hash=''")

    def prepare(self, axis="dialogue", context=None, mode="direct"):
        f = self.f
        flags = []
        if context:
            f.save("context", context)
            flags = ["--context", f.path("context")]
        f.cli("prepare", "--scene", "A", "--mode", mode, "--integral", axis, "--out", f.path("d"), "--template", f.path("t"),
              "--brief-template", f.path("r"), *flags)
        self.dossier = read_json(f.path("d"))
        b = self.brief = read_json(f.path("r"))
        b.update(author="Lia", no_divergence_reason="Ambas apontam para a lua.")
        b["units"][0]["reading"] = "O som chama a atenção do grupo."
        if axis == "dialogue":
            b.update(physical_setting_and_action="No cais, o sino toca.", continuity_note="Início do percurso.")
            b["turning_point"].update(line_id=["A", 1], description="Ruído ao longe.")
            for i in b["interlocution_map"]:
                i.update(direct_addressee="O grupo", gender_and_number="Plural")
            for arc in b["character_arcs"].values():
                arc.update(entry_state="Calma", exit_state="Alerta", knowledge="Ouviu o sino.", voice="Direta")
            b["register_and_intensity_profile"].update(dominant_register="Oral", emotional_temperature="Tensa",
                                                       anti_ennoblement_guardrails="Evitar solenidade.")
        else:
            b["purpose"] = "Exibir o objetivo."
        self.batch = read_json(f.path("t"))
        self.batch["batch_id"] = "integral"
        for item in self.batch["decisions"]:
            item.update(action="propose", text=self.text)

    def validate(self, expected=0):
        f = self.f
        f.save("r", self.brief)
        f.cli("validate-brief", "--dossier", f.path("d"), "--brief", f.path("r"), expected=expected)

    def oral(self, reviewer="Leitor", reading="A pergunta transmite surpresa.", issues=None, responses=None):
        f = self.f
        self.run_cli("oral-input")
        packet = read_json(f.path("packet"))
        r = dict(reviewer=reviewer, reading=reading, review_hash=packet["review_hash"],
                 evaluated_ids=[x["id"] for x in packet["lines"]], issues=issues or [], responses=responses or [])
        f.save("oral", r)
        return r

    def run_cli(self, cmd="check", expected=0):
        f = self.f
        f.save("b", self.batch)
        flags = []
        if cmd == "seal":
            f.save("r", self.brief)
            flags = ["--out", f.path("s")]
        elif cmd == "record-review":
            flags = ["--stage", "oral", "--report", f.path("oral"), "--out", f.path("receipt")]
        elif cmd in ("review-block", "oral-input"):
            flags = ["--out", f.path("packet")]
        return f.cli(cmd, "--dossier", f.path("d"), "--brief", f.path("r" if cmd == "seal" else "s"),
                     "--batch", f.path("b"), *flags, expected=expected)

    def test_unidades_cobrem_tambem_exclusoes_e_vozes_incidentais(self):
        self.f.sql("UPDATE entries SET locked=1,speaker=2 WHERE id=2")
        self.prepare()
        self.assertEqual(len(self.batch["decisions"]), 2)
        ids = self.brief["units"][0]["ids"]
        self.assertEqual(len(ids), 3)
        ids.reverse()
        self.validate(2)
        ids.reverse()
        ids.pop(1)
        self.validate(2)
        ids.insert(1, ["A", 2])
        del self.brief["character_arcs"]["2"]
        self.validate(2)
        self.brief["character_arcs"]["2"] = {"incidental_reason": "Reage ao toque."}
        self.validate()

    def test_divergencias_sem_cota_e_justificativa_vazia(self):
        self.prepare()
        del self.brief["no_divergence_reason"]
        self.validate(2)
        for k in (1, 1, 2):
            self.brief["ja_en_divergence_watch"].append(
                dict(line_id=["A", k], ja_nuance="Pausa", en_divergence="Afirmação", pt_strategy="Hesitação"))
            self.validate()

    def test_rascunho_oculto_nao_condiciona_autoria_mas_revisao_preserva_base(self):
        self.f.sql("UPDATE entries SET draft=?", "Rascunho antigo. " * 8)
        self.prepare()
        self.run_cli("seal")
        self.run_cli()
        self.f.path("s").unlink()
        self.prepare(mode="review")
        self.run_cli("seal")
        self.assertIn("Redução", self.run_cli("apply", 2))

    def test_ui_separada(self):
        self.prepare("ui")
        self.assertNotIn("character_arcs", self.brief)
        self.validate()
        self.brief["purpose"] = ""
        self.validate(2)

    def test_base_obrigatoria_preservada_em_todas_as_etapas(self):
        self.prepare()
        f = self.f
        f.save("s", self.brief)
        self.run_cli(expected=2)
        f.path("s").unlink()
        self.run_cli("seal")
        before = f.path("s").read_bytes()
        self.run_cli("seal", 2)
        self.assertEqual(before, f.path("s").read_bytes())
        self.oral()
        self.run_cli("record-review")
        self.run_cli("review-block")
        self.assertNotIn("first_pass", f.path("packet").read_text(encoding="utf-8"))
        self.batch["decisions"][0]["text"] = "Ouviu?" + " " * 99
        for cmd in ("check", "apply", "review-block"):
            self.assertIn("Redução", self.run_cli(cmd, 2))
        self.assertFalse(f.sql("SELECT name FROM sqlite_master WHERE name='ce_batches'"))
        self.batch["decisions"].pop()
        self.run_cli(expected=2)

    def test_preserva_revisao_anterior_e_impede_retorno_ao_fluxo_antigo(self):
        self.prepare()
        self.run_cli("seal")
        self.oral()
        self.run_cli("record-review")
        self.run_cli("apply")
        self.f.prepare()
        self.f.run_batch([self.f.decision(text="Lua.")], expected=2)
        self.prepare()
        self.batch["batch_id"] = "revisao"
        self.batch["decisions"][0]["text"] = "Ouviu?"
        self.f.path("s").unlink()
        self.run_cli("seal")
        self.assertIn("Redução", self.run_cli("apply", 2))

    def test_mqm_integral_nao_herda_textos_automaticos_e_retoma_eixo(self):
        self.prepare("ui")
        self.batch["decisions"] = self.batch["decisions"][:1]
        self.run_cli("seal")
        self.oral()
        self.run_cli("record-review")
        self.run_cli("apply")
        self.assertEqual(self.blind()[1]["missing_ids"], [["A", 2], ["A", 3]])
        self.f.prepare()
        self.assertEqual(self.f.dossier["context_spec"]["integral"], "ui")

    def test_base_alterada_e_pendencia_vazia(self):
        self.prepare()
        self.run_cli("seal")
        baseline = read_json(self.f.path("s"))
        baseline["author"] = "Outra voz"
        self.f.save("s", baseline)
        self.run_cli(expected=2)
        self.batch["decisions"][0].update(text="", action="pending_ingame", note="Conferir na tela.")
        self.f.path("s").unlink()
        self.run_cli("seal", 2)

    def test_cps_estrito_e_expansao_preservam_texto_integral(self):
        f = self.f
        f.profile["validation"].update(max_line_chars=12, strict_cps=True)
        f.save("perfil", f.profile)
        f.sql("UPDATE entries SET ms=200, text_en='Did you hear?'")
        f.sql("UPDATE entries SET ms=NULL WHERE id=2")
        self.prepare()
        self.run_cli("seal")
        self.oral()
        self.run_cli("record-review")
        result = self.run_cli("apply")
        self.assertIn("[CPS]", str(result["warnings"]))
        self.assertNotIn("Enxugue", str(result["warnings"]))
        f.cli("export-fit", "--scene", "A", "--out", f.path("fit"))
        report = read_json(f.path("fit"))
        self.assertEqual(report["cps_measured"], 2)
        self.assertEqual([r["text"] for r in report["pending"]], [self.text] * 3)
        self.assertNotIn("cps", report["pending"][1]["signals"])
        self.assertIn("expansion_vs_runtime", report["pending"][0]["signals"])

    def test_comando_continua_bloqueante(self):
        self.f.sql("UPDATE entries SET text_en='Moon {name}' WHERE id=1")
        self.prepare()
        self.run_cli("seal")
        self.run_cli("apply", 2)

    def test_proposta_de_outra_cena_vinculada_sem_contaminar_memoria(self):
        f = self.f
        f.cli("prepare", "--scene", "B", "--out", f.path("db"), "--template", f.path("tb"))
        batch = read_json(f.path("tb"))
        batch["batch_id"] = "anterior"
        batch["decisions"][0].update(text="A lua já apareceu.", action="propose")
        f.save("tb", batch)
        f.save("bb", dict(scene_id="B", scene_version=batch["scene_version"], axis="ui", purpose="Noite",
                          ja_en_divergence_watch=[]))
        f.cli("apply", "--dossier", f.path("db"), "--brief", f.path("bb"), "--batch", f.path("tb"))
        card = dict(voice="Contida", state="Alerta", knowledge="Viu a lua.", address="Você")
        ctx = dict(lead_in=[["B", 1]], evidence="Rota da ponte",
                   continuity=dict(previous_scene="B", last_id=["B", 1], next_scene="A", synopsis="Anoiteceu.",
                                   threads=[], voices={"0": card}))
        self.prepare(context=ctx)
        self.assertNotIn("MT_SENSITIVE", json.dumps(self.dossier))
        anchor = self.dossier["recency_anchor"]["rolling_translated_tail"]
        self.assertEqual((anchor[0]["text"], anchor[0]["status"]), ("A lua já apareceu.", "proposed"))
        spotlight = self.dossier["scene_spotlight"]
        self.assertEqual(spotlight["story_state"]["chapter_synopsis"], "Anoiteceu.")
        self.assertEqual(spotlight["voice_exemplars"]["0"], anchor)
        self.assertFalse(f.sql("SELECT * FROM ce_memory"))
        self.validate()
        f.sql("UPDATE entries SET original='新' WHERE scene_id='B'")
        self.validate(2)

    def blind(self):
        f = self.f
        f.cli("mqm-input", "--scene", "A", "--sources-only", "--out", f.path("src"))
        src = read_json(f.path("src"))
        r = dict(scene_id="A", reviewer="Auditor", source_hash=src["source_hash"],
                 source_reading="Verificar o susto e a direção do som.", evaluated_ids=[x["id"] for x in src["lines"]])
        f.save("initial", r)
        f.cli("mqm-input", "--scene", "A", "--reading", f.path("initial"), "--out", f.path("mqm"))
        return r, read_json(f.path("mqm"))

    def test_auditoria_cega_modelo_unico_e_achados(self):
        f = self.f
        self.prepare()
        self.run_cli("seal")
        self.oral()
        self.run_cli("record-review")
        self.run_cli("apply")
        f.cli("mqm-input", "--scene", "A", "--sources-only", "--out", f.path("src"))
        src = read_json(f.path("src"))
        for forbidden in ("pt_br", "MT_SENSITIVE", "expected", self.text, "note", "_pins"):
            self.assertNotIn(forbidden, json.dumps(src, ensure_ascii=False))
        f.cli("mqm-input", "--scene", "A", "--out", f.path("blocked"), expected=2)
        self.assertFalse(f.path("blocked").exists())
        first, p = self.blind()
        report = f.report(p, review_type="independent", reviewer="Auditor")
        f.review(report, expected=2)
        report.update(**first, reading_stamp=p["reading_stamp"])
        f.review(report, expected=2)
        report["fidelity"] = [dict(id=x["id"], omission="ok", addition="ok", intent="ok") for x in p["lines"]]
        f.review(dict(report, reading_stamp="outra"), expected=2)
        f.review(dict(report, reviewer="lia"), expected=2)
        record = f.review(report, "--record")
        self.assertTrue(record["metrics"]["same_model_warning"])
        self.assertFalse(record["full_pass"])
        issue = dict(id=["A", 1], severity="minor", criterion=2, mqm_category="Style/Subtext-Beat",
                     diagnosis="Rever a pausa.")
        report["fidelity"][0].update(effect="A entonação muda.", source="月")
        report.update(issues=[issue], coordination={"reread": "Reli as reações."})
        self.assertFalse(f.review(report, "--record")["full_pass"])
        report["coordination"]["responses"] = ["A pausa está no fim da legenda anterior."]
        self.assertTrue(f.review(report, "--record")["full_pass"])
        self.assertTrue(f.cli("close", "--scene", "A", "--require-mqm")["mqm_current"])

    def test_grave_exige_resolucao_independente(self):
        f = self.f
        f.prepare()
        f.run_batch([f.decision(key=k) for k in (1, 2, 3)])
        p = f.packet()
        issue = dict(id=["A", 1], severity="major", criterion=1, mqm_category="Accuracy/Omission",
                     diagnosis="Perdeu o convite.", proposed_text="Vem ver a lua comigo.")
        result = f.review(f.report(p, [issue]), "--record", expected=1)
        self.assertFalse(result["open_critical"])
        issue_id = result["open_major"][0]["issue_id"]
        f.review(f.report(p), "--record", expected=1)
        f.cli("close", "--scene", "A", expected=1)
        f.prepare()
        f.run_batch([f.decision("approve")], "--approve", expected=2)
        f.review(f.report(p, resolutions=[{"issue_id": issue_id, "reason": "A fonte não contém convite."}]), "--record")
        f.cli("close", "--scene", "A", "--require-mqm")
