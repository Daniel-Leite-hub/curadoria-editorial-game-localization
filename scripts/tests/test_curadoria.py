#!/usr/bin/env python3
"""
Suíte de regressão da CLI clássica de curadoria.
Execução (sem dependências externas):
    python -B -m unittest discover -s scripts/tests -v
"""

import os
import sys
import json
import shutil
import sqlite3
import tempfile
import subprocess
import unittest

SCRIPTS = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, SCRIPTS)
sys.dont_write_bytecode = True

from validador_editorial import (  # noqa: E402
    ValidationConfig, validar_hard_gate, auditar_estilo_editorial, auditar_ecos_fronteira,
    auditar_dossie_terminologia, extrair_controles, id_no_intervalo, validar_identificador_sql,
    sanitizar_pontuacao_orfa, configurar_tags_colchete, normalizar_lista_variaveis,
    calcular_metricas_processo, calcular_cps_linha, carregar_linhas_por_ids_sqlite,
)
from gerenciador_spotlight import (  # noqa: E402
    extrair_spotlight_do_glossario, merge_profundo, extrair_exemplos_de_voz,
    validar_scene_brief, avaliar_parecer_mqm, auditar_canone_global,
)

VALIDADOR = os.path.join(SCRIPTS, "validador_editorial.py")
GERENCIADOR = os.path.join(SCRIPTS, "gerenciador_spotlight.py")
ENV = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1"}


def rodar(*args):
    return subprocess.run([sys.executable, *args], capture_output=True, text=True, encoding="utf-8", env=ENV)


