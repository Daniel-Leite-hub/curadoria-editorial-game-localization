#!/usr/bin/env python3
"""
Gera o conjunto de dados demonstrativo (demo/catalogo_demo.sqlite e artefatos JSON)
para testar o pipeline completo da skill curadoria-editorial-game-localization sem
dependências externas.
"""

import json
import os
import sqlite3
import subprocess
import sys

DEMO_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(DEMO_DIR)
GERENCIADOR = os.path.join(ROOT_DIR, "scripts", "gerenciador_spotlight.py")


def build_demo() -> None:
    db_path = os.path.join(DEMO_DIR, "catalogo_demo.sqlite")
    glossary_path = os.path.join(DEMO_DIR, "glossario_demo.json")
    delta_path = os.path.join(DEMO_DIR, "delta_inicial_demo.json")

    if os.path.exists(db_path):
        os.remove(db_path)

    con = sqlite3.connect(db_path)
    con.execute(
        """
        CREATE TABLE entries (
            id INTEGER PRIMARY KEY,
            scene_id TEXT,
            speaker TEXT,
            addressee TEXT,
            original TEXT,
            text_en TEXT,
            text_es TEXT,
            draft_text TEXT,
            approved_text TEXT,
            curation_status TEXT,
            duration_ms INTEGER,
            next_ids TEXT
        )
        """
    )

    # Cena 0 já curada: alimenta voice_exemplars (mostra filtro de densidade ignorando micro-falas)
    rows = [
        (
            1, "SCN_00_PROLOGO", "Aldric", "Kael",
            "退くな！夜明けまで陣形を保て！",
            "Do not fall back! Hold the line until dawn!",
            "¡No retrocedan!",
            "Não recue! Segure a linha!",
            "Não recuem! Mantenham a formação até o amanhecer!",
            "approved_direct", 3600, None,
        ),
        (
            2, "SCN_00_PROLOGO", "Aldric", "Bram",
            "誓いを忘れるな、友よ。必ず迎えに行く。",
            "Never forget our oath, my friend. I will come back for you.",
            "Nunca olvides nuestro juramento.",
            "Não esqueça o juramento.",
            "Jamais esqueça o nosso juramento, meu amigo. Eu vou te buscar, custe o que custar.",
            "approved_direct", 5200, None,
        ),
        (
            3, "SCN_00_PROLOGO", "Aldric", "Bram",
            "ああ。",
            "Yeah.",
            "Sí.",
            "Sim.",
            "Sim.",
            "approved_direct", 900, None,
        ),
        # Cena 1 aberta para curadoria: demonstra strip-draft, _pins, exclude_compounds,
        # poda de address_matrix, divergência JA×EN, variável {weapon}, beat alignment e LQA.
        (
            101, "SCN_01_EMBOSCADA", "Mensageiro", "Aldric",
            "昨日、密書を見たんです！裏切り者は宰相――",
            "I saw the letters yesterday! The one who betrayed us is the chancellor—",
            "¡Vi las cartas ayer! El traidor es el canciller—",
            "Eu vi as cartas ontem! Aquele que nos traiu foi o chanceler—",
            "", "", 4500, None,
        ),
        (
            102, "SCN_01_EMBOSCADA", "Guarda", "Aldric",
            "はい。",
            "Why, certainly!",
            "¡Por supuesto!",
            "Certamente!",
            "", "", 1200, None,
        ),
        (
            103, "SCN_01_EMBOSCADA", "Aldric", "Bram",
            "ブラム、<color=red>暁の剣</color>を抜け！気を集中しろ！",
            "Bram, draw the <color=red>Sword of Dawn</color>! Focus your spirit!",
            "¡Bram, desenfunda la Espada del Alba!",
            "Bram, pegue a <color=red>Espada da Manhã</color>! Foque seu espírito!",
            "", "", 4200, None,
        ),
        (
            104, "SCN_01_EMBOSCADA", "Bram", "Aldric",
            "気持ちは分かりますが、今は{weapon}を構えてください。",
            "I understand how you feel, but please ready your {weapon} for now.",
            "Entiendo cómo te sientes, prepara tu {weapon}.",
            "Eu entendo seu sentimento, mas equipe seu {weapon}.",
            "", "", 4400, None,
        ),
        (
            105, "SCN_01_EMBOSCADA", "Aldric", "Kael",
            "どうか、無茶はしないでください。必ず迎えに行く。",
            "Please, don't do anything reckless. I promise I'll come for you.",
            "Por favor, no hagas nada imprudente.",
            "Por favor, não faça loucuras. Eu vou voltar por você.",
            "", "", 5200, None,
        ),
        (
            106, "SCN_01_EMBOSCADA", "Guarda", "Kael",
            "来てくれてよかった。",
            "I'm glad you're here.",
            "Me alegro de que estés aquí.",
            "Fico feliz que você tenha vindo.",
            "", "", 2400, None,
        ),
    ]

    con.executemany(
        "INSERT INTO entries VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
        rows,
    )
    con.commit()
    con.close()

    # Delta inicial do Glossário Mestre (inclui elenco ausente para demonstrar poda da address_matrix)
    delta_inicial = {
        "dyad_languages": {"primary_sovereign": "ja", "secondary_structural": "en"},
        "global_core": {
            "policies": {
                "honorifics": "adaptar",
                "vocalizations": "hibrida",
                "profanity_ceiling": "igual_ao_original",
                "rating_target": "ClassInd 14",
                "neutral_language": "bloqueada",
                "ascii_punctuation": False,
                "disallow_chars": "",
                "token_policies": {},
            }
        },
        "story_state": {
            "chapter_synopsis": "Cap. 1: Emboscada ao amanhecer expõe possível conspiração do chanceler.",
            "active_plot_threads": [
                "Identidade do arqueiro mascarado",
                "Carta selada do chanceler",
            ],
        },
        "terms": {
            "sword_of_dawn": {
                "source_ja": "暁の剣",
                "source_en": "Sword of Dawn",
                "canonical_pt": "Espada da Aurora",
                "gender": "F",
                "number": "S",
                "exclude_compounds": [],
                "search_tokens": ["Espada da Aurora"],
            },
            "ki": {
                "source_ja": "気",
                "source_en": "Ki",
                "canonical_pt": "Ki",
                "gender": "M",
                "number": "S",
                "exclude_compounds": ["気持ち", "元気", "天気", "本気"],
                "search_tokens": ["Ki"],
            },
        },
        "characters": {
            "aldric": {
                "canonical_name": "Aldric",
                "name_ja": "アルドリック",
                "gender": "M",
                "core_personality": "Príncipe herdeiro cortês e severo consigo mesmo; assume postura firme sob ataque.",
                "current_narrative_state": "Em alerta após o ataque ao mensageiro.",
                "first_person_ja": "私 (watashi) -> 俺 (ore) sob tensão extrema",
                "sentence_endings_ja": "Polido (~desu/~masu) com aliados; imperativo direto em combate",
                "yakuwarigo_compensation": "Sintaxe completa e cortês fora de combate; comandos curtos e diretos em batalha.",
                "canonical_voice_anchors": [
                    {"ja": "どうか、無茶はしないでください。", "pt_br": "Por favor, não cometa nenhuma imprudência."},
                    {"ja": "邪魔だ。そこをどけ。", "pt_br": "Você está no meu caminho. Saia da frente."},
                ],
                "pronoun_policy": "masculino_padrao",
                "voice": "Cortês e contido; direto em comando.",
                "laugh_signature": "Hehe (raro, contido)",
                "address_matrix": {
                    "bram": "você (confiança total)",
                    "kael": "o senhor / a senhora (instrutor)",
                    "cyrus": "você (tensão)",
                    "lucian": "você",
                    "helena": "você",
                },
            },
            "bram": {
                "canonical_name": "Bram",
                "name_ja": "ブラム",
                "gender": "M",
                "core_personality": "Escudeiro leal, pragmático e econômico nas palavras.",
                "current_narrative_state": "Protegendo o flanco de Aldric.",
                "first_person_ja": "俺 (ore) / 私 (watashi) diante do príncipe",
                "yakuwarigo_compensation": "Respostas curtas, respeitosas e sem floreios.",
                "pronoun_policy": "masculino_padrao",
                "voice": "Grave, sereno e objetivo.",
                "address_matrix": {"aldric": "Vossa Alteza"},
            },
            "cyrus": {"canonical_name": "Cyrus", "name_ja": "サイラス", "gender": "M"},
            "lucian": {"canonical_name": "Lucian", "name_ja": "ルシアン", "gender": "M"},
            "helena": {"canonical_name": "Helena", "name_ja": "ヘレナ", "gender": "F"},
        },
        "leitmotivs": {
            "promessa_infancia": {
                "phrase_ja": "必ず迎えに行く",
                "search_roots": ["必ず迎えに行"],
                "canonical_pt": "Eu vou te buscar, custe o que custar.",
                "first_occurrence": "SCN_00_PROLOGO",
                "occurrences": ["SCN_00_PROLOGO"],
            }
        },
        "last_scene_handoff": {
            "last_scene_id": "SCN_00_PROLOGO",
            "last_line_id": 3,
            "location_and_situation": "Fronteira norte, minutos antes da emboscada.",
            "emotional_state": "Vigilância tensa.",
            "active_hooks": ["Carta selada do chanceler"],
        },
    }

    with open(delta_path, "w", encoding="utf-8") as f:
        json.dump(delta_inicial, f, ensure_ascii=False, indent=2)

    env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1"}
    subprocess.run(
        [sys.executable, GERENCIADOR, "init-glossary", "--glossary", glossary_path,
         "--project-name", "Demo Crônicas da Aurora", "--dyad", "ja,en", "--force"],
        check=True, env=env,
    )
    subprocess.run(
        [sys.executable, GERENCIADOR, "write-back", "--glossary", glossary_path, "--delta", delta_path],
        check=True, env=env,
    )
    # Remove backup temporário da inicialização limpa
    bak = f"{glossary_path}.bak"
    if os.path.exists(bak):
        os.remove(bak)

    # 1ª Passagem: scene_brief_demo.json
    scene_brief = {
        "scene_id": "SCN_01_EMBOSCADA",
        "physical_setting_and_action": "Acampamento em ruínas ao amanhecer sob emboscada; mensageiro ferido tenta revelar o mandante antes de ser atingido.",
        "turning_point": {
            "line_id": 101,
            "description": "O mensageiro é cortado por uma flecha no instante exato em que pronuncia 'chanceler'."
        },
        "interlocution_map": [
            {
                "speaker": "Mensageiro",
                "direct_addressee": "Aldric",
                "overhearers": ["Bram", "Kael", "Guarda"],
                "gender_and_number": "Mensageiro (M,S) -> Aldric (M,S)"
            },
            {
                "speaker": "Guarda",
                "direct_addressee": "Kael",
                "overhearers": ["Aldric", "Bram"],
                "gender_and_number": "Guarda (gênero não marcado,S) -> Kael (variável,S)"
            }
        ],
        "character_arcs": {
            "aldric": {
                "entry_state": "Cortês e controlado",
                "exit_state": "Em alerta de combate protegendo os aliados"
            },
            "bram": {
                "entry_state": "Pragmático e atento",
                "exit_state": "Firme na defesa imediata"
            }
        },
        "register_and_intensity_profile": {
            "dominant_register": "Militar cortês em Aldric e Bram; fala urgente e direta no mensageiro e guarda",
            "emotional_temperature": "Tensão aguda de emboscada",
            "anti_ennoblement_guardrails": "Não enobrecer 'はい。' (102) seguindo o EN; manter construção invariável para Kael e blindar {weapon} na linha 104."
        },
        "ja_en_divergence_watch": [
            {
                "line_id": 102,
                "ja_nuance": "「はい。」— resposta seca de soldado em combate.",
                "en_divergence": "EN enobreceu como 'Why, certainly!'.",
                "pt_strategy": "Traduzir diretamente do JA como 'Sim!'."
            }
        ]
    }
    with open(os.path.join(DEMO_DIR, "scene_brief_demo.json"), "w", encoding="utf-8") as f:
        json.dump(scene_brief, f, ensure_ascii=False, indent=2)

    # Sub-lote com erros intencionais (demonstra Hard Gate barrando bugs reais)
    sublote_erro = {
        "scene_id": "SCN_01_EMBOSCADA",
        "decisions": [
            {
                "id": 103,
                "action": "translated",
                "approved_text": "*suspiro* Bram, saque a Espada da Aurora e foque o Ki!"
            },
            {
                "id": 104,
                "action": "translated",
                "approved_text": "Eu entendo como se sente, mas prepare seu {weapon} agora."
            }
        ]
    }
    with open(os.path.join(DEMO_DIR, "sublote_erro_demo.json"), "w", encoding="utf-8") as f:
        json.dump(sublote_erro, f, ensure_ascii=False, indent=2)

    # Sub-lote corrigido e aprovado (passa Hard Gate + Soft Gate + --require-full-stamp)
    sublote_ok = {
        "scene_id": "SCN_01_EMBOSCADA",
        "decisions": [
            {
                "id": 101,
                "action": "translated",
                "approved_text": "Eu vi as cartas ontem! Quem nos traiu foi o chanceler—",
                "note": "Beat alignment: revelação no ponto exato do corte."
            },
            {
                "id": 102,
                "action": "translated",
                "approved_text": "Sim!",
                "note": "Fiel ao JA (descartado o enobrecimento do EN 'Why, certainly!')."
            },
            {
                "id": 103,
                "action": "translated",
                "approved_text": "Bram, saque a <color=red>Espada da Aurora</color>! Concentre o Ki!",
                "note": "Paridade de tag + _pins canônicos."
            },
            {
                "id": 104,
                "action": "translated",
                "approved_text": "Eu entendo como se sente, mas empunhe {weapon} agora, por favor.",
                "note": "Variável {weapon} blindada sem artigo/possessivo + 気持ち não disparou falso positivo de Ki."
            },
            {
                "id": 105,
                "action": "translated",
                "approved_text": "Por favor, não cometa nenhuma imprudência. Eu vou te buscar, custe o que custar.",
                "note": "Âncora de voz + leitmotiv exato."
            },
            {
                "id": 106,
                "action": "pending_ingame",
                "approved_text": "Que bom que você veio.",
                "note": "Confirmar na cutscene se o guarda tem marcação visual de gênero."
            }
        ]
    }
    with open(os.path.join(DEMO_DIR, "sublote_aprovado_demo.json"), "w", encoding="utf-8") as f:
        json.dump(sublote_ok, f, ensure_ascii=False, indent=2)

    print("Demo gerada com sucesso em:", DEMO_DIR)


if __name__ == "__main__":
    build_demo()
