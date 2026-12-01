#!/usr/bin/env python3
"""
Executa um walkthrough completo (fim a fim) da demo em uma cópia temporária do SQLite,
sem alterar os arquivos originais do repositório.

Uso:
    python -B demo/run_demo.py
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile

DEMO_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(DEMO_DIR)
GERENCIADOR = os.path.join(ROOT_DIR, "scripts", "gerenciador_spotlight.py")
VALIDADOR = os.path.join(ROOT_DIR, "scripts", "validador_editorial.py")
ENV = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1"}


def run_step(title: str, cmd: list, expect_fail: bool = False) -> subprocess.CompletedProcess:
    print(f"\n{'=' * 72}\n▶ {title}\n{'=' * 72}")
    res = subprocess.run([sys.executable, *cmd], capture_output=True, text=True, encoding="utf-8", env=ENV)
    if res.stdout.strip():
        print(res.stdout.strip())
    if res.stderr.strip():
        print(res.stderr.strip())
    if expect_fail:
        assert res.returncode != 0, f"Esperava falha (Hard Gate), mas retornou {res.returncode}."
        print("✔ Bloqueio determinístico confirmado (exit code != 0).")
    else:
        assert res.returncode == 0, f"Falha inesperada (exit code {res.returncode})."
        print("✔ Etapa concluída com sucesso (exit code 0).")
    return res


def main() -> None:
    tmp = tempfile.mkdtemp(prefix="curadoria_demo_")
    try:
        db = os.path.join(tmp, "catalogo_demo.sqlite")
        glossary = os.path.join(tmp, "glossario_demo.json")
        dossier = os.path.join(tmp, "dossie_cena_ativa.json")
        lqa_json = os.path.join(tmp, "lqa_pendentes.json")
        lqa_md = os.path.join(tmp, "roteiro_lqa.md")

        shutil.copy2(os.path.join(DEMO_DIR, "catalogo_demo.sqlite"), db)
        shutil.copy2(os.path.join(DEMO_DIR, "glossario_demo.json"), glossary)

        brief = os.path.join(DEMO_DIR, "scene_brief_demo.json")
        sub_erro = os.path.join(DEMO_DIR, "sublote_erro_demo.json")
        sub_ok = os.path.join(DEMO_DIR, "sublote_aprovado_demo.json")

        # 1. Extração do Scene Spotlight
        run_step(
            "1. Extração do Scene Spotlight (strip-draft + poda de address_matrix + _pins + voice_exemplars)",
            [
                GERENCIADOR, "extract-spotlight",
                "--glossary", glossary, "--db", db,
                "--scene-col", "scene_id", "--scene-id", "SCN_01_EMBOSCADA",
                "--voice-samples", "2",
                "--output", dossier,
            ],
        )
        with open(dossier, encoding="utf-8") as f:
            dos_data = json.load(f)
        stats = dos_data["scene_spotlight"]["spotlight_stats"]
        print(
            f"\nResumo do Dossiê:\n"
            f"  • Elenco ativo: {list(dos_data['scene_spotlight']['active_cast'].keys())} "
            f"(de {stats['total_characters_in_master']} no mestre)\n"
            f"  • Entradas podadas da address_matrix: {stats['pruned_address_matrix_entries']}\n"
            f"  • Voice exemplars de Aldric (ignorando micro-fala 'Sim.'): "
            f"{[e['id'] for e in dos_data['scene_spotlight']['voice_exemplars'].get('aldric', [])]}\n"
            f"  • Linhas com _pins inline: {stats['pinned_lines_count']}"
        )
        for row in dos_data["block_entries"]:
            if row.get("_pins"):
                print(f"    - Linha {row['id']}: _pins = {row['_pins']}")
            elif row["id"] == 104:
                print(f"    - Linha 104 ('気持ち'): zero falso positivo de '気 => Ki'!")

        # 2. Validação do Scene Brief (1ª Passagem)
        run_step(
            "2. Validação do Scene Brief da 1ª Passagem (validate-brief)",
            [GERENCIADOR, "validate-brief", "--brief", brief, "--scene-id", "SCN_01_EMBOSCADA"],
        )

        # 3. Hard Gate pegando erros intencionais (rubrica *suspiro*, tag faltando, possessivo antes de {weapon})
        run_step(
            "3. Hard Gate barrando sub-lote defeituoso (rubrica, tag ausente e 'seu {weapon}')",
            [VALIDADOR, "--json", sub_erro, "--db", db, "--dossier", dossier, "--lint"],
            expect_fail=True,
        )

        # 4. Validação do sub-lote curado (2ª Passagem)
        run_step(
            "4. Validação do sub-lote curado (Hard Gate + Soft Gate + CPS + _pins)",
            [
                VALIDADOR, "--json", sub_ok, "--db", db, "--dossier", dossier,
                "--lint", "--duration-col", "duration_ms", "--max-cps", "17",
            ],
        )

        # 5. Aplicação incremental no SQLite + atualização do rolling_translated_tail
        run_step(
            "5. Persistência no SQLite com verificação de brief e dossiê (apply-subbatch)",
            [
                GERENCIADOR, "apply-subbatch",
                "--db", db, "--decisions", sub_ok,
                "--scene-col", "scene_id", "--scene-id", "SCN_01_EMBOSCADA",
                "--require-brief", brief, "--dossier", dossier,
            ],
        )

        # 6. Fechamento do bloco (100% carimbado + checagem de expansão e CPS)
        run_step(
            "6. Fechamento determinístico do bloco (--require-full-stamp)",
            [
                VALIDADOR, "--db", db,
                "--scene-col", "scene_id", "--scene-id", "SCN_01_EMBOSCADA",
                "--dossier", dossier, "--lint", "--require-full-stamp",
                "--expansion-ref-col", "text_en",
                "--duration-col", "duration_ms", "--max-cps", "17",
            ],
        )

        # 7. Auditoria global de cânone (Fase 4) e exportação de LQA in-game (Fase 6)
        run_step(
            "7. Auditoria retroativa de cânone (Fase 4: audit-canon)",
            [GERENCIADOR, "audit-canon", "--db", db, "--glossary", glossary, "--fail-on-drift", "--fail-on-stale-hash"],
        )
        run_step(
            "8. Exportação de pendências visuais para LQA in-game (Fase 6: export-lqa)",
            [GERENCIADOR, "export-lqa", "--db", db, "--output", lqa_json, "--markdown", lqa_md],
        )

        print("\n✅ Demo executada de ponta a ponta com sucesso!")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