def gravar_json(caminho, dados):
    with open(caminho, "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False)


def ler_json(caminho):
    with open(caminho, encoding="utf-8") as f:
        return json.load(f)


def ler_texto(caminho):
    with open(caminho, encoding="utf-8") as f:
        return f.read()


class TestHardGate(unittest.TestCase):
    def test_reticencias_apos_quebra_sao_legitimas(self):
        ok, erros = validar_hard_gate("I...\n...don't know.", "Eu...\n...não sei.")
        self.assertTrue(ok, erros)

    def test_pontuacao_orfa_real_continua_bloqueada(self):
        ok, erros = validar_hard_gate("Hello\nworld", "Olá\n, mundo")
        self.assertFalse(ok)
        self.assertIn("Sugestão", " ".join(erros))

    def test_sanitizador_preserva_reticencias(self):
        self.assertEqual(sanitizar_pontuacao_orfa("Eu...\n...não"), "Eu...\n...não")
        self.assertEqual(sanitizar_pontuacao_orfa("Olá\n, mundo"), "Olá,\nmundo")

    def test_escape_nao_absorve_texto(self):
        self.assertEqual(extrair_controles("\x1bCHello"), extrair_controles("\x1bCOlá"))
        self.assertEqual(extrair_controles("\x1bC2Hi\x1bR"), ["\x1bC2", "\x1bR"])

    def test_escape_literal_reconhecido(self):
        self.assertEqual(extrair_controles(r"\x1bC2Oi"), [r"\x1bC2"])

    def test_variaveis_ampliadas(self):
        for token in ("{item.name}", "{0:N2}", "%1$s", "%.2f", "%%"):
            self.assertEqual(extrair_controles(f"x {token} y"), [token], token)
        self.assertEqual(extrair_controles("100% de chance"), [])

    def test_rubricas(self):
        for texto in ("*suspiro*", "*suspira fundo*", "(risos)", "Suspiro...", "*sigh*"):
            ok, _ = validar_hard_gate("Sigh", texto)
            self.assertFalse(ok, texto)
        for texto in ("Haa...", "(sob o comando do rei)", "(solução temporária)", "*nunca*"):
            ok, erros = validar_hard_gate("(x)" if texto.startswith("(") else "x", texto)
            self.assertTrue(ok, f"{texto}: {erros}")

    def test_emoticon_nao_desbalanceia(self):
        ok, erros = validar_hard_gate("Thanks", "Valeu :)")
        self.assertTrue(ok, erros)

    def test_parenteses_desbalanceados(self):
        ok, _ = validar_hard_gate("Hi (friend)", "Oi (amigo")
        self.assertFalse(ok)

    def test_colisao_de_variavel(self):
        self.assertFalse(validar_hard_gate("Got {item}", "Você pegou o {item}.")[0])
        self.assertTrue(validar_hard_gate("Got {item}", "Item obtido: {item}.")[0])
        self.assertTrue(validar_hard_gate("Got {item}", "o {item}", permitir_colisao_variavel=True)[0])

    def test_genero_com_barra(self):
        self.assertFalse(validar_hard_gate("Tired?", "Está cansado(a)?")[0])

    def test_beat_alignment_tag_muda_de_linha(self):
        # Em v4.6.0, mover <color=red> da linha 1 (SOV) para a linha 2 (SVO / Beat Alignment) é válido
        orig = "昨日<color=red>宰相</color>の\n手紙を見た！"
        trad = "Eu vi as cartas ontem!\nQuem nos traiu foi o <color=red>chanceler</color>—"
        ok, erros = validar_hard_gate(orig, trad)
        self.assertTrue(ok, erros)
        # Mas divergir na contagem de \n continua bloqueado
        self.assertFalse(validar_hard_gate(orig, "Eu vi as cartas ontem! <color=red>chanceler</color>")[0])

    def test_reordenacao_variaveis_sov_svo(self):
        orig = "{recipient}に{item}を渡した。"
        trad = "Entregou {item} para {recipient}."
        self.assertFalse(validar_hard_gate(orig, trad)[0])
        ok, erros = validar_hard_gate(orig, trad, permitir_reordenacao_controles=True)
        self.assertTrue(ok, erros)
        # Tag XML fechada antes de abrir continua reprovada mesmo com reordenação
        self.assertFalse(
            validar_hard_gate("<color=red>x</color>", "</color>x<color=red>", permitir_reordenacao_controles=True)[0]
        )

    def test_colisao_variavel_ignora_tags_controle_e_enxerga_atraves_de_cor(self):
        # Tags de controle em chaves ({shake}, {w}) não são substantivos -> sem falso positivo
        self.assertTrue(validar_hard_gate("Saw {shake}castle?", "Você viu o {shake}castelo?")[0])
        self.assertTrue(validar_hard_gate("Take {w}sword!", "Pegue a {w}espada!")[0])
        # Colisão real através de tag <color=...> ou com demonstrativo contraído -> bloqueada
        self.assertFalse(
            validar_hard_gate("Got <color=red>{item}</color>", "Você pegou o <color=red>{item}</color>.")[0]
        )
        self.assertFalse(validar_hard_gate("Entered {location}", "Entrou nesse {location}.")[0])


class TestSoftGate(unittest.TestCase):
    def avisos(self, texto):
        return " | ".join(auditar_estilo_editorial(texto))

    def test_prefiro_do_que(self):
        self.assertIn("preferir", self.avisos("Prefiro a morte do que a desonra."))
        self.assertIn("preferir", self.avisos("Ele preferia lutar do que fugir."))

    def test_implicar_em(self):
        self.assertIn("implicar", self.avisos("Isso implicaria em guerra."))

    def test_cacofatos_classicos(self):
        self.assertIn("cadela", self.avisos("Tocou a boca dela."))
        self.assertIn("vespa", self.avisos("Na vez passada falhamos."))
        self.assertNotIn("Cacófato", self.avisos("Ele beijou-a na boca."))

    def test_sem_hipercorrecao_ela_tinha_e_stopwords_mente(self):
        self.assertEqual(auditar_estilo_editorial("Ela tinha razão sobre a semente dormente."), [])
        self.assertEqual(auditar_estilo_editorial("Eles serão irmãos e terão as mãos limpas."), [])

    def test_ecos_entre_falas_contiguas(self):
        av = auditar_ecos_fronteira("Ele falou calmamente.", "Francamente, não acredito.", id_anterior=10)
        self.assertEqual(len(av), 1)
        self.assertIn("contíguas", av[0])
        self.assertEqual(auditar_ecos_fronteira("Ele falou rápido.", "Não acredito nisso.", id_anterior=10), [])

    def test_max_line_chars_estima_variavel(self):
        # Sem variável: 20 chars <= 25
        self.assertEqual(auditar_estilo_editorial("<color=red>Bom dia, guerreiro!</color>", max_line_chars=25), [])
        # Com {player_name} (estimado em 8 chars): "Olá, " (5) + 8 + ", bem-vindo!" (12) = 25 > 22
        av = auditar_estilo_editorial("Olá, {player_name}, bem-vindo!", max_line_chars=22, var_char_estimate=8)
        self.assertEqual(len(av), 1)
        self.assertIn("25/22", av[0])

    def test_flexao_parentetica(self):
        self.assertIn("parênteses", self.avisos("Resta(m) 3 tentativa(s)."))

    def test_eco_por_proximidade(self):
        self.assertIn("Eco", self.avisos("A decisão da divisão da região causou confusão."))
        self.assertNotIn("Eco", self.avisos("Não, eles estão então prontos."))

    def test_eco_mente(self):
        self.assertIn("-mente", self.avisos("Ele andou lentamente e calmamente."))


class TestUtilitarios(unittest.TestCase):
    def test_intervalo_natural(self):
        self.assertFalse(id_no_intervalo(5, "10", "20"))
        self.assertTrue(id_no_intervalo("15", 10, 20))
        self.assertFalse(id_no_intervalo(50, "10", "20"))
        self.assertTrue(id_no_intervalo("SCN_002", "SCN_001", "SCN_010"))

    def test_identificador_sql(self):
        self.assertEqual(validar_identificador_sql("entries"), "entries")
        with self.assertRaises(ValueError):
            validar_identificador_sql("entries; DROP TABLE x")

    def test_merge_profundo_preserva(self):
        base = {"a": {"x": 1, "l": [1]}, "b": 2}
        merge_profundo(base, {"a": {"y": 2, "l": [1, 2]}})
        self.assertEqual(base, {"a": {"x": 1, "y": 2, "l": [1, 2]}, "b": 2})

    def test_spotlight_fronteira_de_palavra(self):
        gl = {"characters": {"al": {"canonical_name": "Al"}, "rei": {"name_ja": "王"}},
              "terms": {}, "leitmotivs": {}}
        s = extrair_spotlight_do_glossario(gl, [{"original": "Não há algo aqui.", "curation_status": "x"}], [])
        self.assertNotIn("al", s["active_cast"])
        s = extrair_spotlight_do_glossario(gl, [{"original": "Al, venha!"}, {"ja": "王が来た"}], [])
        self.assertIn("al", s["active_cast"])
        self.assertIn("rei", s["active_cast"])

    def test_spotlight_plurais_latinos_e_speaker_ids(self):
        gl = {
            "characters": {"aldric": {"canonical_name": "Aldric", "speaker_ids": ["PID_ALDRIC"]}},
            "terms": {
                "crest": {"source_en": "Crest", "canonical_pt": "Brasão"},
                "crystal": {"canonical_pt": "Cristal"},
            },
            "leitmotivs": {},
        }
        s = extrair_spotlight_do_glossario(
            gl,
            [{"speaker": "PID_ALDRIC", "original": "Os Brasões e Cristais brilham."}],
            [],
        )
        self.assertIn("aldric", s["active_cast"])
        self.assertIn("crest", s["matched_terms"])
        self.assertIn("crystal", s["matched_terms"])

    def test_spotlight_ignora_colunas_de_metadados(self):
        gl = {"characters": {}, "terms": {"approved": {"canonical_pt": "Aprovado"}}, "leitmotivs": {}}
        s = extrair_spotlight_do_glossario(gl, [{"original": "Oi", "curation_status": "approved"}], [])
        self.assertEqual(s["matched_terms"], {})


class TestCLI(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.db = os.path.join(self.d, "cat.sqlite")
        con = sqlite3.connect(self.db)
        con.execute("CREATE TABLE entries (id INTEGER PRIMARY KEY, scene TEXT, original TEXT, approved_text TEXT)")
        for i in range(1, 31):
            con.execute("INSERT INTO entries VALUES (?,?,?,?)", (i, "A" if i <= 20 else "B", f"line {i}", f"linha {i}"))
        con.commit()
        con.close()
        self.g = os.path.join(self.d, "glossario.json")

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def test_extract_intervalo_correto(self):
        out = os.path.join(self.d, "dossie.json")
        r = rodar(GERENCIADOR, "extract-spotlight", "--glossary", self.g, "--db", self.db,
                  "--start-id", "10", "--end-id", "20", "--output", out)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        p = ler_json(out)
        self.assertEqual([x["id"] for x in p["block_entries"]], list(range(10, 21)))
        self.assertEqual([x["id"] for x in p["lead_in_readonly"]], list(range(1, 10)))
        self.assertEqual([x["id"] for x in p["lead_out_readonly"]], list(range(21, 31)))
        self.assertEqual(list(p.keys())[-1], "recency_anchor")
        self.assertEqual(p["recency_anchor"]["block_id_range"], [10, 20])

    def test_extract_por_cena(self):
        out = os.path.join(self.d, "dossie.json")
        r = rodar(GERENCIADOR, "extract-spotlight", "--glossary", self.g, "--db", self.db,
                  "--scene-col", "scene", "--scene-id", "B", "--lead-in", "3", "--output", out)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        p = ler_json(out)
        self.assertEqual([x["id"] for x in p["block_entries"]], list(range(21, 31)))
        self.assertEqual([x["id"] for x in p["lead_in_readonly"]], [18, 19, 20])

    def test_extract_db_exige_filtro(self):
        r = rodar(GERENCIADOR, "extract-spotlight", "--glossary", self.g, "--db", self.db,
                  "--output", os.path.join(self.d, "x.json"))
        self.assertNotEqual(r.returncode, 0)

    def test_validador_json_sem_original_reprova(self):
        dec = os.path.join(self.d, "s.json")
        gravar_json(dec, [{"id": 1, "action": "rewritten", "approved_text": "Você pegou o {item} *suspiro*"}])
        r = rodar(VALIDADOR, "--json", dec, "--lint")
        self.assertNotEqual(r.returncode, 0, r.stdout)

    def test_validador_json_com_db_confere_paridade(self):
        dec = os.path.join(self.d, "s.json")
        gravar_json(dec, [{"id": 1, "action": "rewritten", "approved_text": "Você pegou o {item}"}])
        r = rodar(VALIDADOR, "--json", dec, "--db", self.db)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("HARD GATE", r.stdout)
        gravar_json(dec, [{"id": 1, "action": "rewritten", "approved_text": "linha um"}])
        r = rodar(VALIDADOR, "--json", dec, "--db", self.db)
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_validador_db_intervalo(self):
        r = rodar(VALIDADOR, "--db", self.db, "--start-id", "10", "--end-id", "20")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("11 itens", r.stdout)

    def _apply(self, decisoes, *extra):
        dec = os.path.join(self.d, "sub.json")
        gravar_json(dec, decisoes)
        return rodar(GERENCIADOR, "apply-subbatch", "--db", self.db, "--decisions", dec, *extra)

    def test_apply_cria_colunas_e_historico(self):
        r = self._apply([
            {"id": 12, "action": "validated"},
            {"id": 13, "action": "rewritten", "approved_text": "Linha treze, lapidada."},
            {"id": 14, "action": "pending_ingame", "approved_text": "Linha 14", "note": "Confirmar gênero do guarda."},
        ])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        con = sqlite3.connect(self.db)
        st = dict(con.execute("SELECT id, curation_status FROM entries WHERE id IN (12,13,14)").fetchall())
        self.assertEqual(st, {12: "approved_validated", 13: "approved_rewritten", 14: "pendente_verificacao_ingame"})
        hist = con.execute("SELECT record_id, previous_text, new_text FROM curation_history ORDER BY history_id").fetchall()
        con.close()
        self.assertEqual(hist[1], ("13", "linha 13", "Linha treze, lapidada."))

    def test_apply_no_create_columns_aborta(self):
        r = self._apply([{"id": 12, "action": "validated"}], "--no-create-columns")
        self.assertNotEqual(r.returncode, 0)

    def test_scene_id_do_lote_restringe_escrita_mesmo_sem_flag(self):
        payload = {"scene_id":"A", "decisions":[{"id":25, "action":"translated","approved_text":"Outra cena."}]}
        for flags in ((), ("--scene-id", "B")):
            self.assertNotEqual(self._apply(payload, *flags).returncode, 0)
        with sqlite3.connect(self.db) as db:
            self.assertEqual(db.execute("SELECT approved_text FROM entries WHERE id=25").fetchone(), ("linha 25",))
        db.close()

    def test_id_ambiguo_nao_atualiza_duas_cenas(self):
        with sqlite3.connect(self.db) as db:
            db.execute("CREATE TABLE repeated AS SELECT * FROM entries")
            db.execute("INSERT INTO repeated VALUES (1,'B','other','outra')")
        db.close()
        r = self._apply([{"id":1,"action":"translated","approved_text":"Nova."}], "--table", "repeated")
        self.assertNotEqual(r.returncode, 0)
        db = sqlite3.connect(self.db)
        self.assertEqual(db.execute("SELECT approved_text FROM repeated WHERE id=1 ORDER BY scene").fetchall(),
                         [("linha 1",),("outra",)])
        db.close()

    def test_mqm_confere_id_cena_e_original_do_banco(self):
        with sqlite3.connect(self.db) as db:
            db.execute("UPDATE entries SET original='Look {item}' WHERE id=1")
        db.close()
        path = os.path.join(self.d, "parecer.json")
        for key in (1, 25, 404):
            issue = {"id":key, "severity":"major", "criterion":2, "mqm_category":"Markup/Tags",
                     "diagnosis":"Controle ausente.", "original":"Look", "proposed_text":"Olhe."}
            gravar_json(path, {"scene_id":"A","evaluated_lines_count":1,"issues":[issue]})
            r = rodar(GERENCIADOR,"mqm-report","--report",path,"--db",self.db)
            self.assertNotEqual(r.returncode, 0, (key, r.stdout))

    def test_apply_rejeita_typo_duplicado_fora_do_bloco_e_pendente_sem_nota(self):
        for decisoes, extra in [
            ([{"id": 13, "action": "valdiated", "approved_text": "x"}], ()),
            ([{"id": 13, "action": "validated"}, {"id": 13, "action": "validated"}], ()),
            ([{"id": 13, "action": "validated"}, {"id": "013", "action": "validated"}], ()),
            ([{"id": 25, "action": "validated"}], ("--start-id", "10", "--end-id", "20")),
            ([{"id": 25, "action": "validated"}], ("--scene-col", "scene", "--scene-id", "A")),
            ([{"id": 14, "action": "pending_ingame", "approved_text": "x"}], ()),
            ([{"id": 14, "approved_text": "x"}], ()),
        ]:
            r = self._apply(decisoes, *extra)
            self.assertNotEqual(r.returncode, 0, f"{decisoes} {extra}: {r.stdout}")
        con = sqlite3.connect(self.db)
        cols = [c[1] for c in con.execute("PRAGMA table_info(entries)")]
        con.close()
        self.assertNotIn("curation_status", cols, "Nada deveria ter sido gravado em lotes rejeitados")

    def test_apply_allow_var_articles(self):
        con = sqlite3.connect(self.db)
        con.execute("UPDATE entries SET original='Hi {hero}' WHERE id=5")
        con.commit()
        con.close()
        self.assertNotEqual(self._apply([{"id": 5, "action": "rewritten", "approved_text": "Oi, o {hero}"}]).returncode, 0)
        self.assertEqual(self._apply([{"id": 5, "action": "rewritten", "approved_text": "Oi, o {hero}"}],
                                     "--allow-var-articles").returncode, 0)

    def _wb(self, delta, *extra):
        dp = os.path.join(self.d, "delta.json")
        gravar_json(dp, delta)
        return rodar(GERENCIADOR, "write-back", "--glossary", self.g, "--delta", dp, *extra)

    def test_write_back_merge_profundo_e_canone(self):
        rodar(GERENCIADOR, "init-glossary", "--glossary", self.g, "--triad", "ja,en,es")
        self.assertEqual(self._wb({"terms": {"sword": {"canonical_pt": "Espada da Aurora", "gender": "F", "note": "lendária"}},
                                   "leitmotivs": {"vow": {"canonical_pt": "Juntos até o fim", "occurrences": ["S1"]}}}).returncode, 0)
        # Mudança de cânone sem autorização: bloqueada e nada alterado
        r = self._wb({"terms": {"sword": {"canonical_pt": "Lâmina do Alvorecer"}}})
        self.assertNotEqual(r.returncode, 0)
        g = ler_json(self.g)
        self.assertEqual(g["terms"]["sword"]["canonical_pt"], "Espada da Aurora")
        # Delta parcial não apaga campos; listas são unidas
        self.assertEqual(self._wb({"terms": {"sword": {"search_tokens": ["暁の剣"]}},
                                   "leitmotivs": {"vow": {"occurrences": ["S7"]}}}).returncode, 0)
        g = ler_json(self.g)
        self.assertEqual(g["terms"]["sword"]["gender"], "F")
        self.assertEqual(g["leitmotivs"]["vow"]["occurrences"], ["S1", "S7"])
        # Mudança autorizada fica registrada em log
        r = self._wb({"terms": {"sword": {"canonical_pt": "Lâmina do Alvorecer"}}, "canon_change_reason": "Decisão do editor"},
                     "--accept-canon-change")
        self.assertEqual(r.returncode, 0, r.stdout)
        g = ler_json(self.g)
        self.assertEqual(g["metadata"]["canon_change_log"][-1]["reason"], "Decisão do editor")
        self.assertEqual(g["metadata"]["triad_languages"]["primary_sovereign"], "ja")

    def test_write_back_handoff_validado_e_backups(self):
        rodar(GERENCIADOR, "init-glossary", "--glossary", self.g)
        self.assertNotEqual(self._wb({"last_scene_handoff": {"last_scene_id": "S1"}}).returncode, 0)
        h = {"last_scene_id": "S1", "last_line_id": 20, "location_and_situation": "Ponte",
             "emotional_state": "Tenso", "active_hooks": ["traição"]}
        self.assertEqual(self._wb({"last_scene_handoff": h}).returncode, 0)
        self.assertEqual(self._wb({"last_scene_handoff": {**h, "last_scene_id": "S2"}}).returncode, 0)
        g = ler_json(self.g)
        self.assertEqual(g["metadata"]["handoff_history"][-1]["last_scene_id"], "S1")
        backups = os.listdir(os.path.join(self.d, ".backups"))
        self.assertGreaterEqual(len(backups), 2)

    def test_write_back_dry_run(self):
        rodar(GERENCIADOR, "init-glossary", "--glossary", self.g)
        antes = ler_texto(self.g)
        r = self._wb({"terms": {"x": {"canonical_pt": "X"}}}, "--dry-run")
        self.assertEqual(r.returncode, 0)
        self.assertEqual(antes, ler_texto(self.g))


class TestExemplosDocumentados(unittest.TestCase):
    """Garante que os exemplos de examples/ continuam válidos para os scripts."""

    EXEMPLOS = os.path.abspath(os.path.join(SCRIPTS, "..", "examples"))

    def setUp(self):
        self.d = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def test_sublote_exemplo_aplica(self):
        db = os.path.join(self.d, "cat.sqlite")
        con = sqlite3.connect(db)
        con.execute("CREATE TABLE entries (id INTEGER PRIMARY KEY, scene_id TEXT, original TEXT, approved_text TEXT)")
        con.executemany("INSERT INTO entries VALUES (?,?,?,?)", [
            (101, "SCN_CAP01_01_DESPERTAR", "昨日手紙を見た！裏切り者は宰相——", "Rascunho"),
            (102, "SCN_CAP01_01_DESPERTAR", "はい。", "Sim."),
            (103, "SCN_CAP01_01_DESPERTAR", "来てくれてよかった。", "Rascunho"),
        ])
        con.commit()
        con.close()
        exemplo = os.path.join(self.EXEMPLOS, "sublote_exemplo.json")
        r = rodar(VALIDADOR, "--json", exemplo, "--db", db, "--lint")
        self.assertEqual(r.returncode, 0, r.stdout)
        r = rodar(GERENCIADOR, "apply-subbatch", "--db", db, "--decisions", exemplo, "--scene-col", "scene_id")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_delta_exemplo_mescla(self):
        g = os.path.join(self.d, "glossario.json")
        rodar(GERENCIADOR, "init-glossary", "--glossary", g, "--triad", "ja,en,es")
        r = rodar(GERENCIADOR, "write-back", "--glossary", g,
                  "--delta", os.path.join(self.EXEMPLOS, "delta_glossario_exemplo.json"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        dados = ler_json(g)
        self.assertEqual(dados["terms"]["sword_of_dawn"]["gender"], "F")
        s = extrair_spotlight_do_glossario(dados, [{"original": "暁の剣を抜け、アルドリック！"}], [])
        self.assertIn("aldric", s["active_cast"])
        self.assertIn("sword_of_dawn", s["matched_terms"])

    def test_scene_brief_e_parecer_mqm_exemplos_validos(self):
        brief = os.path.join(self.EXEMPLOS, "scene_brief_exemplo.json")
        r = rodar(GERENCIADOR, "validate-brief", "--brief", brief, "--scene-id", "SCN_CAP01_01_DESPERTAR")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

        parecer = os.path.join(self.EXEMPLOS, "parecer_mqm_exemplo.json")
        exportado = os.path.join(self.d, "propostas_rt.json")
        r = rodar(GERENCIADOR, "mqm-report", "--report", parecer, "--export-subbatch", exportado)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("AUTOPREFERÊNCIA", r.stdout)
        sub = ler_json(exportado)
        self.assertEqual(len(sub["decisions"]), 1)
        self.assertEqual(sub["decisions"][0]["approved_text"], "Sim!")


class TestV470Melhorias(unittest.TestCase):
    """Cobre todas as melhorias estruturais, linguísticas e anti-viés da v4.7.0."""

    def tearDown(self):
        configurar_tags_colchete("all")

    def test_liberacao_granular_de_variavel_sov_svo(self):
        orig = "{recipient}に{item}を渡した"
        trad = "Entregou {item} a {recipient}"
        # Sem liberação granular: 'a {recipient}' acusa colisão
        self.assertFalse(validar_hard_gate(orig, trad, permitir_reordenacao_controles=True)[0])
        # Liberando apenas 'recipient': aprova o exemplo SOV->SVO da skill
        ok, erros = validar_hard_gate(
            orig, trad,
            permitir_reordenacao_controles=True,
            variaveis_liberadas=normalizar_lista_variaveis("recipient,hour"),
        )
        self.assertTrue(ok, erros)
        # E continua bloqueando colisão real em '{item}' na mesma frase!
        self.assertFalse(
            validar_hard_gate(
                orig, "Entregou o {item} a {recipient}",
                permitir_reordenacao_controles=True,
                variaveis_liberadas=normalizar_lista_variaveis("recipient"),
            )[0]
        )
        # Hora com crase liberada apenas para {hour}
        self.assertTrue(
            validar_hard_gate("{hour}時", "Nos vemos às {hour}.", variaveis_liberadas={"hour"})[0]
        )

    def test_bracket_tags_heuristic_permite_traduzir_colchetes_textuais(self):
        configurar_tags_colchete("heuristic")
        ok, erros = validar_hard_gate("Press [Confirm] to continue", "Pressione [Confirmar] para continuar")
        self.assertTrue(ok, erros)
        # Tags técnicas reais continuam protegidas no modo heuristic
        self.assertFalse(validar_hard_gate("[0012]Hello [NAME]", "Olá [NOME]")[0])
        self.assertFalse(validar_hard_gate("Talk to [npc_01]", "Fale com [aldeao]")[0])
        self.assertTrue(validar_hard_gate("[0012]Press [Confirm]", "[0012]Pressione [Confirmar]")[0])

    def test_rubrica_entre_colchetes_bloqueada(self):
        configurar_tags_colchete("heuristic")
        ok, erros = validar_hard_gate("はぁ…", "[suspiro]")
        self.assertFalse(ok)
        self.assertIn("Critério 4", " ".join(erros))

    def test_ui_mode_e_linguagem_neutra_controlada(self):
        # Em diálogo normal, 'Bem-vindo(a)' bloqueia; em --ui-mode vira aviso do Soft Gate
        self.assertFalse(validar_hard_gate("Welcome", "Bem-vindo(a)")[0])
        ok, erros = validar_hard_gate("Welcome", "Bem-vindo(a)", modo_ui=True)
        self.assertTrue(ok, erros)
        self.assertIn("[UI]", " ".join(auditar_estilo_editorial("Bem-vindo(a)", modo_ui=True)))

        # Linguagem neutra com 'e': bloqueada por padrão, liberada com política explícita
        self.assertFalse(validar_hard_gate("They arrived.", "Elu chegou, todes prontos.")[0])
        ok, erros = validar_hard_gate("They arrived.", "Elu chegou, todes prontos.", permitir_linguagem_neutra=True)
        self.assertTrue(ok, erros)
        # Grafia impronunciável ('x', '@') continua SEMPRE bloqueada por acessibilidade
        self.assertFalse(validar_hard_gate("Friends", "Oi, todxs e amig@s!", permitir_linguagem_neutra=True)[0])

    def test_novas_regras_soft_gate_regencia_e_decalques(self):
        casos = [
            ("Assisti o duelo ontem.", "assistir"),
            ("Ele visava o trono.", "visar"),
            ("Obedeceu o comandante.", "obedecer"),
            ("Na batalha onde caímos.", "Onde"),
            ("Ele colocou sua mão no cabo.", "possessivo"),
            ("Eu acho que eu deveria partir.", "Sujeito pronominal"),
        ]
        for frase, esperado in casos:
            av = " | ".join(auditar_estilo_editorial(frase))
            self.assertIn(esperado, av, f"Esperava '{esperado}' em {frase!r}, obteve: {av!r}")
        # 'assistiu a um duelo' NÃO deve acusar falso positivo
        self.assertEqual(auditar_estilo_editorial("Assistiu a um duelo justo."), [])

    def test_spotlight_nfkc_e_voice_exemplars(self):
        gl = {
            "characters": {"aldric": {"canonical_name": "Aldric", "name_ja": "アルドリック"}},
            "terms": {},
            "leitmotivs": {},
        }
        # Katakana de meia largura (ｱﾙﾄﾞﾘｯｸ) casa via NFKC com アルドリック
        s = extrair_spotlight_do_glossario(gl, [{"original": "ｱﾙﾄﾞﾘｯｸが来た"}], [])
        self.assertIn("aldric", s["active_cast"])

        anteriores = [
            {"id": 1, "speaker": "Aldric", "original": "行くぞ", "approved_text": "Avancem!", "curation_status": "approved_rewritten"},
            {"id": 2, "speaker": "Aldric", "original": "待て", "approved_text": "Rascunho cru", "curation_status": ""},
            {"id": 3, "speaker": "Aldric", "original": "守れ", "approved_text": "Mantenham a linha!", "curation_status": "approved_validated"},
        ]
        ex = extrair_exemplos_de_voz(s["active_cast"], anteriores, max_por_personagem=2)
        self.assertEqual([x["id"] for x in ex["aldric"]], [1, 3])

    def test_metricas_processo_taxa_validated_amostra_e_expansao(self):
        itens = [
            {"id": i, "orig": "x", "trad": "Texto bem mais longo que o original em inglês aqui!" if i == 1 else "Texto normal aqui.",
             "row": {"curation_status": "approved_validated" if i <= 8 else "approved_rewritten",
                     "text_en": "Short English line."}}
            for i in range(1, 11)
        ]
        m, alertas = calcular_metricas_processo(
            itens, max_validated_rate=0.6, sample_validated=3, seed="SCN_01",
            expansion_ref_col="text_en", expansion_alert=2.0,
        )
        self.assertEqual(m["validated_rate"], 0.8)
        self.assertEqual(len(m["validated_sample_ids"]), 3)
        self.assertEqual(m["expansion_vs_ref"]["outliers"][0]["id"], 1)
        self.assertTrue(any("ALERTA DE PROCESSO" in a for a in alertas))

    def test_scene_brief_bloqueia_ausencia_de_guarda_p0_e_require_brief_cli(self):
        ok, erros = validar_scene_brief({"scene_id": "S1"})
        self.assertFalse(ok)
        self.assertTrue(any("scene_brief" in e for e in erros))

        d = tempfile.mkdtemp()
        try:
            db = os.path.join(d, "c.sqlite")
            con = sqlite3.connect(db)
            con.execute("CREATE TABLE entries (id INTEGER PRIMARY KEY, scene_id TEXT, original TEXT, approved_text TEXT)")
            con.execute("INSERT INTO entries VALUES (1, 'S1', 'Oi', 'Oi')")
            con.commit()
            con.close()
            sub = os.path.join(d, "sub.json")
            gravar_json(sub, {"scene_id": "S1", "decisions": [{"id": 1, "action": "validated"}]})
            brief_inexistente = os.path.join(d, "nao_existe.json")
            r = rodar(GERENCIADOR, "apply-subbatch", "--db", db, "--decisions", sub, "--require-brief", brief_inexistente)
            self.assertNotEqual(r.returncode, 0)
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_mqm_report_alerta_mesmo_modelo_e_calcula_penalidade(self):
        parecer = {
            "scene_id": "S1",
            "curator_model": "inherit",
            "auditor_model": "inherit",
            "evaluated_lines_count": 100,
            "evaluated_word_count": 1000,
            "issues": [
                {
                    "id": 10,
                    "mqm_category": "Accuracy/Spoiler-Ambiguity",
                    "criterion": 11,
                    "severity": "critical",
                    "diagnosis": "Idioma terciário entregou o gênero da figura mascarada.",
                    "proposed_text": "Aquela pessoa nas sombras...",
                },
                {
                    "id": 12,
                    "mqm_category": "Fluency/Deixis",
                    "criterion": 9,
                    "severity": "minor",
                    "diagnosis": "Uso de 'esta' artificial em fala coloquial.",
                    "proposed_text": "Me dá essa chave aí.",
                },
            ],
        }
        ok, erros, avisos, metricas = avaliar_parecer_mqm(parecer)
        self.assertTrue(ok, erros)
        self.assertEqual(metricas["total_penalty"], 26)
        self.assertEqual(metricas["mqm_quality_score_1000w"], 74.0)
        self.assertTrue(metricas["same_model_warning"])
        self.assertTrue(any("CRITICAL" in a for a in avisos))


class TestV500Melhorias(unittest.TestCase):
    """Cobre todas as melhorias qualitativas, sociolinguísticas, de contexto e governança da v5.0.0."""

    def tearDown(self):
        configurar_tags_colchete("all")

    def test_italico_legitimo_com_verbo_ri_nao_bloqueia_e_rubrica_ri_bloqueia(self):
        ok, erros = validar_hard_gate("He laughs at misfortune.", "Ele sempre *ri da desgraça alheia*.")
        self.assertTrue(ok, erros)
        ok2, erros2 = validar_hard_gate("Who laughs last", "Quem *ri por último* vence.")
        self.assertTrue(ok2, erros2)
        for rubrica in ("*ri*", "*ri baixinho*", "(ri)", "[ri]", "(tosse)", "*geme*"):
            self.assertFalse(validar_hard_gate("x", rubrica)[0], f"Deveria bloquear rubrica: {rubrica}")

    def test_colisao_ampliada_possessivos_demonstrativos_quantificadores(self):
        for frase in (
            "Você equipou seu {weapon}.",
            "Guarde sua {sword}.",
            "Entrou nessa {location}.",
            "Escolha outro {item}.",
            "Concluiu toda {quest}.",
        ):
            self.assertFalse(validar_hard_gate("x {weapon}" if "{weapon}" in frase else
                                               "x {sword}" if "{sword}" in frase else
                                               "x {location}" if "{location}" in frase else
                                               "x {item}" if "{item}" in frase else "x {quest}", frase)[0], frase)
        ok, erros = validar_hard_gate("Equipped {weapon}", "Equipamento ativo: {weapon}.")
        self.assertTrue(ok, erros)

    def test_plurais_compostos_il_el_ingles_e_search_roots_cjk(self):
        gl = {
            "characters": {},
            "terms": {
                "t_espada": {"canonical_pt": "Espada da Aurora", "source_en": "Sword of Dawn"},
                "t_proj": {"canonical_pt": "Projétil Mágico"},
                "t_nivel": {"canonical_pt": "Nível de Poder"},
                "t_mem": {"source_en": "Memory", "canonical_pt": "Memória"},
            },
            "leitmotivs": {
                "promessa": {
                    "phrase_ja": "必ず迎えに行く",
                    "search_roots": ["必ず迎えに行"],
                    "canonical_pt": "Eu vou te buscar, custe o que custar.",
                }
            },
        }
        s = extrair_spotlight_do_glossario(
            gl,
            [{"original": "As Espadas da Aurora, Projéteis Mágicos e Níveis de Poder / Swords of Dawn / Memories / 必ず迎えに行った！"}],
            [],
        )
        self.assertEqual(set(s["matched_terms"].keys()), {"t_espada", "t_proj", "t_nivel", "t_mem"})
        self.assertIn("promessa", s["matched_leitmotivs"])

    def test_sociolinguistica_pb_regencia_feminina_mesoclise_choque_registro_gerundismo(self):
        casos = [
            ("Obedeceu a rainha sem hesitar.", "obedecer"),
            ("Visava a coroa real.", "visar"),
            ("Dir-te-ei a verdade amanhã.", "Mesóclise"),
            ("A gente vai detê-los agora!", "Choque sociolinguístico"),
            ("Tô vendo-o ali na esquina.", "Choque sociolinguístico"),
            ("Vou estar enviando os reforços.", "Gerundismo"),
        ]
        for frase, esperado in casos:
            av = " | ".join(auditar_estilo_editorial(frase))
            self.assertIn(esperado, av, f"Esperava '{esperado}' em {frase!r}, obteve: {av!r}")

    def test_dossier_valida_termos_e_leitmotivs_e_herda_politicas(self):
        dossie = {
            "scene_spotlight": {
                "global_core": {
                    "policies": {
                        "token_policies": {"recipient": "nome_proprio_sem_artigo"},
                        "neutral_language": "bloqueada",
                    }
                },
                "matched_terms": {
                    "sword_of_dawn": {
                        "source_ja": "暁の剣",
                        "canonical_pt": "Espada da Aurora",
                    }
                },
                "matched_leitmotivs": {
                    "vow": {
                        "phrase_ja": "必ず迎えに行く",
                        "canonical_pt": "Eu vou te buscar, custe o que custar.",
                    }
                },
            }
        }
        # Desvio de termo e de leitmotiv detectado
        desvios = auditar_dossie_terminologia(
            "暁の剣を手に、必ず迎えに行く！",
            "Com a Lâmina do Amanhecer, virei te resgatar!",
            dossie,
        )
        self.assertEqual(len(desvios), 2)
        # Uso canônico (inclusive no plural composto!) zera desvios
        desvios_ok = auditar_dossie_terminologia(
            "暁の剣を手に、必ず迎えに行く！",
            "Com as Espadas da Aurora, eu vou te buscar, custe o que custar!",
            dossie,
        )
        self.assertEqual(desvios_ok, [])

        # CLI com --dossier --strict-terms reprova troca lexical e herda token_policies automaticamente
        d = tempfile.mkdtemp()
        try:
            db = os.path.join(d, "cat.sqlite")
            con = sqlite3.connect(db)
            con.execute("CREATE TABLE entries (id INTEGER PRIMARY KEY, original TEXT, approved_text TEXT)")
            con.execute("INSERT INTO entries VALUES (1, '{recipient}に暁の剣を渡した', 'Rascunho')")
            con.commit()
            con.close()
            dos_path = os.path.join(d, "dossie.json")
            sub_path = os.path.join(d, "sub.json")
            gravar_json(dos_path, dossie)
            # Termo errado -> reprova com --strict-terms
            gravar_json(sub_path, [{"id": 1, "action": "rewritten", "approved_text": "Entregou a Lâmina a {recipient}"}])
            r_fail = rodar(
                GERENCIADOR, "apply-subbatch", "--db", db, "--decisions", sub_path,
                "--dossier", dos_path, "--allow-control-reorder", "--strict-terms"
            )
            self.assertNotEqual(r_fail.returncode, 0)
            # Termo correto + 'a {recipient}' liberado automaticamente via dossier.policies.token_policies!
            gravar_json(sub_path, [{"id": 1, "action": "rewritten", "approved_text": "Entregou a Espada da Aurora a {recipient}"}])
            r_ok = rodar(
                GERENCIADOR, "apply-subbatch", "--db", db, "--decisions", sub_path,
                "--dossier", dos_path, "--allow-control-reorder", "--strict-terms"
            )
            self.assertEqual(r_ok.returncode, 0, r_ok.stdout + r_ok.stderr)
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_cps_com_duracao_e_ascii_punctuation(self):
        self.assertEqual(calcular_cps_linha("Avancem agora!", duracao_segundos=1.0), 14.0)
        av_cps = auditar_estilo_editorial(
            "Recuem imediatamente para a muralha interna agora!",
            duracao_segundos=2.0,
            max_cps=14.0,
        )
        self.assertTrue(any("[CPS]" in a for a in av_cps), av_cps)

        cfg_ascii = ValidationConfig(disallow_chars="—…“”")
        ok, erros = validar_hard_gate("Wait...", "Espere—", config=cfg_ascii)
        self.assertFalse(ok)
        self.assertIn("perfil tipográfico", " ".join(erros))

    def test_require_full_stamp_anti_goodhart_e_fadiga_context_rot(self):
        # 24 linhas: 1ª metade toda 'rewritten', 2ª metade toda 'validated' -> alerta Context Rot
        itens_fadiga = [
            {
                "id": i,
                "orig": f"src {i}",
                "trad": f"trad {i}",
                "row": {
                    "curation_status": "approved_rewritten" if i <= 12 else "approved_validated",
                    "draft_text": f"trad {i}" if i == 1 else f"completamente outro texto base {i}",
                },
            }
            for i in range(1, 25)
        ]
        m, alertas = calcular_metricas_processo(itens_fadiga, max_validated_rate=0.8)
        self.assertTrue(any("CONTEXT ROT" in a for a in alertas), alertas)
        self.assertIn(1, m.get("cosmetic_rewrites_ids", []))

        # CLI: --require-full-stamp reprova linha sem carimbo, e apply-subbatch reclassifica falso 'rewritten'
        d = tempfile.mkdtemp()
        try:
            db = os.path.join(d, "cat.sqlite")
            con = sqlite3.connect(db)
            con.execute("CREATE TABLE entries (id INTEGER PRIMARY KEY, original TEXT, approved_text TEXT)")
            con.executemany("INSERT INTO entries VALUES (?,?,?)", [(1, "Yes.", "Sim."), (2, "No.", "Não.")])
            con.commit()
            con.close()

            sub = os.path.join(d, "sub.json")
            # Envia ID 1 como 'rewritten' com o MESMO texto 'Sim.' e esquece o ID 2
            gravar_json(sub, [{"id": 1, "action": "rewritten", "approved_text": "Sim."}])
            r_app = rodar(GERENCIADOR, "apply-subbatch", "--db", db, "--decisions", sub)
            self.assertEqual(r_app.returncode, 0, r_app.stdout)
            self.assertIn("ANTI-GOODHART", r_app.stdout)

            con = sqlite3.connect(db)
            st1 = con.execute("SELECT curation_status FROM entries WHERE id=1").fetchone()[0]
            con.close()
            self.assertEqual(st1, "approved_validated")

            # Fechamento com --require-full-stamp falha porque ID 2 não foi carimbado
            r_val = rodar(VALIDADOR, "--db", db, "--require-full-stamp")
            self.assertNotEqual(r_val.returncode, 0)
            self.assertIn("HARD GATE COBERTURA", r_val.stdout)
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_extract_spotlight_compacto_strip_draft_choice_links_e_pivo(self):
        d = tempfile.mkdtemp()
        try:
            g = os.path.join(d, "glossario.json")
            rodar(GERENCIADOR, "init-glossary", "--glossary", g, "--triad", "ja,en,es", "--tertiary-is-pivot")

            db = os.path.join(d, "cat.sqlite")
            con = sqlite3.connect(db)
            con.execute(
                "CREATE TABLE entries (id INTEGER PRIMARY KEY, scene_id TEXT, original TEXT, "
                "draft_text TEXT, approved_text TEXT, curation_status TEXT, next_ids TEXT)"
            )
            for i in range(1, 51):
                cena = "S1" if i <= 20 else ("S2" if i <= 40 else "S_BRANCH")
                nxt = "45" if i == 15 else ""
                st = "approved_rewritten" if i == 1 else ""
                con.execute(
                    "INSERT INTO entries VALUES (?,?,?,?,?,?,?)",
                    (i, cena, f"orig {i}", f"rascunho {i}", f"aprov {i}" if i == 1 else f"rasc {i}", st, nxt),
                )
            con.commit()
            con.close()

            # Lookup indexado O(log N)
            parcial = carregar_linhas_por_ids_sqlite(db, "entries", "id", [1, "15"])
            self.assertEqual(set(parcial.keys()), {"1", "15"})

            out = os.path.join(d, "dossie.json")
            r = rodar(
                GERENCIADOR, "extract-spotlight", "--glossary", g, "--db", db,
                "--scene-col", "scene_id", "--scene-id", "S1",
                "--choice-links-col", "next_ids", "--strip-draft", "--output", out,
            )
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            texto_bruto = ler_texto(out)
            self.assertLess(len(texto_bruto.splitlines()), 160, "Formato compacto deve caber em poucas linhas")

            pacote = ler_json(out)
            # Linha 1 já era aprovada -> mantém approved_text; linha 2 não era aprovada -> limpa e sem draft_text
            self.assertEqual(pacote["block_entries"][0]["approved_text"], "aprov 1")
            self.assertEqual(pacote["block_entries"][1]["approved_text"], "")
            self.assertNotIn("draft_text", pacote["block_entries"][1])
            # Ramo distante 45 puxado automaticamente para branch_context_readonly
            ids_ramos = [x["id"] for x in pacote.get("branch_context_readonly", [])]
            self.assertIn(45, ids_ramos)
            # Diretrizes ativas incluem aviso de pivô e strip-draft
            diretrizes = " ".join(pacote["recency_anchor"]["active_guidelines"])
            self.assertIn("PIVÔ", diretrizes)
            self.assertIn("--strip-draft", diretrizes)
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_mqm_report_reprova_proposta_red_team_que_viola_hard_gate(self):
        d = tempfile.mkdtemp()
        try:
            db = os.path.join(d, "cat.sqlite")
            con = sqlite3.connect(db)
            con.execute("CREATE TABLE entries (id INTEGER PRIMARY KEY, original TEXT, approved_text TEXT)")
            con.execute("INSERT INTO entries VALUES (10, '<color=red>危ない！</color>', '<color=red>Cuidado!</color>')")
            con.commit()
            con.close()

            parecer_ruim = os.path.join(d, "mqm_ruim.json")
            gravar_json(parecer_ruim, {
                "scene_id": "S1",
                "curator_model": "flash",
                "auditor_model": "pro",
                "evaluated_lines_count": 50,
                "issues": [{
                    "id": 10,
                    "mqm_category": "Style/Subtext-Beat",
                    "criterion": 2,
                    "severity": "major",
                    "diagnosis": "Teste de perda de tag.",
                    "proposed_text": "Cuidado! *suspiro*",
                }],
            })
            r = rodar(GERENCIADOR, "mqm-report", "--report", parecer_ruim, "--db", db)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("HARD GATE RED TEAM", r.stdout)
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_ciclo_fase4_audit_canon_source_hash_e_fase6_lqa(self):
        d = tempfile.mkdtemp()
        try:
            g = os.path.join(d, "glossario.json")
            rodar(GERENCIADOR, "init-glossary", "--glossary", g, "--triad", "ja,en,es")

            db = os.path.join(d, "cat.sqlite")
            con = sqlite3.connect(db)
            con.execute(
                "CREATE TABLE entries (id INTEGER PRIMARY KEY, scene_id TEXT, speaker TEXT, "
                "original TEXT, approved_text TEXT)"
            )
            con.executemany("INSERT INTO entries VALUES (?,?,?,?,?)", [
                (1, "S1", "Aldric", "暁の剣を抜け！", "Rascunho 1"),
                (2, "S1", "Guarda", "来てくれてよかった。", "Rascunho 2"),
            ])
            con.commit()
            con.close()

            # Bloco 1 curado ANTES de '暁の剣' entrar no glossário
            sub1 = os.path.join(d, "sub1.json")
            gravar_json(sub1, [
                {"id": 1, "action": "rewritten", "approved_text": "Empunhe a Lâmina da Manhã!"},
                {"id": 2, "action": "pending_ingame", "approved_text": "Que bom que você veio.", "note": "Checar gênero na cutscene."},
            ])
            self.assertEqual(rodar(GERENCIADOR, "apply-subbatch", "--db", db, "--decisions", sub1).returncode, 0)

            # Mais tarde, no Bloco 8, '暁の剣' é canonizado como 'Espada da Aurora'
            delta = os.path.join(d, "delta.json")
            gravar_json(delta, {"terms": {"sword": {"source_ja": "暁の剣", "canonical_pt": "Espada da Aurora"}}})
            self.assertEqual(rodar(GERENCIADOR, "write-back", "--glossary", g, "--delta", delta).returncode, 0)

            # Fase 4: audit-canon flagra deriva retroativa no ID 1!
            r_aud = rodar(GERENCIADOR, "audit-canon", "--db", db, "--glossary", g, "--fail-on-drift")
            self.assertNotEqual(r_aud.returncode, 0)
            self.assertIn("DERIVA RETROATIVA", r_aud.stdout)

            # Simula patch do jogo alterando o texto original do ID 1 após a curadoria
            con = sqlite3.connect(db)
            con.execute("UPDATE entries SET original='暁の剣を今すぐ抜け！' WHERE id=1")
            con.commit()
            con.close()
            rel_aud = auditar_canone_global(db, ler_json(g))
            self.assertEqual(rel_aud["stale_source_hash_count"], 1)

            # Fase 6: export-lqa + resolve-lqa
            lqa_json = os.path.join(d, "lqa.json")
            lqa_md = os.path.join(d, "lqa.md")
            r_exp = rodar(GERENCIADOR, "export-lqa", "--db", db, "--output", lqa_json, "--markdown", lqa_md)
            self.assertEqual(r_exp.returncode, 0, r_exp.stdout)
            self.assertEqual(ler_json(lqa_json)["total_pending_ingame"], 1)
            self.assertIn("Checar gênero na cutscene", ler_texto(lqa_md))

            res_json = os.path.join(d, "res.json")
            gravar_json(res_json, [{"id": 2, "approved_text": "Ainda bem que o senhor chegou.", "note": "Guarda masculino dirige-se ao rei."}])
            r_res = rodar(GERENCIADOR, "resolve-lqa", "--db", db, "--resolutions", res_json)
            self.assertEqual(r_res.returncode, 0, r_res.stdout + r_res.stderr)

            con = sqlite3.connect(db)
            st2 = con.execute("SELECT curation_status FROM entries WHERE id=2").fetchone()[0]
            con.close()
            self.assertEqual(st2, "approved_lqa")
        finally:
            shutil.rmtree(d, ignore_errors=True)


class TestV600Melhorias(unittest.TestCase):
    """Cobre a arquitetura v6.0.0: Díade JA+EN, Tradução Direta sem rascunho, Inline Pinning,
    Poda Contextual da address_matrix, exclude_compounds CJK, query-glossary, filtro de densidade
    de voz, Rolling Tail e detector de Context Rot por compressão anômala."""

    def test_diade_padrao_strip_draft_nativo_e_remocao_terceiro_idioma(self):
        d = tempfile.mkdtemp()
        try:
            g = os.path.join(d, "glossario.json")
            r_init = rodar(GERENCIADOR, "init-glossary", "--glossary", g, "--dyad", "ja,en")
            self.assertEqual(r_init.returncode, 0, r_init.stdout + r_init.stderr)
            g_dados = ler_json(g)
            self.assertEqual(g_dados["metadata"]["dyad_languages"], {"primary_sovereign": "ja", "secondary_structural": "en"})
            self.assertIsNone(g_dados["metadata"]["triad_languages"]["tertiary_tiebreaker"])

            db = os.path.join(d, "cat.sqlite")
            con = sqlite3.connect(db)
            con.execute(
                "CREATE TABLE entries (id INTEGER PRIMARY KEY, scene_id TEXT, original TEXT, "
                "text_en TEXT, text_es TEXT, draft_text TEXT, approved_text TEXT, curation_status TEXT)"
            )
            con.executemany(
                "INSERT INTO entries VALUES (?,?,?,?,?,?,?,?)",
                [
                    (1, "S1", "行くぞ。", "Let's go.", "Vamos.", "Rascunho 1", "Vamos nessa.", "approved_direct"),
                    (2, "S1", "待て！", "Wait!", "¡Espera!", "Rascunho 2", "Rascunho antigo", ""),
                ],
            )
            con.commit()
            con.close()

            out = os.path.join(d, "dossie.json")
            # Sem passar --strip-draft explicitamente: deve ocultar rascunho e 3º idioma por padrão!
            r_ext = rodar(
                GERENCIADOR, "extract-spotlight", "--glossary", g, "--db", db,
                "--scene-col", "scene_id", "--scene-id", "S1", "--output", out,
            )
            self.assertEqual(r_ext.returncode, 0, r_ext.stdout + r_ext.stderr)
            pacote = ler_json(out)
            self.assertEqual(pacote["block_entries"][0]["approved_text"], "Vamos nessa.")
            self.assertEqual(pacote["block_entries"][1]["approved_text"], "")
            self.assertNotIn("draft_text", pacote["block_entries"][1])
            self.assertNotIn("text_es", pacote["block_entries"][1])
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_inline_term_pins_e_exclude_compounds_cjk(self):
        gl = {
            "characters": {},
            "terms": {
                "ki": {
                    "source_ja": "気",
                    "canonical_pt": "Ki",
                    "gender": "M",
                    "number": "S",
                    "exclude_compounds": ["気持ち", "元気", "気配"],
                },
                "sword_of_dawn": {
                    "source_ja": "暁の剣",
                    "source_en": "Sword of Dawn",
                    "canonical_pt": "Espada da Aurora",
                    "gender": "F",
                    "number": "S",
                },
            },
            "leitmotivs": {},
        }
        # '気持ち' e '元気' NÃO devem disparar falso positivo para o termo '気' ('Ki')
        s_falso = extrair_spotlight_do_glossario(
            gl, [{"id": 1, "original": "今日は気持ちがいいし、元気だ！"}], []
        )
        self.assertNotIn("ki", s_falso["matched_terms"])
        desvios_falso = auditar_dossie_terminologia(
            "今日は気持ちがいいし、元気だ！",
            "Hoje estou me sentindo muito bem e animado!",
            gl,
        )
        self.assertEqual(desvios_falso, [])

        # Mas quando '気' e '暁の剣' ocorrem de verdade, casam e geram _pins inline na linha!
        d = tempfile.mkdtemp()
        try:
            g = os.path.join(d, "g.json")
            gravar_json(g, gl)
            bloco_json = os.path.join(d, "bloco.json")
            gravar_json(bloco_json, [
                {"id": 10, "original": "今日は元気だ。", "text_en": "I feel great today."},
                {"id": 11, "original": "暁の剣から強い気を感じる！", "text_en": "I sense strong Ki from the Sword of Dawn!"},
            ])
            out = os.path.join(d, "dossie.json")
            r = rodar(GERENCIADOR, "extract-spotlight", "--glossary", g, "--json", bloco_json, "--output", out)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            pacote = ler_json(out)
            self.assertNotIn("_pins", pacote["block_entries"][0])
            pins_11 = pacote["block_entries"][1].get("_pins", [])
            self.assertEqual(len(pins_11), 2)
            self.assertTrue(any("Espada da Aurora (F,S)" in p for p in pins_11))
            self.assertTrue(any("Ki (M,S)" in p for p in pins_11))
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_poda_contextual_address_matrix_e_query_glossary(self):
        gl = {
            "characters": {
                "aldric": {
                    "canonical_name": "Aldric",
                    "name_ja": "アルドリック",
                    "address_matrix": {
                        "bram": "você (confiança total)",
                        "cyrus": "você (tensão)",
                        "lucian": "você",
                        "helena": "você",
                        "kael": "instrutor(a) / o senhor",
                    },
                },
                "bram": {"canonical_name": "Bram", "name_ja": "ブラム"},
                "cyrus": {"canonical_name": "Cyrus", "name_ja": "サイラス"},
                "lucian": {"canonical_name": "Lucian", "name_ja": "ルシアン"},
                "helena": {"canonical_name": "Helena", "name_ja": "ヘレナ"},
            },
            "terms": {
                "sword_of_dawn": {"source_ja": "暁の剣", "canonical_pt": "Espada da Aurora"},
                "crest_of_flames": {"source_ja": "炎の紋章", "canonical_pt": "Brasão das Chamas"},
            },
            "leitmotivs": {},
        }
        # Na cena só aparecem Aldric e Bram -> Cyrus, Lucian e Helena devem ser podados da address_matrix!
        s = extrair_spotlight_do_glossario(
            gl,
            [{"speaker": "Aldric", "addressee": "Bram", "original": "ブラム、行くぞ。"}],
            [],
        )
        mat_aldric = s["active_cast"]["aldric"]["address_matrix"]
        self.assertIn("bram", mat_aldric)
        self.assertIn("kael", mat_aldric)  # Kael não está cadastrado como NPC ausente, preservado
        self.assertNotIn("cyrus", mat_aldric)
        self.assertNotIn("lucian", mat_aldric)
        self.assertNotIn("helena", mat_aldric)
        self.assertEqual(s["spotlight_stats"]["pruned_address_matrix_entries"], 3)

        # Testa subcomando query-glossary
        d = tempfile.mkdtemp()
        try:
            g = os.path.join(d, "g.json")
            gravar_json(g, gl)
            r_qg = rodar(GERENCIADOR, "query-glossary", "--glossary", g, "--query", "暁の剣", "--section", "terms")
            self.assertEqual(r_qg.returncode, 0, r_qg.stdout + r_qg.stderr)
            res = json.loads(r_qg.stdout)
            self.assertEqual(res["total_matches"], 1)
            self.assertIn("sword_of_dawn", res["results"]["terms"])
            self.assertNotIn("crest_of_flames", res["results"]["terms"])
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_filtro_densidade_voice_exemplars_anti_voice_drift(self):
        active_cast = {"aldric": {"canonical_name": "Aldric"}}
        anteriores = [
            {"id": 1, "speaker": "Aldric", "original": "退くな！夜明けまで陣形を保て！", "approved_text": "Não recuem! Mantenham a formação até o amanhecer!", "curation_status": "approved_direct"},
            {"id": 2, "speaker": "Aldric", "original": "誓いを忘れるな、友よ。", "approved_text": "Jamais esqueça o juramento que fizemos, meu amigo.", "curation_status": "approved_direct"},
            {"id": 3, "speaker": "Aldric", "original": "ああ。", "approved_text": "Sim.", "curation_status": "approved_direct"},
            {"id": 4, "speaker": "Aldric", "original": "なに！？", "approved_text": "O quê?!", "curation_status": "approved_direct"},
        ]
        ex = extrair_exemplos_de_voz(active_cast, anteriores, max_por_personagem=2)
        # Deve ignorar as micro-falas 3 ('Sim.') e 4 ('O quê?!') e retornar as falas substanciais 1 e 2!
        self.assertEqual([x["id"] for x in ex["aldric"]], [1, 2])

    def test_acao_translated_rolling_tail_eco_fronteira_db_e_context_rot_direto(self):
        d = tempfile.mkdtemp()
        try:
            g = os.path.join(d, "g.json")
            rodar(GERENCIADOR, "init-glossary", "--glossary", g, "--dyad", "ja,en")
            db = os.path.join(d, "cat.sqlite")
            con = sqlite3.connect(db)
            con.execute(
                "CREATE TABLE entries (id INTEGER PRIMARY KEY, scene_id TEXT, speaker TEXT, original TEXT, approved_text TEXT)"
            )
            con.executemany(
                "INSERT INTO entries VALUES (?,?,?,?,?)",
                [
                    (1, "S1", "Aldric", "静かに話せ。", ""),
                    (2, "S1", "Bram", "正直に言おう。", ""),
                ],
            )
            con.commit()
            con.close()

            dos = os.path.join(d, "dossie.json")
            rodar(GERENCIADOR, "extract-spotlight", "--glossary", g, "--db", db, "--scene-col", "scene_id", "--scene-id", "S1", "--output", dos)

            # Sub-lote 1 grava apenas a linha 1 com action="translated"
            sub1 = os.path.join(d, "sub1.json")
            gravar_json(sub1, {"scene_id": "S1", "decisions": [{"id": 1, "action": "translated", "approved_text": "Ele falou calmamente."}]})
            r1 = rodar(GERENCIADOR, "apply-subbatch", "--db", db, "--decisions", sub1, "--dossier", dos)
            self.assertEqual(r1.returncode, 0, r1.stdout + r1.stderr)

            # O dossie_cena_ativa.json deve ter sido atualizado in-place com rolling_translated_tail!
            dos_atualizado = ler_json(dos)
            self.assertEqual(dos_atualizado["block_entries"][0]["approved_text"], "Ele falou calmamente.")
            self.assertEqual(dos_atualizado["recency_anchor"]["rolling_translated_tail"][0]["id"], 1)

            # Sub-lote 2 começa na linha 2 com 'Francamente...' -> deve detectar eco de fronteira com a linha 1 já no banco!
            sub2 = os.path.join(d, "sub2.json")
            gravar_json(sub2, {"scene_id": "S1", "decisions": [{"id": 2, "action": "translated", "approved_text": "Francamente, não acredito."}]})
            r2 = rodar(GERENCIADOR, "apply-subbatch", "--db", db, "--decisions", sub2, "--dossier", dos)
            self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)
            self.assertIn("Eco entre falas contíguas (com ID '1')", r2.stdout)

            # Detector de Context Rot na tradução direta (compressão anômala na 2ª metade do bloco)
            itens_compressao = [
                {
                    "id": i,
                    "orig": "これは非常に重要な作戦会議の台詞です。",
                    "trad": "Esta é uma fala completa e bem articulada da reunião estratégica." if i <= 8 else "Fala curta.",
                    "row": {"curation_status": "approved_direct"},
                }
                for i in range(1, 17)
            ]
            m, alertas = calcular_metricas_processo(itens_compressao)
            self.assertTrue(any("COMPRESSÃO ANÔMALA" in a for a in alertas), alertas)
            self.assertLess(m["length_ratio_second_half"], m["length_ratio_first_half"])
        finally:
            shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
