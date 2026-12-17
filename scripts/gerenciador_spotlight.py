#!/usr/bin/env python3
"""
gerenciador_spotlight.py (v7.5.0)
Utilitário determinístico para operação da Arquitetura Escalável do Glossário Vivo
(Glossário Mestre + Scene Spotlight com Inline Pinning e Poda Contextual de Matriz),
Tradução Autoral Direta em Díade (JA Soberano + EN Estrutural -> PT-BR, sem rascunho prévio),
Memória Narrativa em 3 Horizontes (story_state + estado por personagem + rolling tail),
persistência incremental em sub-lotes de 35-50 falas calibrados para LLMs de raciocínio profundo,
auditoria retroativa de cânone (Fase 4) e fechamento de LQA in-game (Fase 6).

Changelog v6.0.0:
- Díade Soberana (--dyad ja,en padrão em init-glossary) e Tradução Direta Nativa:
  extract-spotlight oculta por padrão rascunhos não aprovados (draft_text / automatic_text)
  e colunas de 3º idioma quando em modo Díade (--keep-draft opcional para legado).
- Arquitetura Escalável do Glossário para Projetos Gigantes:
  1. Inline Term & Leitmotiv Pinning ('_pins' por fala em block_entries): anota diretamente
     em cada linha do diálogo os termos/leitmotivs que ocorrem naquela fala específica.
  2. Poda Contextual da address_matrix: remove das fichas do elenco ativo as relações com
     personagens do glossário que não estão presentes nem citados na cena.
  3. Proteção Anti-Falso-Positivo CJK ('exclude_compounds' / 'negative_tokens'): evita que
     termos curtos em kanji casem dentro de palavras compostas irrelevantes.
  4. Novo subcomando 'query-glossary': busca indexada no Glossário Mestre sem carregar o
     arquivo JSON completo na janela do modelo.
- Memória Narrativa e Blindagem de Personalidade (Anti-Voice Drift):
  1. 'story_state' (chapter_synopsis + active_plot_threads) e 'current_narrative_state' por
     personagem no Glossário Mestre.
  2. 'canonical_voice_anchors' fixos por personagem + filtro de densidade em
     extrair_exemplos_de_voz() (prioriza falas substanciais sobre micro-falas como 'Sim.').
  3. Rolling Tail & Fronteira Entre Sub-Lotes: apply-subbatch atualiza dossie_cena_ativa.json
     in-place com as linhas recém-traduzidas e audita eco de fronteira com a última fala
     gravada no SQLite do sub-lote anterior.
  4. 'ja_en_divergence_watch' validado no scene_brief.json da 1ª Passagem.
"""

import os
import re
import sys
import json
import glob
import shutil
import sqlite3
import argparse
from datetime import datetime, timezone
from typing import Dict, List, Any, Optional, Set, Tuple

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

from validador_editorial import (  # noqa: E402
    VERSION,
    ValidationConfig,
    ASCII_PUNCTUATION_FORBIDDEN,
    validar_hard_gate,
    auditar_estilo_editorial,
    auditar_ecos_fronteira,
    auditar_dossie_terminologia,
    compilar_indice_terminologia,
    extrair_politicas_dossie,
    validar_identificador_sql,
    abrir_sqlite_somente_leitura,
    calcular_hash_origem,
    normalizar_texto_busca,
    casa_no_corpus,
    remover_controles_para_lint,
    chave_id_natural,
    id_no_intervalo,
    primeiro_texto,
    carregar_linhas_sqlite,
    carregar_linhas_por_ids_sqlite,
    configurar_saida_utf8,
    configurar_tags_colchete,
    normalizar_lista_variaveis,
    normalizar_lista_tags_controle,
    COLUNAS_FALLBACK_TRADUCAO,
)

# O formato dos glossários clássicos não mudou com a nova CLI.
GLOSSARY_SCHEMA = "6.0.0"

DEFAULT_MASTER_GLOSSARY: Dict[str, Any] = {
    "metadata": {
        "schema_version": GLOSSARY_SCHEMA,
        "updated_at": "",
        "dyad_languages": {
            "primary_sovereign": "ja",
            "secondary_structural": "en",
        },
        "triad_languages": {
            "primary_sovereign": "ja",
            "secondary_structural": "en",
            "tertiary_tiebreaker": None,
            "tertiary_is_pivot_from_secondary": False,
        },
        "canon_change_log": [],
        "handoff_history": [],
    },
    "global_core": {
        "project_name": "",
        "curator_target_model": "high-reasoning-llm",
        "protagonists": {},
        "macro_policies": [
            "Tradução Autoral Direta da Díade (JA Soberano + EN Estrutural -> PT-BR): traduzir diretamente da fonte japonesa com apoio estrutural do inglês, sem comparar com rascunho prévio em PT-BR.",
            "Equivalência de registro e intensidade (P0): preservar a temperatura, concisão e subtexto do JA; não enobrecer léxico nem herdar adições/apagamentos do EN.",
            "Sociolinguística do PB: dêixis binária (esse/aquele), objeto nulo ('Vi ontem'), próclise inicial ('Me diz') e 'a gente' na fala coloquial; ternária e clíticos cultos apenas no registro formal/solene.",
            "Zero rubricas teatrais (*suspiro*); emissão vocal conforme policies.vocalizations.",
            "Hierarquia de blindagem de tokens procedurais (engine > reestruturação natural > anunciativa).",
        ],
        "policies": {
            "honorifics": "",
            "vocalizations": "",
            "profanity_ceiling": "igual_ao_original",
            "rating_target": "",
            "neutral_language": "bloqueada",
            "disallow_chars": "",
            "ascii_punctuation": False,
            "token_policies": {},
        },
    },
    "story_state": {
        "chapter_synopsis": "",
        "active_plot_threads": [],
    },
    "terms": {},
    "characters": {},
    "leitmotivs": {},
    "last_scene_handoff": {
        "last_scene_id": None,
        "last_line_id": None,
        "location_and_situation": "Início do projeto / Sem cena anterior registrada.",
        "emotional_state": "Neutro.",
        "active_hooks": [],
    },
}

HANDOFF_REQUIRED_KEYS = ("last_scene_id", "last_line_id", "location_and_situation", "emotional_state", "active_hooks")
HANDOFF_HISTORY_MAX = 50

CAMPOS_CANONICOS: Dict[str, Tuple[str, ...]] = {
    "terms": ("canonical_pt", "pt_br", "gender", "number"),
    "characters": ("canonical_name", "gender"),
    "leitmotivs": ("canonical_pt",),
}

ACOES_VALIDAS: Dict[str, str] = {
    "translated": "approved_direct",
    "traduzida": "approved_direct",
    "direct": "approved_direct",
    "curated": "approved_direct",
    "approved_direct": "approved_direct",
    "rewritten": "approved_rewritten",
    "reescrita": "approved_rewritten",
    "approved_rewritten": "approved_rewritten",
    "validated": "approved_validated",
    "approved": "approved_validated",
    "mantida": "approved_validated",
    "approved_validated": "approved_validated",
    "pending_ingame": "pendente_verificacao_ingame",
    "pendente_verificacao_ingame": "pendente_verificacao_ingame",
    "approved_lqa": "approved_lqa",
}

COLUNAS_METADADOS_REGEX = re.compile(
    r"(?:^id$|_id$|^id_|status|note|nota|path|file|arquivo|offset|pointer|ponteiro|hash|_at$|"
    r"^scene|^cena|order|ordem|index|indice|size|length|flag|axis|eixo|duration|duracao|next_id|branch|^_pins$)",
    re.IGNORECASE,
)

COLUNAS_RASCUNHO_STRIP = ("draft_text", "automatic_text", "automatic", "mt_text", "raw_deepl")
COLUNAS_TERCEIRO_IDIOMA_STRIP = ("text_es", "es", "spanish", "text_tertiary", "tertiary_text")


def carregar_json(caminho: str) -> Any:
    with open(caminho, "r", encoding="utf-8") as f:
        return json.load(f)


def _serializar_json_compacto_por_lista(dados: Dict[str, Any], chaves_compactas: Set[str]) -> str:
    """
    Formata um dicionário JSON legível (indent=2), mas mantém cada elemento das listas em
    'chaves_compactas' em uma única linha. Reduz um dossiê de 250 falas de ~3.200 para ~320
    linhas (100% RFC 8259 válido), cabendo em uma única chamada de leitura do agente.
    """
    partes_topo: List[str] = ["{"]
    itens_topo = list(dados.items())
    for idx_k, (chave, valor) in enumerate(itens_topo):
        virgula_topo = "," if idx_k < len(itens_topo) - 1 else ""
        chave_json = json.dumps(chave, ensure_ascii=False)
        if chave in chaves_compactas and isinstance(valor, list):
            if not valor:
                partes_topo.append(f"  {chave_json}: []{virgula_topo}")
            else:
                partes_topo.append(f"  {chave_json}: [")
                for idx_el, elem in enumerate(valor):
                    v_el = "," if idx_el < len(valor) - 1 else ""
                    linha_el = json.dumps(elem, ensure_ascii=False)
                    partes_topo.append(f"    {linha_el}{v_el}")
                partes_topo.append(f"  ]{virgula_topo}")
        else:
            bloco = json.dumps(valor, ensure_ascii=False, indent=2)
            linhas_bloco = bloco.split("\n")
            primeira = f"  {chave_json}: {linhas_bloco[0]}"
            if len(linhas_bloco) == 1:
                partes_topo.append(f"{primeira}{virgula_topo}")
            else:
                partes_topo.append(primeira)
                for lb in linhas_bloco[1:-1]:
                    partes_topo.append(f"  {lb}")
                partes_topo.append(f"  {linhas_bloco[-1]}{virgula_topo}")
    partes_topo.append("}")
    return "\n".join(partes_topo) + "\n"


def salvar_json_atomico(
    caminho: str,
    dados: Any,
    backup: bool = True,
    keep_backups: int = 30,
    chaves_compactas: Optional[Set[str]] = None,
) -> Optional[str]:
    """
    Grava JSON em arquivo temporário e substitui atomicamente. Com backup=True,
    mantém '<arquivo>.bak' e cópia datada em '.backups/'.
    """
    caminho_abs = os.path.abspath(caminho)
    pasta = os.path.dirname(caminho_abs) or "."
    os.makedirs(pasta, exist_ok=True)
    tmp_path = f"{caminho_abs}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        if chaves_compactas and isinstance(dados, dict):
            f.write(_serializar_json_compacto_por_lista(dados, chaves_compactas))
        else:
            json.dump(dados, f, ensure_ascii=False, indent=2)

    backup_datado = None
    if backup and os.path.exists(caminho_abs):
        shutil.copy2(caminho_abs, f"{caminho_abs}.bak")
        pasta_bk = os.path.join(pasta, ".backups")
        os.makedirs(pasta_bk, exist_ok=True)
        base, ext = os.path.splitext(os.path.basename(caminho_abs))
        carimbo = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        backup_datado = os.path.join(pasta_bk, f"{base}.{carimbo}{ext or '.json'}")
        shutil.copy2(caminho_abs, backup_datado)
        if keep_backups and keep_backups > 0:
            antigos = sorted(glob.glob(os.path.join(pasta_bk, f"{glob.escape(base)}.*{ext or '.json'}")))
            for velho in antigos[:-keep_backups]:
                try:
                    os.remove(velho)
                except OSError:
                    pass

    os.replace(tmp_path, caminho_abs)
    return backup_datado


def agora_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


# ============================================================================
# 1. INICIALIZAÇÃO E CONSULTA INDEXADA DO GLOSSÁRIO MESTRE
# ============================================================================

def cmd_init_glossary(args: argparse.Namespace) -> None:
    if os.path.exists(args.glossary) and not args.force:
        print(f"Glossário Mestre já existe em '{args.glossary}'. Use --force para recriar (um backup datado será feito).")
        return

    dados = json.loads(json.dumps(DEFAULT_MASTER_GLOSSARY))
    dados["metadata"]["updated_at"] = agora_iso()
    if args.project_name:
        dados["global_core"]["project_name"] = args.project_name

    dyad_raw = getattr(args, "dyad", "") or ""
    triad_raw = getattr(args, "triad", "") or ""
    if dyad_raw:
        partes = [p.strip() for p in dyad_raw.split(",") if p.strip()]
        if len(partes) != 2:
            print("[ERRO] --dyad exige exatamente dois códigos (ex.: ja,en).")
            sys.exit(2)
        dados["metadata"]["dyad_languages"] = {
            "primary_sovereign": partes[0],
            "secondary_structural": partes[1],
        }
        dados["metadata"]["triad_languages"] = {
            "primary_sovereign": partes[0],
            "secondary_structural": partes[1],
            "tertiary_tiebreaker": None,
            "tertiary_is_pivot_from_secondary": False,
        }
    elif triad_raw:
        partes = [p.strip() for p in triad_raw.split(",") if p.strip()]
        if len(partes) not in (2, 3):
            print("[ERRO] --triad/--dyad exige dois (ja,en) ou três códigos (ex.: ja,en,es).")
            sys.exit(2)
        dados["metadata"]["dyad_languages"] = {
            "primary_sovereign": partes[0],
            "secondary_structural": partes[1],
        }
        dados["metadata"]["triad_languages"] = {
            "primary_sovereign": partes[0],
            "secondary_structural": partes[1],
            "tertiary_tiebreaker": partes[2] if len(partes) == 3 else None,
            "tertiary_is_pivot_from_secondary": bool(args.tertiary_is_pivot) if len(partes) == 3 else False,
        }
    elif args.tertiary_is_pivot:
        dados["metadata"]["triad_languages"]["tertiary_is_pivot_from_secondary"] = True

    salvar_json_atomico(args.glossary, dados)
    print(f"Glossário Mestre inicializado com sucesso em '{args.glossary}'.")


def consultar_glossario_mestre(
    glossario_mestre: Dict[str, Any],
    query: str,
    section: str = "all",
    limit: int = 20,
) -> Dict[str, Any]:
    """
    Busca indexada NFKC + morfológica no Glossário Mestre sem precisar carregar o arquivo
    inteiro na janela de contexto do modelo quando o glossário fica muito grande.
    """
    q_norm = normalizar_texto_busca(query.strip())
    secoes_alvo = ("terms", "characters", "leitmotivs") if section == "all" else (section,)
    resultados: Dict[str, Dict[str, Any]] = {}
    total_matches = 0

    for sec in secoes_alvo:
        bloco = glossario_mestre.get(sec)
        if not isinstance(bloco, dict):
            continue
        achados_sec: Dict[str, Any] = {}
        if query in bloco and total_matches < limit:
            achados_sec[query] = bloco[query]
            total_matches += 1
        for k, v in bloco.items():
            if k == query:
                continue
            if total_matches >= limit:
                break
            texto_serial = normalizar_texto_busca(f"{k} " + json.dumps(v, ensure_ascii=False))
            if not q_norm or q_norm in texto_serial or casa_no_corpus(q_norm, texto_serial):
                achados_sec[k] = v
                total_matches += 1
        if achados_sec:
            resultados[sec] = achados_sec

    return {
        "query": query,
        "section": section,
        "total_matches": total_matches,
        "results": resultados,
    }


def cmd_query_glossary(args: argparse.Namespace) -> None:
    if not os.path.exists(args.glossary):
        print(f"[ERRO] Glossário Mestre não encontrado em '{args.glossary}'.")
        sys.exit(2)
    glossario = carregar_json(args.glossary)
    res = consultar_glossario_mestre(glossario, query=args.query, section=args.section, limit=args.limit)
    print(json.dumps(res, ensure_ascii=False, indent=2))


# ============================================================================
# 2. EXTRAÇÃO DETERMINÍSTICA DO SCENE SPOTLIGHT + INLINE PINNING + PODA DE MATRIZ
# ============================================================================

normalizar_texto = normalizar_texto_busca


def _coletar_texto_corpus(registros: List[Dict[str, Any]], text_cols: Optional[Set[str]] = None) -> str:
    """Concatena apenas colunas de TEXTO de diálogo (exclui status, notas, caminhos, IDs)."""
    partes: List[str] = []
    for r in registros:
        for chave, valor in r.items():
            if not isinstance(valor, str) or not valor:
                continue
            if text_cols is not None:
                if chave not in text_cols:
                    continue
            elif COLUNAS_METADADOS_REGEX.search(chave):
                continue
            partes.append(valor)
    return normalizar_texto("\n".join(partes))


def _candidatos(
    chave: str,
    dados: Any,
    prefixos: Tuple[str, ...],
    campos_exatos: Tuple[str, ...],
    campos_lista: Tuple[str, ...],
) -> Set[str]:
    cands: Set[str] = {normalizar_texto(chave.strip()), normalizar_texto(chave.replace("_", " ").strip())}
    if isinstance(dados, dict):
        for k, v in dados.items():
            if isinstance(v, str) and v.strip() and (k in campos_exatos or k.startswith(prefixos)):
                cands.add(normalizar_texto(v.strip()))
        for campo in campos_lista:
            valores = dados.get(campo) or []
            if isinstance(valores, list):
                cands.update(normalizar_texto(str(a).strip()) for a in valores if isinstance(a, str) and a.strip())
    return {c for c in cands if c}


def filtrar_address_matrix_por_cena(
    address_matrix: Any,
    active_cast: Dict[str, Any],
    characters_mestre: Dict[str, Any],
    corpus_lower: str,
) -> Dict[str, Any]:
    """
    Poda Contextual da address_matrix: quando o glossário cresce (dezenas de personagens),
    remove da matriz do falante as entradas correspondentes a personagens cadastrados no
    Glossário Mestre que NÃO estão em active_cast nem são mencionados no texto da cena.
    """
    if not isinstance(address_matrix, dict) or not address_matrix:
        return {}

    # Identifica personagens do Glossário Mestre que estão comprovadamente AUSENTES da cena
    ausentes_aliases: Set[str] = set()
    ativos_aliases: Set[str] = set()
    for char_k, char_d in characters_mestre.items():
        cands = _candidatos(
            char_k,
            char_d,
            ("name_", "speaker_"),
            ("canonical_name", "original_name", "speaker_id"),
            ("aliases", "speaker_ids"),
        )
        if char_k in active_cast:
            ativos_aliases.update(cands)
        else:
            ausentes_aliases.update(cands)

    filtrada: Dict[str, Any] = {}
    for target_key, regra in address_matrix.items():
        tk_norm = normalizar_texto(str(target_key).strip())
        tk_space = normalizar_texto(str(target_key).replace("_", " ").strip())
        # Se o alvo é um personagem cadastrado no mestre mas ausente da cena e não citado no texto, poda!
        eh_ausente = (tk_norm in ausentes_aliases or tk_space in ausentes_aliases) and (
            tk_norm not in ativos_aliases and tk_space not in ativos_aliases
        )
        if eh_ausente and not casa_no_corpus(tk_space, corpus_lower):
            continue
        filtrada[target_key] = regra
    return filtrada


def anotar_pins_por_linha(
    registros: List[Dict[str, Any]],
    matched_terms: Dict[str, Any],
    matched_leitmotivs: Dict[str, Any],
    text_cols: Optional[Set[str]] = None,
) -> Tuple[List[Dict[str, Any]], int]:
    """
    Inline Term & Leitmotiv Pinning: injeta o campo compacto '_pins' diretamente em cada
    registro de block_entries que contenha um termo ou leitmotiv canônico. Elimina a perda
    de contexto terminológico mesmo em glossários gigantes e cenas longas.
    """
    if not matched_terms and not matched_leitmotivs:
        return registros, 0

    # Pré-compila candidatos e exclusões dos termos casados na cena
    termos_prep = []
    for t_key, t_data in matched_terms.items():
        if not isinstance(t_data, dict):
            continue
        canon_pt = str(t_data.get("canonical_pt") or t_data.get("pt_br") or "").strip()
        if not canon_pt:
            continue
        cands = _candidatos(
            t_key,
            t_data,
            ("source_",),
            ("pt_br", "canonical_pt"),
            ("search_tokens", "aliases", "aliases_pt", "search_roots"),
        )
        excl = (t_data.get("exclude_compounds") or []) + (t_data.get("negative_tokens") or [])
        fonte_label = str(t_data.get("source_ja") or t_data.get("source_en") or t_key).strip()
        gen = str(t_data.get("gender") or "").strip()
        num = str(t_data.get("number") or "").strip()
        morf = f" ({gen},{num})" if gen or num else ""
        termos_prep.append((cands, excl, f"{fonte_label} => {canon_pt}{morf}"))

    lms_prep = []
    for lm_key, lm_data in matched_leitmotivs.items():
        if not isinstance(lm_data, dict):
            continue
        canon_pt = str(lm_data.get("canonical_pt") or "").strip()
        if not canon_pt:
            continue
        cands = _candidatos(
            lm_key,
            lm_data,
            ("phrase_",),
            ("canonical_pt",),
            ("keywords", "search_roots"),
        )
        excl = (lm_data.get("exclude_compounds") or []) + (lm_data.get("negative_tokens") or [])
        fonte_lm = str(lm_data.get("phrase_ja") or lm_data.get("phrase_en") or lm_key).strip()
        lms_prep.append((cands, excl, f"[LEITMOTIV] {fonte_lm} => {canon_pt}"))

    anotados: List[Dict[str, Any]] = []
    linhas_com_pin = 0
    for r in registros:
        copia = dict(r)
        texto_linha = _coletar_texto_corpus([copia], text_cols)
        pins: List[str] = []
        if texto_linha:
            for cands, excl, rotulo in termos_prep:
                if any(casa_no_corpus(c, texto_linha, exclude_compounds=excl) for c in cands):
                    pins.append(rotulo)
            for cands, excl, rotulo in lms_prep:
                if any(casa_no_corpus(c, texto_linha, exclude_compounds=excl) for c in cands):
                    pins.append(rotulo)
        if pins:
            copia["_pins"] = pins
            linhas_com_pin += 1
        anotados.append(copia)
    return anotados, linhas_com_pin


def extrair_spotlight_do_glossario(
    glossario_mestre: Dict[str, Any],
    registros_bloco: List[Dict[str, Any]],
    registros_borda: List[Dict[str, Any]],
    text_cols: Optional[Set[str]] = None,
) -> Dict[str, Any]:
    """
    Filtra deterministicamente o Glossário Mestre contra o texto do bloco e da
    janela de borda, retornando apenas os personagens em cena (com address_matrix podada),
    termos casados (respeitando exclude_compounds), leitmotivs ativos, story_state e handoff.
    """
    todos_registros = registros_borda + registros_bloco
    corpus_lower = _coletar_texto_corpus(todos_registros, text_cols)

    # 1. Elenco em Cena (Active Cast)
    falantes_explicitos: Set[str] = set()
    for r in todos_registros:
        for campo_falante in ("speaker", "character", "actor", "falante", "autor", "addressee", "interlocutor"):
            val = r.get(campo_falante)
            if isinstance(val, str) and val.strip():
                falantes_explicitos.add(normalizar_texto(val.strip()))

    active_cast_raw: Dict[str, Any] = {}
    characters_mestre = glossario_mestre.get("characters", {})
    for char_key, char_data in characters_mestre.items():
        cands = _candidatos(
            char_key,
            char_data,
            ("name_", "speaker_"),
            ("canonical_name", "original_name", "speaker_id"),
            ("aliases", "speaker_ids"),
        )
        if any(c in falantes_explicitos or casa_no_corpus(c, corpus_lower) for c in cands):
            active_cast_raw[char_key] = char_data

    # Aplica poda contextual da address_matrix para cada personagem ativo
    active_cast: Dict[str, Any] = {}
    pruned_matrix_entries = 0
    for char_key, char_data in active_cast_raw.items():
        if isinstance(char_data, dict) and isinstance(char_data.get("address_matrix"), dict):
            mat_orig = char_data["address_matrix"]
            mat_podada = filtrar_address_matrix_por_cena(
                mat_orig, active_cast_raw, characters_mestre, corpus_lower
            )
            pruned_matrix_entries += max(0, len(mat_orig) - len(mat_podada))
            copia_char = dict(char_data)
            copia_char["address_matrix"] = mat_podada
            active_cast[char_key] = copia_char
        else:
            active_cast[char_key] = char_data

    # 2. Termos de Mundo, Lore e Mecânicas Casados (Matched Terms, com exclude_compounds)
    matched_terms: Dict[str, Any] = {}
    terms_mestre = glossario_mestre.get("terms", {})
    for term_key, term_data in terms_mestre.items():
        cands = _candidatos(
            term_key,
            term_data,
            ("source_",),
            ("pt_br", "canonical_pt"),
            ("search_tokens", "aliases", "aliases_pt", "search_roots"),
        )
        excl = (
            (term_data.get("exclude_compounds") or []) + (term_data.get("negative_tokens") or [])
            if isinstance(term_data, dict)
            else []
        )
        if any(casa_no_corpus(c, corpus_lower, exclude_compounds=excl) for c in cands):
            matched_terms[term_key] = term_data

    # 3. Leitmotivs e Frases-Eco Casados (Matched Leitmotivs)
    matched_leitmotivs: Dict[str, Any] = {}
    leitmotivs_mestre = glossario_mestre.get("leitmotivs", {})
    for lm_key, lm_data in leitmotivs_mestre.items():
        cands = _candidatos(
            lm_key,
            lm_data,
            ("phrase_",),
            ("canonical_pt",),
            ("keywords", "search_roots"),
        )
        excl = (
            (lm_data.get("exclude_compounds") or []) + (lm_data.get("negative_tokens") or [])
            if isinstance(lm_data, dict)
            else []
        )
        if any(casa_no_corpus(c, corpus_lower, exclude_compounds=excl) for c in cands):
            matched_leitmotivs[lm_key] = lm_data

    meta = glossario_mestre.get("metadata", {})
    triad_langs = meta.get("triad_languages", {})
    dyad_langs = meta.get("dyad_languages") or {
        "primary_sovereign": triad_langs.get("primary_sovereign", "ja"),
        "secondary_structural": triad_langs.get("secondary_structural", "en"),
    }

    return {
        "global_core": glossario_mestre.get("global_core", {}),
        "dyad_languages": dyad_langs,
        "triad_languages": triad_langs,
        "story_state": glossario_mestre.get("story_state", {}),
        "last_scene_handoff": glossario_mestre.get("last_scene_handoff", {}),
        "active_cast": active_cast,
        "matched_terms": matched_terms,
        "matched_leitmotivs": matched_leitmotivs,
        "spotlight_stats": {
            "active_cast_count": len(active_cast),
            "total_characters_in_master": len(characters_mestre),
            "matched_terms_count": len(matched_terms),
            "total_terms_in_master": len(terms_mestre),
            "matched_leitmotivs_count": len(matched_leitmotivs),
            "pruned_address_matrix_entries": pruned_matrix_entries,
        },
    }


def _fala_eh_substantiva_para_voz(texto: str) -> bool:
    """
    Filtra micro-falas ('Sim.', 'Hã?!', 'O quê?!', '...') para evitar que exemplos curtos
    destruam a referência de personalidade e sintaxe do personagem (Anti-Voice Drift).
    """
    limpo = remover_controles_para_lint(texto or "").strip()
    if len(limpo) >= 18:
        return True
    palavras = re.findall(r"[A-Za-zÀ-ÖØ-öø-ÿ]{2,}", limpo)
    return len(palavras) >= 3 and len(limpo) >= 12


def extrair_exemplos_de_voz(
    active_cast: Dict[str, Any],
    linhas_anteriores: List[Dict[str, Any]],
    max_por_personagem: int = 4,
    id_col: str = "id",
    speaker_col: str = "speaker",
    status_col: str = "curation_status",
    traducao_col: str = "approved_text",
    original_col: str = "original",
) -> Dict[str, List[Dict[str, Any]]]:
    """
    Few-shot de voz inteligente (v6.0.0):
    Para cada personagem do elenco ativo, prioriza as últimas falas JÁ APROVADAS (status 'approved_*')
    que sejam SUBSTANTIVAS (com estrutura frasal e vocabulário representativos), usando falas curtas
    apenas como fallback caso o personagem ainda não possua falas longas suficientes.
    """
    if max_por_personagem <= 0 or not active_cast:
        return {}
    cands_por_char = {
        k: _candidatos(
            k, v, ("name_", "speaker_"), ("canonical_name", "original_name", "speaker_id"), ("aliases", "speaker_ids")
        )
        for k, v in active_cast.items()
    }
    substantivas: Dict[str, List[Tuple[int, Dict[str, Any]]]] = {k: [] for k in active_cast}
    curtas_fallback: Dict[str, List[Tuple[int, Dict[str, Any]]]] = {k: [] for k in active_cast}
    pendentes = set(active_cast)

    for idx_rev, row in enumerate(reversed(linhas_anteriores)):
        if not pendentes:
            break
        falante = row.get(speaker_col)
        status = str(row.get(status_col) or "")
        texto = row.get(traducao_col)
        if not isinstance(falante, str) or not falante.strip() or not status.startswith("approved") or not texto:
            continue
        falante_n = normalizar_texto(falante.strip())
        for char_key in list(pendentes):
            if falante_n in cands_por_char[char_key]:
                item_voz = {
                    "id": row.get(id_col),
                    "original": row.get(original_col),
                    "approved_text": texto,
                }
                if _fala_eh_substantiva_para_voz(str(texto)):
                    substantivas[char_key].append((idx_rev, item_voz))
                    if len(substantivas[char_key]) >= max_por_personagem:
                        pendentes.discard(char_key)
                elif len(curtas_fallback[char_key]) < max_por_personagem:
                    curtas_fallback[char_key].append((idx_rev, item_voz))

    resultado: Dict[str, List[Dict[str, Any]]] = {}
    for char_key in active_cast:
        escolhidas = list(substantivas[char_key])
        if len(escolhidas) < max_por_personagem:
            faltam = max_por_personagem - len(escolhidas)
            escolhidas.extend(curtas_fallback[char_key][:faltam])
        if escolhidas:
            # Reordena cronologicamente (maior idx_rev = mais antiga no histórico)
            escolhidas.sort(key=lambda par: par[0], reverse=True)
            resultado[char_key] = [item for _, item in escolhidas]
    return resultado


def _parse_ids_destino(valor_links: Any) -> List[str]:
    if valor_links in (None, "", [], {}):
        return []
    if isinstance(valor_links, (int, float)) and not isinstance(valor_links, bool):
        return [str(int(valor_links))]
    if isinstance(valor_links, list):
        return [str(x).strip() for x in valor_links if str(x).strip()]
    texto = str(valor_links).strip()
    if texto.startswith("[") and texto.endswith("]"):
        try:
            arr = json.loads(texto)
            if isinstance(arr, list):
                return [str(x).strip() for x in arr if str(x).strip()]
        except json.JSONDecodeError:
            pass
    return [p.strip() for p in re.split(r"[,;|]+", texto) if p.strip()]


def _extrair_ramos_nao_contiguos(
    todas_ordenadas: List[Dict[str, Any]],
    bloco_principal: List[Dict[str, Any]],
    ids_ja_visiveis: Set[str],
    id_col: str,
    choice_links_col: Optional[str],
    followup_lines: int = 2,
) -> List[Dict[str, Any]]:
    """Resolve ponteiros de escolha que saltam para fora da janela linear (Critério 3)."""
    if not choice_links_col:
        return []
    pos_por_id = {str(r.get(id_col)): idx for idx, r in enumerate(todas_ordenadas)}
    ramos: List[Dict[str, Any]] = []
    adicionados: Set[str] = set()

    for r in bloco_principal:
        alvos = _parse_ids_destino(r.get(choice_links_col))
        for alvo in alvos:
            if alvo in ids_ja_visiveis or alvo in adicionados or alvo not in pos_por_id:
                continue
            pos_ini = pos_por_id[alvo]
            for pos in range(pos_ini, min(len(todas_ordenadas), pos_ini + 1 + followup_lines)):
                cand = todas_ordenadas[pos]
                cid = str(cand.get(id_col))
                if cid not in ids_ja_visiveis and cid not in adicionados:
                    ramos.append(cand)
                    adicionados.add(cid)
    return ramos


def _limpar_chaves_vazias_registros(
    registros: List[Dict[str, Any]],
    manter_chaves: Set[str],
) -> List[Dict[str, Any]]:
    """Remove colunas vazias/nulas ('', None, [], {}) de cada fala para enxugar o dossiê JSON."""
    limpos: List[Dict[str, Any]] = []
    for r in registros:
        limpos.append({
            k: v
            for k, v in r.items()
            if k in manter_chaves or v not in (None, "", [], {})
        })
    return limpos


def _aplicar_strip_draft(
    registros: List[Dict[str, Any]],
    status_col: str,
    traducao_col: str,
    strip_tertiary: bool = False,
) -> List[Dict[str, Any]]:
    """
    Tradução Direta Nativa (v6.0.0): remove rascunhos não aprovados (draft_text / automatic_text),
    colunas do 3º idioma (em modo Díade) e chaves vazias/nulas para economizar tokens.
    """
    limpos: List[Dict[str, Any]] = []
    for r in registros:
        copia = dict(r)
        st = str(copia.get(status_col) or "").strip().lower()
        ja_aprovada = st.startswith("approved")
        for col_r in COLUNAS_RASCUNHO_STRIP:
            if col_r != traducao_col:
                copia.pop(col_r, None)
        if strip_tertiary:
            for col_t in COLUNAS_TERCEIRO_IDIOMA_STRIP:
                if col_t != traducao_col:
                    copia.pop(col_t, None)
        if not ja_aprovada and traducao_col in copia:
            copia[traducao_col] = ""
        limpos.append(copia)
    return limpos


def compilar_diretrizes_ativas(
    axis_label: str,
    triad_languages: Dict[str, Any],
    policies: Dict[str, Any],
    strip_draft: bool = True,
) -> List[str]:
    """
    Compila apenas as diretrizes aplicáveis ao eixo, Díade (JA + EN) e políticas do bloco,
    calibradas para LLMs de raciocínio profundo (high-reasoning).
    """
    eixo_norm = normalizar_texto(axis_label)
    primario = str(triad_languages.get("primary_sovereign") or "ja").lower()
    secundario = str(triad_languages.get("secondary_structural") or "en").lower()
    terciario = triad_languages.get("tertiary_tiebreaker")
    pivo = bool(triad_languages.get("tertiary_is_pivot_from_secondary"))

    diretrizes = [
        f"Díade Soberana ({primario.upper()} Primário Soberano + {secundario.upper()} Apoio Estrutural): traduza diretamente do {primario.upper()} sem comparar com rascunho prévio em PT-BR. Onde {secundario.upper()} divergir em tom, subtexto ou adicionar piadas/explicitações, {primario.upper()} vence 100% das vezes.",
        "P0 (Anti-Enobrecimento / Overthinking Guard): use a capacidade de raciocínio profundo para encontrar a construção oral brasileira mais natural e fiel às partículas da fonte; proibido enobrecer léxico ou literaturizar falas simples.",
    ]
    if strip_draft:
        diretrizes.append(
            "Modo Tradução Direta (--strip-draft) ativo: rascunhos ocultados; construa sintaxe genuinamente brasileira guiada por canonical_voice_anchors, voice_exemplars e pelos _pins inline de cada linha."
        )
    if terciario and pivo:
        diretrizes.append(
            "ALERTA DE PIVÔ: o idioma terciário deriva do secundário (tradução indireta); NÃO o use como desempate independente de gênero ou formalidade."
        )

    if any(p in eixo_norm for p in ("ui", "menu", "hud", "interface")):
        diretrizes.append(
            "Eixo Operativo (Reiss / Critério 12): concisão máxima, paralelismo gramatical entre botões/rótulos e construções invariáveis (--ui-mode se inevitável)."
        )
    elif any(p in eixo_norm for p in ("tutorial", "sistema", "efeito", "habilidade", "item")):
        diretrizes.append(
            "Eixo Informativo (Reiss / Critério 12): invariância estrita de verbos mecânicos e precisão matemática sem ambiguidade."
        )
    else:
        diretrizes.append(
            "Eixo Expressivo/Dramático (McKee 2016; Castilho 2010; Cyrino 1997): ação verbal, revelação no corte ('—'), dêixis binária (esse/aquele), objeto nulo ('Vi ontem'), próclise inicial ('Me diz') e 'a gente' na fala coloquial; regência e clíticos cultos ('o/a/-lo/-la') restritos a vozes formais/narração."
        )

    if primario == "ja":
        diretrizes.append(
            "Fonte Japonesa (Kinsui 2003): compense yakuwarigo (ore/boku/watashi/washi + partículas finais) na sintaxe/tratamento em PT-BR e traduza 'kore' anafórico por 'isso/esse' (nunca 'isto')."
        )

    neutro = str(policies.get("neutral_language") or "bloqueada").lower()
    if neutro in ("bloqueada", "blocked", "false", ""):
        diretrizes.append(
            "Gênero (Critério 10): protagonista variável exige construção natural invariável (sem '(a)', 'x', '@' ou 'elu')."
        )
    else:
        diretrizes.append(
            f"Gênero (Critério 10): aplique neutral_language='{neutro}' apenas a personagens canonicamente não binários documentados no elenco."
        )
    return diretrizes


def _carregar_linhas_fonte(args: argparse.Namespace) -> List[Dict[str, Any]]:
    if args.db:
        return carregar_linhas_sqlite(args.db, args.table, read_only=True)
    dados = carregar_json(args.json)
    if isinstance(dados, list):
        return dados
    return dados.get("entries") or dados.get("block_entries") or []


def cmd_extract_spotlight(args: argparse.Namespace) -> None:
    for nome, rotulo in ((args.table, "Tabela"), (args.id_col, "Coluna de ID")):
        validar_identificador_sql(nome, rotulo)
    if args.scene_col:
        validar_identificador_sql(args.scene_col, "Coluna de cena")
    order_col = args.order_col or args.id_col
    validar_identificador_sql(order_col, "Coluna de ordem")

    if not args.db and not args.json:
        print("[ERRO] Informe --db <catalogo.sqlite> ou --json <bloco.json>.")
        sys.exit(2)

    glossario = (
        carregar_json(args.glossary)
        if os.path.exists(args.glossary)
        else json.loads(json.dumps(DEFAULT_MASTER_GLOSSARY))
    )

    todas = _carregar_linhas_fonte(args)
    todas.sort(key=lambda r: chave_id_natural(r.get(order_col)))

    filtra_cena = bool(args.scene_col and args.scene_id)
    filtra_intervalo = args.start_id is not None or args.end_id is not None
    if args.db and not (filtra_cena or filtra_intervalo):
        print("[ERRO] Em modo --db informe --scene-col/--scene-id e/ou --start-id/--end-id para delimitar o bloco.")
        sys.exit(2)

    indices_bloco: List[int] = []
    for idx, row in enumerate(todas):
        if filtra_cena and str(row.get(args.scene_col)) != str(args.scene_id):
            continue
        if filtra_intervalo and not id_no_intervalo(row.get(args.id_col), args.start_id, args.end_id):
            continue
        indices_bloco.append(idx)

    if not indices_bloco:
        print("[ERRO] Nenhum registro encontrado para os parâmetros do bloco.")
        sys.exit(1)

    primeiro_idx, ultimo_idx = indices_bloco[0], indices_bloco[-1]
    if ultimo_idx - primeiro_idx + 1 != len(indices_bloco):
        print(
            f"[AVISO] O bloco não é contíguo na ordem '{order_col}' "
            f"({len(indices_bloco)} falas espalhadas entre as posições {primeiro_idx} e {ultimo_idx}). "
            "Confira a decupagem da cena."
        )

    inicio_lead_in = max(0, primeiro_idx - args.lead_in)
    fim_lead_out = min(len(todas), ultimo_idx + 1 + args.lead_out)
    lead_in = todas[inicio_lead_in:primeiro_idx]
    bloco_principal = [todas[i] for i in indices_bloco]
    lead_out = todas[ultimo_idx + 1:fim_lead_out]

    ids_visiveis = {str(r.get(args.id_col)) for r in (lead_in + bloco_principal + lead_out)}
    ramos_extras = _extrair_ramos_nao_contiguos(
        todas_ordenadas=todas,
        bloco_principal=bloco_principal,
        ids_ja_visiveis=ids_visiveis,
        id_col=args.id_col,
        choice_links_col=args.choice_links_col,
    )

    text_cols = {c.strip() for c in args.text_cols.split(",") if c.strip()} if args.text_cols else None
    spotlight = extrair_spotlight_do_glossario(
        glossario_mestre=glossario,
        registros_bloco=bloco_principal,
        registros_borda=lead_in + lead_out + ramos_extras,
        text_cols=text_cols,
    )
    voice_exemplars = extrair_exemplos_de_voz(
        active_cast=spotlight.get("active_cast", {}),
        linhas_anteriores=todas[:primeiro_idx],
        max_por_personagem=args.voice_samples,
        id_col=args.id_col,
        speaker_col=args.speaker_col,
        status_col=args.status_col,
        traducao_col=args.traducao_col,
        original_col=args.original_col,
    )
    spotlight["voice_exemplars"] = voice_exemplars
    spotlight["spotlight_stats"]["voice_exemplars_cast_count"] = len(voice_exemplars)
    spotlight["spotlight_stats"]["branch_context_count"] = len(ramos_extras)

    triad_ativas = spotlight.get("triad_languages", {})
    modo_diade = not bool(triad_ativas.get("tertiary_tiebreaker"))

    bloco_saida = (
        _aplicar_strip_draft(
            bloco_principal,
            status_col=args.status_col,
            traducao_col=args.traducao_col,
            strip_tertiary=modo_diade,
        )
        if args.strip_draft
        else list(bloco_principal)
    )

    # Inline Term & Leitmotiv Pinning por linha (evita perda de contexto em glossários grandes)
    bloco_saida, pinned_count = anotar_pins_por_linha(
        bloco_saida,
        matched_terms=spotlight.get("matched_terms", {}),
        matched_leitmotivs=spotlight.get("matched_leitmotivs", {}),
        text_cols=text_cols,
    )
    chaves_preservar = {args.id_col, args.original_col, args.traducao_col}
    bloco_saida = _limpar_chaves_vazias_registros(bloco_saida, chaves_preservar)
    lead_in = _limpar_chaves_vazias_registros(lead_in, chaves_preservar)
    lead_out = _limpar_chaves_vazias_registros(lead_out, chaves_preservar)
    ramos_extras = _limpar_chaves_vazias_registros(ramos_extras, chaves_preservar)
    spotlight["spotlight_stats"]["pinned_lines_count"] = pinned_count

    scene_label = args.scene_id or f"BLOCK_{args.start_id}_{args.end_id}"
    axis_label = args.axis or "História Principal"
    block_range = [bloco_principal[0].get(args.id_col), bloco_principal[-1].get(args.id_col)]
    policies_ativas = spotlight.get("global_core", {}).get("policies", {})

    story_st = spotlight.get("story_state") or {}
    tem_story_st = bool(story_st.get("chapter_synopsis") or story_st.get("active_plot_threads"))

    cast_anchor = {
        k: {
            chave_ancora: valor_ancora
            for chave_ancora, valor_ancora in (
                ("canonical_name", v.get("canonical_name", k)),
                ("gender", v.get("gender")),
                ("pronoun_policy", v.get("pronoun_policy")),
                ("core_personality", v.get("core_personality") or v.get("persona_summary")),
                ("voice", v.get("voice")),
                ("current_narrative_state", v.get("current_narrative_state")),
                ("first_person_ja", v.get("first_person_ja")),
                ("sentence_endings_ja", v.get("sentence_endings_ja")),
                ("yakuwarigo_compensation", v.get("yakuwarigo_compensation")),
                ("speech_tics_and_taboos", v.get("speech_tics_and_taboos")),
                ("canonical_voice_anchors", v.get("canonical_voice_anchors")),
                ("laugh_signature", v.get("laugh_signature")),
                ("address_matrix", v.get("address_matrix", {})),
            )
            if valor_ancora not in (None, "", [], {})
        }
        for k, v in spotlight.get("active_cast", {}).items()
        if isinstance(v, dict)
    }
    termos_anchor = {
        k: {
            "canonical_pt": v.get("canonical_pt") or v.get("pt_br"),
            "gender": v.get("gender"),
            "number": v.get("number"),
        }
        for k, v in spotlight.get("matched_terms", {}).items()
        if isinstance(v, dict)
    }
    leitmotivs_anchor = {
        k: v.get("canonical_pt")
        for k, v in spotlight.get("matched_leitmotivs", {}).items()
        if isinstance(v, dict)
    }

    recency_anchor: Dict[str, Any] = {
        "scene_id": scene_label,
        "thematic_axis": axis_label,
        "block_id_range": block_range,
        "strip_draft_active": bool(args.strip_draft),
        "active_guidelines": compilar_diretrizes_ativas(
            axis_label=axis_label,
            triad_languages=triad_ativas,
            policies=policies_ativas,
            strip_draft=bool(args.strip_draft),
        ),
        "active_cast_voices_and_matrix": cast_anchor,
        "mandatory_terms": termos_anchor,
        "mandatory_leitmotivs": leitmotivs_anchor,
    }
    if tem_story_st:
        recency_anchor["story_state"] = story_st

    pacote_cena: Dict[str, Any] = {
        "scene_id": scene_label,
        "thematic_axis": axis_label,
        "extracted_at": agora_iso(),
        "tool_version": VERSION,
        "master_glossary_path": os.path.abspath(args.glossary),
        "block_id_range": block_range,
        "scene_spotlight": spotlight,
        "lead_in_readonly": lead_in,
        "block_entries": bloco_saida,
        "lead_out_readonly": lead_out,
    }
    if ramos_extras:
        pacote_cena["branch_context_readonly"] = ramos_extras
    pacote_cena["recency_anchor"] = recency_anchor

    chaves_compactas = (
        None
        if args.pretty
        else {"lead_in_readonly", "block_entries", "lead_out_readonly", "branch_context_readonly"}
    )
    salvar_json_atomico(args.output, pacote_cena, backup=False, chaves_compactas=chaves_compactas)
    stats = spotlight["spotlight_stats"]
    info_ramos = f", Ramos extras: {len(ramos_extras)}" if ramos_extras else ""
    info_strip = " [Tradução Direta / --strip-draft ATIVO]" if args.strip_draft else ""
    print(
        f"Scene Spotlight extraído com sucesso em '{args.output}'{info_strip}:\n"
        f"  - Falas do Bloco: {len(bloco_principal)} "
        f"(IDs {pacote_cena['block_id_range'][0]}–{pacote_cena['block_id_range'][1]}; "
        f"Lead-in: {len(lead_in)}, Lead-out: {len(lead_out)}{info_ramos})\n"
        f"  - Elenco Ativo na Cena: {stats['active_cast_count']}/{stats['total_characters_in_master']} personagens "
        f"(com few-shot de voz: {stats['voice_exemplars_cast_count']}, relações podadas da matriz: {stats['pruned_address_matrix_entries']})\n"
        f"  - Termos Casados: {stats['matched_terms_count']}/{stats['total_terms_in_master']} termos "
        f"(anotados inline com _pins em {stats['pinned_lines_count']} fala(s))\n"
        f"  - Leitmotivs Ativos: {stats['matched_leitmotivs_count']}"
    )


# ============================================================================
# 3. PERSISTÊNCIA INCREMENTAL DE SUB-LOTES (FULL-BATCH STAMP + SOURCE HASH)
# ============================================================================

HISTORY_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS curation_history (
    history_id INTEGER PRIMARY KEY AUTOINCREMENT,
    record_id TEXT NOT NULL,
    scene_id TEXT,
    status TEXT NOT NULL,
    previous_text TEXT,
    new_text TEXT,
    source_hash TEXT,
    note TEXT,
    batch_file TEXT,
    applied_at TEXT NOT NULL
)
"""


def _garantir_esquema_historico(conn: sqlite3.Connection) -> None:
    conn.execute(HISTORY_TABLE_SQL)
    cols_hist = {r["name"] for r in conn.execute("PRAGMA table_info(curation_history)").fetchall()}
    if "source_hash" not in cols_hist:
        conn.execute("ALTER TABLE curation_history ADD COLUMN source_hash TEXT")


def cmd_apply_subbatch(args: argparse.Namespace) -> None:
    """
    Aplica um sub-lote (ex.: 50-80 linhas) de decisões editoriais no banco SQLite.
    Valida Hard Gate, aderência ao dossiê (--dossier), reclassifica 'rewritten' sem
    alteração real como 'approved_validated' (anti-Goodhart) e grava source_hash.
    """
    for nome, rotulo in (
        (args.table, "Tabela"),
        (args.id_col, "Coluna de ID"),
        (args.original_col, "Coluna original"),
        (args.traducao_col, "Coluna de tradução"),
        (args.status_col, "Coluna de status"),
        (args.notes_col, "Coluna de notas"),
    ):
        validar_identificador_sql(nome, rotulo)
    if args.scene_col:
        validar_identificador_sql(args.scene_col, "Coluna de cena")

    configurar_tags_colchete(args.bracket_tags)

    dossie_dados: Optional[Dict[str, Any]] = None
    if args.dossier:
        if not os.path.exists(args.dossier):
            print(f"[ERRO] Arquivo --dossier não encontrado: '{args.dossier}'.")
            sys.exit(2)
        dossie_dados = carregar_json(args.dossier)

    pol_dossie = extrair_politicas_dossie(dossie_dados)
    variaveis_liberadas = normalizar_lista_variaveis(args.allow_var_articles_for) | pol_dossie.get("allow_var_articles_for", set())
    permitir_neutro = bool(args.allow_neutral_language or pol_dossie.get("allow_neutral_language"))
    disallow_chars = args.disallow_chars or (ASCII_PUNCTUATION_FORBIDDEN if args.ascii_punctuation else "") or pol_dossie.get("disallow_chars", "")

    cfg = ValidationConfig(
        bracket_tags=args.bracket_tags,
        ignorar_quebras=args.ignore_newlines,
        permitir_colisao_variavel=args.allow_var_articles,
        permitir_reordenacao_controles=args.allow_control_reorder,
        variaveis_liberadas=tuple(sorted(variaveis_liberadas)),
        modo_ui=args.ui_mode,
        permitir_linguagem_neutra=permitir_neutro,
        disallow_chars=disallow_chars,
        ignorar_tags_controle=tuple(sorted(normalizar_lista_tags_controle(getattr(args, "ignore_control_tags", None)))),
    )

    decisoes_raw = carregar_json(args.decisions)
    if isinstance(decisoes_raw, list):
        decisoes, scene_id_lote = decisoes_raw, None
    else:
        decisoes = decisoes_raw.get("decisions", decisoes_raw.get("entries", []))
        scene_id_lote = decisoes_raw.get("scene_id")
    if args.scene_id is not None and scene_id_lote is not None and str(args.scene_id) != str(scene_id_lote):
        raise ValueError("A cena do lote diverge de --scene-id.")
    scene_id_lote = args.scene_id if args.scene_id is not None else scene_id_lote
    dossier_ids = None
    if isinstance(dossie_dados, dict) and "block_entries" in dossie_dados:
        dossier_ids = {str(row[args.id_col]) for row in dossie_dados["block_entries"] if args.id_col in row}
        if not dossier_ids:
            raise ValueError("Dossiê sem IDs válidos para este catálogo.")

    if args.require_brief:
        if not os.path.exists(args.require_brief):
            print(
                f"[ABORTADO] --require-brief ativo, mas '{args.require_brief}' não existe. "
                "Conclua a 1ª Passagem gerando e validando o scene_brief.json antes do 1º sub-lote."
            )
            sys.exit(1)
        brief = carregar_json(args.require_brief)
        ok_brief, erros_brief = validar_scene_brief(brief, expected_scene_id=scene_id_lote)
        if not ok_brief:
            for eb in erros_brief:
                print(f"[SCENE BRIEF INVÁLIDO] {eb}")
            sys.exit(1)
        if scene_id_lote is None:
            scene_id_lote = brief["scene_id"]

    if not decisoes:
        print("[ERRO] Nenhuma decisão encontrada no arquivo informado.")
        sys.exit(1)

    conn = sqlite3.connect(args.db)
    conn.row_factory = sqlite3.Row
    conn.isolation_level = None

    existe = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (args.table,)
    ).fetchone()
    if not existe:
        conn.close()
        print(f"[ERRO] Tabela '{args.table}' não existe no banco '{args.db}'.")
        sys.exit(1)

    colunas_existentes = {row["name"] for row in conn.execute(f"PRAGMA table_info({args.table})").fetchall()}
    if scene_id_lote is not None and not args.scene_col:
        args.scene_col = next((k for k in ("scene_id", "scene") if k in colunas_existentes), None)
    if args.scene_col and (args.scene_col not in colunas_existentes or scene_id_lote in (None, "")):
        conn.close()
        raise ValueError("Confira a coluna de cena e o identificador do lote.")
    for col_obrig, rotulo in ((args.id_col, "ID"), (args.original_col, "original"), (args.traducao_col, "tradução")):
        if col_obrig not in colunas_existentes:
            conn.close()
            print(f"[ERRO] Coluna de {rotulo} '{col_obrig}' não existe na tabela '{args.table}'.")
            sys.exit(1)

    colunas_a_criar = [c for c in (args.status_col, args.notes_col) if c not in colunas_existentes]
    if colunas_a_criar and args.no_create_columns:
        conn.close()
        print(
            f"[ABORTADO] Colunas obrigatórias do carimbo editorial ausentes: {colunas_a_criar}. "
            "Sem elas o Full-Batch Curation Stamp não é registrado. Remova --no-create-columns "
            "para criá-las automaticamente ou crie-as manualmente."
        )
        sys.exit(1)

    erros: List[str] = []
    avisos_soft: List[str] = []
    reclassificados_goodhart: List[Any] = []
    ids_vistos: Set[str] = set()
    contagem = {
        "approved_direct": 0,
        "approved_rewritten": 0,
        "approved_validated": 0,
        "pendente_verificacao_ingame": 0,
        "approved_lqa": 0,
    }
    operacoes: List[Dict[str, Any]] = []

    # A seleção validada e a escrita pertencem à mesma transação.
    conn.execute("BEGIN IMMEDIATE")
    for pos, item in enumerate(decisoes, 1):
        rec_id = item.get("id")
        rotulo_id = f"ID '{rec_id}'" if rec_id is not None else f"item #{pos}"
        if rec_id is None:
            erros.append(f"{rotulo_id}: campo 'id' ausente.")
            continue
        acao_bruta = item.get("action")
        if not acao_bruta:
            erros.append(f"{rotulo_id}: campo 'action' ausente (use translated, rewritten, validated ou pending_ingame).")
            continue
        status_final = ACOES_VALIDAS.get(str(acao_bruta).strip().lower())
        if not status_final:
            erros.append(
                f"{rotulo_id}: ação desconhecida '{acao_bruta}'. Válidas: {sorted(set(ACOES_VALIDAS))}."
            )
            continue

        nota = str(item.get("note") or item.get("editorial_notes") or "").strip()
        if status_final == "pendente_verificacao_ingame" and not nota:
            erros.append(f"{rotulo_id}: 'pendente_verificacao_ingame' exige 'note' explicando o que verificar na LQA.")
            continue

        if dossier_ids is not None and str(rec_id) not in dossier_ids:
            erros.append(f"{rotulo_id}: ocorrência fora do dossiê.")
            continue
        matches = conn.execute(f"SELECT * FROM {args.table} WHERE {args.id_col} = ? LIMIT 2", (rec_id,)).fetchall()
        if not matches:
            erros.append(f"{rotulo_id}: não encontrado na tabela '{args.table}'.")
            continue
        if len(matches) > 1:
            erros.append(f"{rotulo_id}: ID ambíguo. Use uma chave estrutural em curadoria.py.")
            continue
        linha = matches[0]
        linha_dict = dict(linha)
        rec_id = linha_dict[args.id_col]
        if str(rec_id) in ids_vistos:
            erros.append(f"{rotulo_id}: ID duplicado no sub-lote.")
            continue
        ids_vistos.add(str(rec_id))

        if (args.start_id is not None or args.end_id is not None) and not id_no_intervalo(
            linha_dict.get(args.id_col), args.start_id, args.end_id
        ):
            erros.append(f"{rotulo_id}: fora do intervalo declarado do bloco ({args.start_id}–{args.end_id}).")
            continue
        if args.scene_col and str(linha_dict.get(args.scene_col)) != str(scene_id_lote):
            erros.append(
                f"{rotulo_id}: pertence à cena '{linha_dict.get(args.scene_col)}', não a '{scene_id_lote}'."
            )
            continue

        texto_original = str(linha_dict.get(args.original_col) or "")
        texto_anterior = linha_dict.get(args.traducao_col)
        texto_base_comparacao = primeiro_texto(linha_dict, (args.traducao_col,) + COLUNAS_FALLBACK_TRADUCAO)
        novo_texto = item.get("approved_text")

        if novo_texto in (None, "") and status_final == "approved_validated":
            novo_texto = texto_base_comparacao
        if novo_texto in (None, ""):
            erros.append(f"{rotulo_id}: sem texto aprovado para persistir (informe 'approved_text').")
            continue
        novo_texto = str(novo_texto)

        # Anti-Goodhart: reclassifica 'rewritten' idêntico ao texto base como 'approved_validated'
        if (
            not args.no_reclassify_unchanged
            and status_final == "approved_rewritten"
            and texto_base_comparacao is not None
            and novo_texto.strip() == str(texto_base_comparacao).strip()
        ):
            status_final = "approved_validated"
            reclassificados_goodhart.append(rec_id)

        ok_hard, lista_erros = validar_hard_gate(texto_original, novo_texto, config=cfg)

        desvios_dossie = (
            auditar_dossie_terminologia(texto_original, novo_texto, dossie_dados, modo_colchetes=args.bracket_tags)
            if dossie_dados and (not args.no_lint or args.strict_terms)
            else []
        )
        if args.strict_terms and desvios_dossie:
            lista_erros = list(lista_erros) + desvios_dossie
            ok_hard = False

        if not ok_hard:
            erros.extend(f"[HARD GATE] {rotulo_id}: {e}" for e in lista_erros)
            continue

        if not args.no_lint:
            avisos_item = auditar_estilo_editorial(
                novo_texto,
                args.max_line_chars,
                var_char_estimate=args.var_char_estimate,
                modo_ui=args.ui_mode,
                modo_colchetes=args.bracket_tags,
            )
            if not args.strict_terms and desvios_dossie:
                avisos_item.extend(desvios_dossie)
            avisos_soft.extend(f"{rotulo_id}: {a}" for a in avisos_item)
            if operacoes:
                op_ant = operacoes[-1]
                avisos_soft.extend(
                    f"{rotulo_id}: {a}"
                    for a in auditar_ecos_fronteira(
                        op_ant["texto"], novo_texto, id_anterior=op_ant["id"], modo_colchetes=args.bracket_tags
                    )
                )
            elif isinstance(rec_id, int) or (isinstance(rec_id, str) and re.fullmatch(r"\d+", rec_id.strip())):
                # Fronteira entre sub-lotes: verifica eco com a linha imediatamente anterior já aprovada no banco
                id_ant_db = int(str(rec_id).strip()) - 1
                linha_ant_db = conn.execute(
                    f"SELECT * FROM {args.table} WHERE {args.id_col} = ?", (id_ant_db,)
                ).fetchone()
                if linha_ant_db:
                    d_ant = dict(linha_ant_db)
                    st_ant = str(d_ant.get(args.status_col) or "").strip().lower()
                    txt_ant = str(d_ant.get(args.traducao_col) or "").strip()
                    mesma_cena = (
                        not (args.scene_col and scene_id_lote)
                        or str(d_ant.get(args.scene_col)) == str(scene_id_lote)
                    )
                    if mesma_cena and st_ant.startswith("approved") and txt_ant:
                        avisos_soft.extend(
                            f"{rotulo_id}: {a}"
                            for a in auditar_ecos_fronteira(
                                txt_ant, novo_texto, id_anterior=id_ant_db, modo_colchetes=args.bracket_tags
                            )
                        )

        contagem[status_final] = contagem.get(status_final, 0) + 1
        operacoes.append({
            "id": rec_id,
            "status": status_final,
            "texto": novo_texto,
            "anterior": texto_anterior,
            "source_hash": calcular_hash_origem(texto_original),
            "nota": nota,
        })

    if erros:
        conn.close()
        for e in erros:
            print(f"[REJEITADO] {e}")
        print(
            f"\n[ABORTADO] {len(erros)} erro(s) encontrados. Nenhuma linha foi gravada. "
            "Corrija o sub-lote e reenvie."
        )
        sys.exit(1)

    carimbo = agora_iso()
    try:
        for col in colunas_a_criar:
            conn.execute(f"ALTER TABLE {args.table} ADD COLUMN {col} TEXT")
        if not args.no_history:
            _garantir_esquema_historico(conn)
        for op in operacoes:
            campos = [f"{args.traducao_col} = ?", f"{args.status_col} = ?"]
            valores: List[Any] = [op["texto"], op["status"]]
            if op["nota"]:
                campos.append(f"{args.notes_col} = ?")
                valores.append(op["nota"])
            if "updated_at" in colunas_existentes:
                campos.append("updated_at = ?")
                valores.append(carimbo)
            valores.append(op["id"])
            update = conn.execute(f"UPDATE {args.table} SET {', '.join(campos)} WHERE {args.id_col} = ?", valores)
            if update.rowcount != 1:
                raise sqlite3.IntegrityError("A ocorrência não pôde ser atualizada individualmente.")
            if not args.no_history:
                conn.execute(
                    "INSERT INTO curation_history (record_id, scene_id, status, previous_text, new_text, "
                    "source_hash, note, batch_file, applied_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        str(op["id"]),
                        scene_id_lote,
                        op["status"],
                        op["anterior"],
                        op["texto"],
                        op["source_hash"],
                        op["nota"] or None,
                        os.path.basename(args.decisions),
                        carimbo,
                    ),
                )
        conn.execute("COMMIT")
    except sqlite3.Error as exc:
        conn.execute("ROLLBACK")
        conn.close()
        print(f"[ABORTADO] Erro de banco durante a gravação (transação revertida): {exc}")
        sys.exit(1)
    conn.close()

    # Rolling Tail (v6.0.0): se --dossier for um dossiê de cena com block_entries, atualiza in-place
    if args.dossier and isinstance(dossie_dados, dict) and isinstance(dossie_dados.get("block_entries"), list):
        ops_por_id = {str(op["id"]): op for op in operacoes}
        atualizadas_dossie = 0
        for entry in dossie_dados["block_entries"]:
            if not isinstance(entry, dict):
                continue
            eid = str(entry.get(args.id_col))
            if eid in ops_por_id:
                op_hit = ops_por_id[eid]
                entry[args.traducao_col] = op_hit["texto"]
                entry[args.status_col] = op_hit["status"]
                if op_hit["nota"]:
                    entry[args.notes_col] = op_hit["nota"]
                atualizadas_dossie += 1
        if atualizadas_dossie > 0:
            cauda_aprovada = [
                {
                    "id": e.get(args.id_col),
                    "speaker": e.get("speaker"),
                    "approved_text": e.get(args.traducao_col),
                }
                for e in dossie_dados["block_entries"]
                if isinstance(e, dict)
                and str(e.get(args.status_col) or "").startswith("approved")
                and e.get(args.traducao_col)
            ][-10:]
            if isinstance(dossie_dados.get("recency_anchor"), dict):
                dossie_dados["recency_anchor"]["rolling_translated_tail"] = cauda_aprovada
            chaves_comp = {"lead_in_readonly", "block_entries", "lead_out_readonly", "branch_context_readonly"}
            salvar_json_atomico(args.dossier, dossie_dados, backup=False, chaves_compactas=chaves_comp)

    if colunas_a_criar:
        print(f"[INFO] Colunas criadas na tabela '{args.table}': {colunas_a_criar}")
    if reclassificados_goodhart:
        print(
            f"[ANTI-GOODHART] {len(reclassificados_goodhart)} item(ns) enviado(s) como 'rewritten' sem alteração "
            f"efetiva foram reclassificados para 'approved_validated': {reclassificados_goodhart[:15]}"
        )
    for a in avisos_soft:
        print(f"[SOFT GATE LINT] {a}")
    print(
        f"Sub-lote persistido com sucesso no SQLite ({len(operacoes)} registros):\n"
        f"  - Traduzidas Direto / Lapidadas: {contagem['approved_direct'] + contagem['approved_rewritten']} "
        f"(direct={contagem['approved_direct']}, rewritten={contagem['approved_rewritten']})\n"
        f"  - Validadas sem Alteração: {contagem['approved_validated']}\n"
        f"  - Marcadas 'pendente_verificacao_ingame': {contagem['pendente_verificacao_ingame']}\n"
        f"  - Avisos do Soft Gate (não bloqueantes): {len(avisos_soft)}"
    )


# ============================================================================
# 4. REALIMENTAÇÃO ATÔMICA DO GLOSSÁRIO MESTRE (WRITE-BACK)
# ============================================================================

def _uniao_listas(antiga: List[Any], nova: List[Any]) -> List[Any]:
    resultado = list(antiga)
    vistos = {json.dumps(x, sort_keys=True, ensure_ascii=False) for x in antiga}
    for x in nova:
        chave = json.dumps(x, sort_keys=True, ensure_ascii=False)
        if chave not in vistos:
            resultado.append(x)
            vistos.add(chave)
    return resultado


def merge_profundo(base: Dict[str, Any], novo: Dict[str, Any]) -> Dict[str, Any]:
    """Mescla 'novo' em 'base' sem apagar chaves: dicts recursivos, listas por união."""
    for k, v in novo.items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            merge_profundo(base[k], v)
        elif isinstance(v, list) and isinstance(base.get(k), list):
            base[k] = _uniao_listas(base[k], v)
        else:
            base[k] = v
    return base


def detectar_conflitos_canonicos(mestre: Dict[str, Any], delta_secoes: Dict[str, Dict[str, Any]]) -> List[Dict[str, Any]]:
    conflitos: List[Dict[str, Any]] = []
    for secao, campos in CAMPOS_CANONICOS.items():
        novos = delta_secoes.get(secao) or {}
        existentes = mestre.get(secao, {})
        for chave, dados_novos in novos.items():
            antigos = existentes.get(chave)
            if not isinstance(antigos, dict) or not isinstance(dados_novos, dict):
                continue
            for campo in campos:
                velho, novo = antigos.get(campo), dados_novos.get(campo)
                if campo in dados_novos and velho not in (None, "") and velho != novo:
                    conflitos.append({"section": secao, "key": chave, "field": campo, "old": velho, "new": novo})
    return conflitos


def handoff_valido(handoff: Any) -> bool:
    """Aceita IDs escalares do fluxo clássico e chaves compostas do catálogo por perfil."""
    return (isinstance(handoff, dict) and all(k in handoff for k in HANDOFF_REQUIRED_KEYS)
            and handoff["last_scene_id"] not in (None, "") and handoff["last_line_id"] not in (None, "", [])
            and all(isinstance(handoff[k], str) and handoff[k].strip()
                    for k in ("location_and_situation", "emotional_state"))
            and isinstance(handoff["active_hooks"], list)
            and all(isinstance(h, str) and h.strip() for h in handoff["active_hooks"]))


def cmd_write_back(args: argparse.Namespace) -> None:
    """
    Mescla atomicamente (merge profundo) novos termos, evoluções de personagens,
    leitmotivs e o novo last_scene_handoff no Glossário Mestre.
    """
    mestre = (
        carregar_json(args.glossary)
        if os.path.exists(args.glossary)
        else json.loads(json.dumps(DEFAULT_MASTER_GLOSSARY))
    )
    delta = carregar_json(args.delta)
    if not isinstance(delta, dict):
        print("[ERRO] O delta deve ser um objeto JSON (veja references/schemas.md).")
        sys.exit(2)

    secoes = {
        "terms": delta.get("terms", delta.get("new_terms", {})) or {},
        "characters": delta.get("characters", delta.get("updated_characters", {})) or {},
        "leitmotivs": delta.get("leitmotivs", delta.get("new_leitmotivs", {})) or {},
    }
    for nome, conteudo in secoes.items():
        if not isinstance(conteudo, dict) or not all(isinstance(v, dict) for v in conteudo.values()):
            print(f"[ERRO] A seção '{nome}' do delta deve ser um objeto {{chave: dados}}.")
            sys.exit(2)

    erros: List[str] = []
    novo_handoff = delta.get("last_scene_handoff")
    if novo_handoff is not None:
        if not isinstance(novo_handoff, dict):
            erros.append("'last_scene_handoff' deve ser um objeto.")
        else:
            faltando = [k for k in HANDOFF_REQUIRED_KEYS if k not in novo_handoff]
            if faltando:
                erros.append(f"'last_scene_handoff' sem os campos obrigatórios: {faltando}.")
            elif not handoff_valido(novo_handoff):
                erros.append("Informe localização, situação, emoção e uma lista de ganchos válidos.")

    conflitos = detectar_conflitos_canonicos(mestre, secoes)
    motivo = delta.get("canon_change_reason")
    if conflitos and not (args.accept_canon_change and isinstance(motivo, str) and motivo.strip()):
        erros.append(
            f"{len(conflitos)} mudança(s) de cânone detectada(s). O Glossário Mestre NÃO foi alterado. "
            "Se a mudança for intencional e aprovada pelo Editor-Chefe, reexecute com --accept-canon-change "
            "e registre 'canon_change_reason' no delta."
        )

    for c in conflitos:
        print(f"[CÂNONE] {c['section']}.{c['key']}.{c['field']}: {c['old']!r} -> {c['new']!r}")
    if erros:
        for e in erros:
            print(f"[ERRO] {e}")
        sys.exit(1)

    for nome, conteudo in secoes.items():
        alvo = mestre.setdefault(nome, {})
        for chave, dados in conteudo.items():
            if isinstance(dados, dict) and isinstance(alvo.get(chave), dict):
                merge_profundo(alvo[chave], dados)
            else:
                alvo[chave] = dados

    if isinstance(delta.get("global_core"), dict):
        merge_profundo(mestre.setdefault("global_core", {}), delta["global_core"])
    if isinstance(delta.get("story_state"), dict):
        merge_profundo(mestre.setdefault("story_state", {}), delta["story_state"])
    if isinstance(delta.get("dyad_languages"), dict):
        merge_profundo(mestre.setdefault("metadata", {}).setdefault("dyad_languages", {}), delta["dyad_languages"])
    if isinstance(delta.get("triad_languages"), dict):
        merge_profundo(mestre.setdefault("metadata", {}).setdefault("triad_languages", {}), delta["triad_languages"])

    meta = mestre.setdefault("metadata", {})
    if conflitos:
        log = meta.setdefault("canon_change_log", [])
        for c in conflitos:
            log.append({**c, "reason": delta.get("canon_change_reason", ""), "changed_at": agora_iso()})

    if isinstance(novo_handoff, dict):
        anterior = mestre.get("last_scene_handoff")
        if isinstance(anterior, dict) and anterior.get("last_scene_id"):
            hist = meta.setdefault("handoff_history", [])
            hist.append(anterior)
            del hist[:-HANDOFF_HISTORY_MAX]
        mestre["last_scene_handoff"] = novo_handoff

    meta["updated_at"] = agora_iso()
    meta["schema_version"] = GLOSSARY_SCHEMA

    resumo = (
        f"  - Total acumulado no Glossário Mestre: "
        f"{len(mestre.get('terms', {}))} termos, "
        f"{len(mestre.get('characters', {}))} personagens, "
        f"{len(mestre.get('leitmotivs', {}))} leitmotivs.\n"
        f"  - Mudanças de cânone aceitas: {len(conflitos)}\n"
        f"  - Última cena no Handoff: {mestre.get('last_scene_handoff', {}).get('last_scene_id')}"
    )

    if args.dry_run:
        print(f"[DRY-RUN] Nenhuma gravação realizada. Resultado previsto:\n{resumo}")
        return

    backup = salvar_json_atomico(args.glossary, mestre, backup=True, keep_backups=args.keep_backups)
    print(
        f"Write-Back concluído com sucesso em '{args.glossary}':\n{resumo}"
        + (f"\n  - Backup datado: {backup}" if backup else "")
    )


# ============================================================================
# 5. ARTEFATOS AUDITÁVEIS: SCENE BRIEF (1ª PASSAGEM) E PARECER MQM (RED TEAM)
# ============================================================================

BRIEF_REQUIRED_KEYS = (
    "scene_id",
    "physical_setting_and_action",
    "turning_point",
    "interlocution_map",
    "character_arcs",
    "register_and_intensity_profile",
)

MQM_SEVERITY_WEIGHTS: Dict[str, int] = {
    "neutral": 0,
    "minor": 1,
    "major": 5,
    "critical": 25,
}

MQM_ALLOWED_CATEGORIES: Set[str] = {
    "Accuracy/Mistranslation",
    "Accuracy/Omission",
    "Accuracy/Addition",
    "Accuracy/Untranslated",
    "Accuracy/Spoiler-Ambiguity",
    "Fluency/Grammar",
    "Fluency/Register-Ennoblement",
    "Fluency/Euphony-Echo",
    "Fluency/Deixis",
    "Fluency/Calque",
    "Terminology/Inconsistency",
    "Style/Character-Voice",
    "Style/Subtext-Beat",
    "Locale-Convention",
    "Design/Length-CPS",
    "Markup/Tags",
}


def validar_scene_brief(
    brief: Any,
    expected_scene_id: Optional[str] = None,
    *, allow_incidental: bool = False,
) -> Tuple[bool, List[str]]:
    """Valida a evidência material da 1ª Passagem (scene_brief.json)."""
    erros: List[str] = []
    if not isinstance(brief, dict):
        return False, ["O scene_brief deve ser um objeto JSON."]

    faltando = [k for k in BRIEF_REQUIRED_KEYS if k not in brief or brief.get(k) in (None, "", [], {})]
    if faltando:
        erros.append(f"Campos obrigatórios ausentes ou vazios em scene_brief: {faltando}.")

    scene_id = str(brief.get("scene_id") or "").strip()
    if expected_scene_id and scene_id and scene_id != str(expected_scene_id):
        erros.append(f"scene_brief.scene_id ('{scene_id}') diverge da cena esperada ('{expected_scene_id}').")

    tp = brief.get("turning_point")
    if isinstance(tp, dict):
        if tp.get("line_id") in (None, "") or not str(tp.get("description") or "").strip():
            erros.append("turning_point exige 'line_id' e 'description' não vazios.")
    elif tp is not None:
        erros.append("turning_point deve ser um objeto {'line_id': ..., 'description': ...}.")

    mapa = brief.get("interlocution_map")
    if isinstance(mapa, list):
        for idx, item in enumerate(mapa, 1):
            if not isinstance(item, dict):
                erros.append(f"interlocution_map[{idx}] deve ser objeto.")
                continue
            for c in ("speaker", "direct_addressee", "gender_and_number"):
                if not str(item.get(c) or "").strip():
                    erros.append(f"interlocution_map[{idx}] sem '{c}'.")
    elif mapa is not None:
        erros.append("interlocution_map deve ser uma lista não vazia de interações.")

    arcos = brief.get("character_arcs")
    if isinstance(arcos, dict):
        for char_k, arco in arcos.items():
            if (allow_incidental and isinstance(arco, dict) and isinstance(arco.get("incidental_reason"), str)
                    and arco["incidental_reason"].strip()):
                continue
            if not isinstance(arco, dict) or not str(arco.get("entry_state") or "").strip() or not str(arco.get("exit_state") or "").strip():
                erros.append(f"character_arcs['{char_k}'] exige 'entry_state' e 'exit_state'.")
    elif arcos is not None:
        erros.append("character_arcs deve ser um objeto {personagem: {'entry_state': ..., 'exit_state': ...}}.")

    perfil = brief.get("register_and_intensity_profile")
    if isinstance(perfil, dict):
        for c in ("dominant_register", "emotional_temperature", "anti_ennoblement_guardrails"):
            if not str(perfil.get(c) or "").strip():
                erros.append(f"register_and_intensity_profile sem '{c}' (trava anti-enobrecimento P0).")
    elif perfil is not None:
        erros.append("register_and_intensity_profile deve ser um objeto.")

    div_watch = brief.get("ja_en_divergence_watch")
    if div_watch is not None:
        if not isinstance(div_watch, list):
            erros.append("ja_en_divergence_watch deve ser uma lista de divergências diagnosticadas entre JA e EN.")
        else:
            for idx_d, item_d in enumerate(div_watch, 1):
                if not isinstance(item_d, dict) or item_d.get("line_id") in (None, ""):
                    erros.append(f"ja_en_divergence_watch[{idx_d}] exige objeto com 'line_id'.")

    return len(erros) == 0, erros


def cmd_validate_brief(args: argparse.Namespace) -> None:
    brief = carregar_json(args.brief)
    ok, erros = validar_scene_brief(brief, expected_scene_id=args.scene_id)
    if not ok:
        for e in erros:
            print(f"[ERRO] {e}")
        sys.exit(1)
    n_div = len(brief.get("ja_en_divergence_watch", []) or [])
    info_div = f", {n_div} divergência(s) JA×EN mapeada(s)" if n_div else ""
    print(
        f"Scene Brief válido ('{brief.get('scene_id')}'): "
        f"{len(brief.get('interlocution_map', []))} eixo(s) de interlocução, "
        f"{len(brief.get('character_arcs', {}))} arco(s), turning point na linha {brief['turning_point']['line_id']}{info_div}."
    )


def avaliar_parecer_mqm(
    parecer: Any,
    max_penalty_per_100_lines: Optional[float] = None,
    originais_por_id: Optional[Dict[str, str]] = None,
    validation_config: Optional[ValidationConfig] = None,
) -> Tuple[bool, List[str], List[str], Dict[str, Any]]:
    """
    Valida um parecer estruturado do Red Team segundo a tipologia MQM e, quando
    originais_por_id (ou 'original' no issue) está disponível, submete cada
    'proposed_text' ao Hard Gate para impedir regressões técnicas.
    """
    erros: List[str] = []
    avisos: List[str] = []
    if not isinstance(parecer, dict):
        return False, ["O parecer MQM deve ser um objeto JSON."], avisos, {}

    scene_id = str(parecer.get("scene_id") or "").strip()
    if not scene_id:
        erros.append("Campo obrigatório 'scene_id' ausente.")

    total_linhas = parecer.get("evaluated_lines_count")
    if type(total_linhas) is not int or total_linhas <= 0:
        erros.append("'evaluated_lines_count' deve ser inteiro positivo.")
        total_linhas = 0

    curator_model = str(parecer.get("curator_model") or "").strip().lower()
    auditor_model = str(parecer.get("auditor_model") or "").strip().lower()
    if parecer.get("review_type") != "human" and (curator_model in ("", "?", "unknown", "inherit", "self", "desconhecido", "indisponível")
            or auditor_model in ("", "?", "unknown", "inherit", "self", "desconhecido", "indisponível")
            or (curator_model and curator_model == auditor_model)):
        avisos.append(
            "[VIÉS DE AUTOPREFERÊNCIA] Diversidade de modelos não comprovada "
            f"(curator={curator_model or '?'}, auditor={auditor_model or '?'}). LLMs reconhecem e favorecem "
            "as próprias gerações (Panickssery et al., NeurIPS 2024). Quando autorizado pelo usuário, "
            "despache o Red Team em modelo/família distinta."
        )

    issues = parecer.get("issues")
    if not isinstance(issues, list):
        erros.append("Campo 'issues' deve ser uma lista (vazia se 0 problemas).")
        issues = []

    penalidade_total = 0
    por_severidade: Dict[str, int] = {k: 0 for k in MQM_SEVERITY_WEIGHTS}
    por_categoria: Dict[str, int] = {}
    cfg = validation_config or ValidationConfig()

    for idx, iss in enumerate(issues, 1):
        if not isinstance(iss, dict):
            erros.append(f"issues[{idx}] deve ser objeto.")
            continue
        rec_id = iss.get("id")
        if rec_id in (None, ""):
            erros.append(f"issues[{idx}] sem 'id' da fala.")
        cat = str(iss.get("mqm_category") or "").strip()
        if cat not in MQM_ALLOWED_CATEGORIES:
            erros.append(
                f"issues[{idx}] (ID {rec_id}): mqm_category inválida {cat!r}. "
                f"Permitidas: {sorted(MQM_ALLOWED_CATEGORIES)}."
            )
        sev = str(iss.get("severity") or "").strip().lower()
        if sev not in MQM_SEVERITY_WEIGHTS:
            erros.append(f"issues[{idx}] (ID {rec_id}): severity inválida {sev!r} (use neutral, minor, major, critical).")
            continue
        crit = iss.get("criterion")
        if type(crit) is not int or not (0 <= crit <= 12):
            erros.append(f"issues[{idx}] (ID {rec_id}): 'criterion' deve ser inteiro de 0 (P0) a 12.")
        if not str(iss.get("diagnosis") or "").strip():
            erros.append(f"issues[{idx}] (ID {rec_id}): 'diagnosis' obrigatório.")

        proposta = str(iss.get("proposed_text") or "").strip()
        if sev in ("major", "critical") and not proposta:
            erros.append(f"issues[{idx}] (ID {rec_id}): severidade '{sev}' exige 'proposed_text' concreto.")

        if originais_por_id is not None and str(rec_id) not in originais_por_id:
            erros.append(f"issues[{idx}]: ID {rec_id} ausente do catálogo.")
            continue
        if proposta:
            orig_ref = originais_por_id[str(rec_id)] if originais_por_id is not None else iss.get("original")
            if orig_ref is not None:
                ok_hg, erros_hg = validar_hard_gate(str(orig_ref), proposta, config=cfg)
                if not ok_hg:
                    for eh in erros_hg:
                        erros.append(f"[HARD GATE RED TEAM] issues[{idx}] (ID {rec_id}): proposta inválida — {eh}")

        penalidade_total += MQM_SEVERITY_WEIGHTS[sev]
        por_severidade[sev] += 1
        por_categoria[cat] = por_categoria.get(cat, 0) + 1

    pen_100 = round((penalidade_total / total_linhas) * 100, 2) if total_linhas > 0 else 0.0
    palavras = parecer.get("evaluated_word_count")
    mqm_score_1000w = None
    if isinstance(palavras, int) and palavras > 0:
        mqm_score_1000w = round(max(0.0, 100.0 - (penalidade_total / palavras) * 1000.0), 2)

    if por_severidade["critical"] > 0:
        avisos.append(
            f"[BLOQUEIO EDITORIAL RECOMENDADO] {por_severidade['critical']} erro(s) CRITICAL apontado(s) pelo Red Team."
        )
    if max_penalty_per_100_lines is not None and pen_100 > max_penalty_per_100_lines:
        erros.append(
            f"Penalidade MQM por 100 falas ({pen_100}) excede o teto configurado ({max_penalty_per_100_lines})."
        )

    metricas = {
        "scene_id": scene_id,
        "evaluated_lines_count": total_linhas,
        "total_penalty": penalidade_total,
        "penalty_per_100_lines": pen_100,
        "mqm_quality_score_1000w": mqm_score_1000w,
        "counts_by_severity": por_severidade,
        "counts_by_category": por_categoria,
        "same_model_warning": bool(avisos and "AUTOPREFERÊNCIA" in avisos[0]),
    }
    return len(erros) == 0, erros, avisos, metricas


def cmd_mqm_report(args: argparse.Namespace) -> None:
    parecer = carregar_json(args.report)
    dossie_dados = carregar_json(args.dossier) if args.dossier and os.path.exists(args.dossier) else None
    pol_dossie = extrair_politicas_dossie(dossie_dados)
    vars_lib = normalizar_lista_variaveis(args.allow_var_articles_for) | pol_dossie.get("allow_var_articles_for", set())
    cfg = ValidationConfig(
        bracket_tags=args.bracket_tags,
        ignorar_quebras=args.ignore_newlines,
        permitir_reordenacao_controles=args.allow_control_reorder,
        variaveis_liberadas=tuple(sorted(vars_lib)),
        modo_ui=args.ui_mode,
        permitir_linguagem_neutra=bool(args.allow_neutral_language or pol_dossie.get("allow_neutral_language")),
        disallow_chars=pol_dossie.get("disallow_chars", ""),
    )

    originais_por_id: Optional[Dict[str, str]] = None
    if args.db and isinstance(parecer, dict):
        ids_issues = [iss.get("id") for iss in (parecer.get("issues") or []) if isinstance(iss, dict) and iss.get("id") is not None]
        if ids_issues:
            lookup = carregar_linhas_por_ids_sqlite(args.db, args.table, args.id_col, ids_issues)
            for row in lookup.values():
                col = args.scene_col or next((k for k in ("scene_id", "scene") if k in row), None)
                if col and (col not in row or str(row[col]) != str(parecer.get("scene_id"))):
                    raise ValueError("Ocorrência MQM fora da cena indicada.")
                if not str(row.get(args.original_col) or "").strip():
                    raise ValueError("Fonte ausente no catálogo para a avaliação MQM.")
            originais_por_id = {k: str(v.get(args.original_col) or "") for k, v in lookup.items()}

    ok, erros, avisos, metricas = avaliar_parecer_mqm(
        parecer,
        max_penalty_per_100_lines=args.max_penalty_100,
        originais_por_id=originais_por_id,
        validation_config=cfg,
    )
    for av in avisos:
        print(av)
    if not ok:
        for e in erros:
            print(f"[ERRO] {e}")
        sys.exit(1)

    if args.export_subbatch:
        vistas: Dict[str, Dict[str, Any]] = {}
        for iss in parecer.get("issues", []):
            prop = str(iss.get("proposed_text") or "").strip()
            if not prop:
                continue
            chave = str(iss["id"])
            nota_rt = f"red_team [{iss.get('severity')}|{iss.get('mqm_category')}|C{iss.get('criterion')}]: {iss.get('diagnosis', '').strip()}"
            if chave in vistas:
                vistas[chave]["note"] += f" ; {nota_rt}"
                vistas[chave]["approved_text"] = prop
            else:
                vistas[chave] = {
                    "id": iss["id"],
                    "action": "rewritten",
                    "approved_text": prop,
                    "note": nota_rt,
                }
        sublote = {"scene_id": metricas["scene_id"], "decisions": list(vistas.values())}
        salvar_json_atomico(args.export_subbatch, sublote, backup=False)
        print(f"Sub-lote de propostas do Red Team exportado em '{args.export_subbatch}' ({len(vistas)} linha(s)).")

    score_txt = (
        f", MQM-1000w={metricas['mqm_quality_score_1000w']}"
        if metricas["mqm_quality_score_1000w"] is not None
        else ""
    )
    print(
        f"Parecer MQM válido ('{metricas['scene_id']}'): "
        f"penalidade={metricas['total_penalty']} ({metricas['penalty_per_100_lines']}/100 falas{score_txt}), "
        f"severidades={metricas['counts_by_severity']}."
    )


# ============================================================================
# 6. FASE 4 (HARMONIZAÇÃO RETROATIVA GLOBAL) E FASE 6 (LQA IN-GAME)
# ============================================================================

def auditar_canone_global(
    db_path: str,
    glossario: Dict[str, Any],
    table: str = "entries",
    id_col: str = "id",
    original_col: str = "original",
    traducao_col: str = "approved_text",
    status_col: str = "curation_status",
    scene_col: Optional[str] = None,
    modo_colchetes: str = "all",
) -> Dict[str, Any]:
    """
    Fase 4 (Harmonização Global): varre linhas aprovadas buscando:
    1. Desvios retroativos de termos/leitmotivs (blocos curados antes da canonização do termo);
    2. Divergências de source_hash (linhas cujo texto original mudou por patch/DLC após a curadoria).
    """
    for nome, rotulo in ((table, "Tabela"), (id_col, "ID"), (original_col, "Original"), (traducao_col, "Tradução"), (status_col, "Status")):
        validar_identificador_sql(nome, rotulo)
    if scene_col:
        validar_identificador_sql(scene_col, "Cena")

    conn = abrir_sqlite_somente_leitura(db_path)
    try:
        rows = [dict(r) for r in conn.execute(f"SELECT * FROM {table}").fetchall()]
        hashes_hist: Dict[str, str] = {}
        tem_hist = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='curation_history'"
        ).fetchone()
        if tem_hist:
            cols_hist = {r["name"] for r in conn.execute("PRAGMA table_info(curation_history)").fetchall()}
            if "source_hash" in cols_hist:
                for hr in conn.execute(
                    "SELECT record_id, source_hash FROM curation_history WHERE source_hash IS NOT NULL AND source_hash != '' ORDER BY history_id ASC"
                ).fetchall():
                    hashes_hist[str(hr["record_id"])] = str(hr["source_hash"])
    finally:
        conn.close()

    rows.sort(key=lambda r: chave_id_natural(r.get(id_col)))

    desvios_canone: List[Dict[str, Any]] = []
    hashes_invalidados: List[Dict[str, Any]] = []
    analisados = 0
    indice_glossario = compilar_indice_terminologia(glossario)

    for r in rows:
        st = str(r.get(status_col) or "").strip().lower()
        if not st.startswith("approved"):
            continue
        analisados += 1
        rec_id = r.get(id_col)
        orig = str(r.get(original_col) or "")
        trad = str(r.get(traducao_col) or "")
        cena = r.get(scene_col) if scene_col else r.get("scene_id")

        desvios = auditar_dossie_terminologia(
            orig,
            trad,
            glossario,
            modo_colchetes=modo_colchetes,
            _indice=indice_glossario,
        )
        if desvios:
            desvios_canone.append({
                "id": rec_id,
                "scene_id": cena,
                "original": orig,
                "approved_text": trad,
                "issues": desvios,
            })

        hash_salvo = hashes_hist.get(str(rec_id))
        if hash_salvo:
            hash_atual = calcular_hash_origem(orig)
            if hash_atual != hash_salvo:
                hashes_invalidados.append({
                    "id": rec_id,
                    "scene_id": cena,
                    "recorded_source_hash": hash_salvo,
                    "current_source_hash": hash_atual,
                    "original": orig,
                })

    return {
        "tool_version": VERSION,
        "approved_analyzed": analisados,
        "canon_drift_count": len(desvios_canone),
        "stale_source_hash_count": len(hashes_invalidados),
        "canon_drift_items": desvios_canone,
        "stale_source_hash_items": hashes_invalidados,
    }


def cmd_audit_canon(args: argparse.Namespace) -> None:
    if not os.path.exists(args.glossary):
        print(f"[ERRO] Glossário Mestre não encontrado em '{args.glossary}'.")
        sys.exit(2)
    glossario = carregar_json(args.glossary)
    relatorio = auditar_canone_global(
        db_path=args.db,
        glossario=glossario,
        table=args.table,
        id_col=args.id_col,
        original_col=args.original_col,
        traducao_col=args.traducao_col,
        status_col=args.status_col,
        scene_col=args.scene_col,
        modo_colchetes=args.bracket_tags,
    )

    for item in relatorio["canon_drift_items"][:30]:
        for msg in item["issues"]:
            print(f"[DERIVA RETROATIVA] ID '{item['id']}' (cena={item['scene_id']}): {msg}")
    if relatorio["canon_drift_count"] > 30:
        print(f"[DERIVA RETROATIVA] ... e mais {relatorio['canon_drift_count'] - 30} ocorrências (use --report-json).")

    for st_item in relatorio["stale_source_hash_items"][:30]:
        print(
            f"[ORIGEM ALTERADA / HASH INVÁLIDO] ID '{st_item['id']}' (cena={st_item['scene_id']}): "
            f"hash gravado {st_item['recorded_source_hash']} != atual {st_item['current_source_hash']}."
        )

    if args.report_json:
        salvar_json_atomico(args.report_json, relatorio, backup=False)
        print(f"Relatório de Harmonização Global salvo em '{args.report_json}'.")

    print(
        f"Auditoria Global concluída ({relatorio['approved_analyzed']} linhas aprovadas examinadas): "
        f"{relatorio['canon_drift_count']} desvio(s) de cânone e "
        f"{relatorio['stale_source_hash_count']} origem(ns) alterada(s)."
    )
    if (args.fail_on_drift and relatorio["canon_drift_count"] > 0) or (
        args.fail_on_stale_hash and relatorio["stale_source_hash_count"] > 0
    ):
        sys.exit(1)


def cmd_export_lqa(args: argparse.Namespace) -> None:
    """Fase 6: exporta todas as pendências de verificação in-game (JSON + Markdown opcional)."""
    for nome, rotulo in ((args.table, "Tabela"), (args.id_col, "ID"), (args.status_col, "Status")):
        validar_identificador_sql(nome, rotulo)

    conn = abrir_sqlite_somente_leitura(args.db)
    try:
        cols = {r["name"] for r in conn.execute(f"PRAGMA table_info({args.table})").fetchall()}
        if args.status_col not in cols:
            pendentes = []
        else:
            pendentes = [
                dict(r)
                for r in conn.execute(
                    f"SELECT * FROM {args.table} WHERE {args.status_col} = ?",
                    ("pendente_verificacao_ingame",),
                ).fetchall()
            ]
    finally:
        conn.close()

    pendentes.sort(key=lambda r: (str(r.get(args.scene_col or "scene_id") or ""), chave_id_natural(r.get(args.id_col))))

    itens_export: List[Dict[str, Any]] = []
    for r in pendentes:
        itens_export.append({
            "id": r.get(args.id_col),
            "scene_id": r.get(args.scene_col or "scene_id"),
            "speaker": r.get(args.speaker_col),
            "original": r.get(args.original_col),
            "provisional_text": r.get(args.traducao_col),
            "lqa_check_note": r.get(args.notes_col),
        })

    pacote = {
        "exported_at": agora_iso(),
        "total_pending_ingame": len(itens_export),
        "items": itens_export,
    }
    salvar_json_atomico(args.output, pacote, backup=False)

    if args.markdown:
        linhas_md = [
            "# Roteiro de Verificação LQA In-Game (Fase 6)",
            "",
            f"Total de pendências: **{len(itens_export)}**",
            "",
        ]
        cena_atual = object()
        for it in itens_export:
            cena = it.get("scene_id") or "Sem Cena"
            if cena != cena_atual:
                cena_atual = cena
                linhas_md.extend([f"## Cena: `{cena}`", ""])
            falante = f" ({it['speaker']})" if it.get("speaker") else ""
            linhas_md.extend([
                f"- [ ] **ID `{it['id']}`{falante}**",
                f"  - **Verificar na tela:** {it.get('lqa_check_note') or '—'}",
                f"  - **Original:** `{it.get('original') or ''}`",
                f"  - **Texto provisório:** `{it.get('provisional_text') or ''}`",
            ])
        os.makedirs(os.path.dirname(os.path.abspath(args.markdown)) or ".", exist_ok=True)
        with open(args.markdown, "w", encoding="utf-8") as mf:
            mf.write("\n".join(linhas_md) + "\n")

    print(
        f"Exportação LQA concluída: {len(itens_export)} pendência(s) salva(s) em '{args.output}'"
        + (f" e '{args.markdown}'." if args.markdown else ".")
    )


def cmd_resolve_lqa(args: argparse.Namespace) -> None:
    """Fase 6: valida no Hard Gate e encerra pendências in-game como 'approved_lqa'."""
    bruto = carregar_json(args.resolutions)
    itens_res = bruto if isinstance(bruto, list) else (bruto.get("resolutions") or bruto.get("decisions") or bruto.get("items") or [])
    if not itens_res:
        print("[ERRO] Nenhuma resolução encontrada em --resolutions.")
        sys.exit(1)

    convertidos = []
    for it in itens_res:
        convertidos.append({
            "id": it.get("id"),
            "action": "approved_lqa",
            "approved_text": it.get("approved_text") or it.get("resolved_text"),
            "note": it.get("note") or "Verificado em LQA in-game.",
        })

    tmp_dec = f"{os.path.abspath(args.resolutions)}.lqa_subbatch.tmp.json"
    salvar_json_atomico(tmp_dec, {"decisions": convertidos}, backup=False)
    try:
        ns = argparse.Namespace(
            db=args.db,
            decisions=tmp_dec,
            table=args.table,
            id_col=args.id_col,
            original_col=args.original_col,
            traducao_col=args.traducao_col,
            status_col=args.status_col,
            notes_col=args.notes_col,
            scene_col=None,
            scene_id=None,
            start_id=None,
            end_id=None,
            ignore_newlines=args.ignore_newlines,
            allow_var_articles=args.allow_var_articles,
            allow_var_articles_for=args.allow_var_articles_for,
            allow_control_reorder=args.allow_control_reorder,
            ui_mode=args.ui_mode,
            allow_neutral_language=args.allow_neutral_language,
            bracket_tags=args.bracket_tags,
            ignore_control_tags=getattr(args, "ignore_control_tags", None),
            disallow_chars=args.disallow_chars,
            ascii_punctuation=args.ascii_punctuation,
            strict_terms=False,
            no_reclassify_unchanged=True,
            require_brief=None,
            no_create_columns=False,
            no_history=False,
            no_lint=False,
            dossier=args.dossier,
            max_line_chars=args.max_line_chars,
            var_char_estimate=8,
        )
        cmd_apply_subbatch(ns)
    finally:
        if os.path.exists(tmp_dec):
            try:
                os.remove(tmp_dec)
            except OSError:
                pass


def main():
    configurar_saida_utf8()
    parser = argparse.ArgumentParser(
        description=f"Gerenciador de Scene Spotlight, Sub-Lotes SQLite, Glossário Vivo e LQA (v{VERSION})"
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # Subcomando: init-glossary
    p_init = subparsers.add_parser("init-glossary", help="Inicializa o arquivo glossario_consulta.json mestre (Díade JA+EN padrão)")
    p_init.add_argument("--glossary", default="glossario_consulta.json", help="Caminho do Glossário Mestre")
    p_init.add_argument("--project-name", default="", help="Nome do projeto/jogo")
    p_init.add_argument("--dyad", default="", help="Díade de idiomas 'primário,secundário' (padrão: ja,en)")
    p_init.add_argument("--triad", default="", help="Compatibilidade legada: 'primário,secundário[,terciário]'")
    p_init.add_argument("--tertiary-is-pivot", action="store_true",
                        help="Legado: marca que o idioma terciário deriva do secundário")
    p_init.add_argument("--force", action="store_true", help="Sobrescreve se já existir (com backup datado)")
    p_init.set_defaults(func=cmd_init_glossary)

    # Subcomando: query-glossary (v6.0.0)
    p_qg = subparsers.add_parser(
        "query-glossary",
        help="Busca indexada NFKC/morfológica no Glossário Mestre sem carregar o arquivo inteiro na janela de contexto",
    )
    p_qg.add_argument("--glossary", default="glossario_consulta.json", help="Caminho do Glossário Mestre")
    p_qg.add_argument("--query", "--search", dest="query", required=True, help="Termo, kanji, personagem ou frase a buscar")
    p_qg.add_argument("--section", choices=("all", "terms", "characters", "leitmotivs"), default="all", help="Seção do glossário")
    p_qg.add_argument("--limit", type=int, default=20, help="Máximo de entradas retornadas (padrão: 20)")
    p_qg.set_defaults(func=cmd_query_glossary)

    # Subcomando: extract-spotlight
    p_ext = subparsers.add_parser(
        "extract-spotlight",
        help="Extrai bloco compacto (Tradução Direta sem rascunho por padrão) + Inline Pins + Matriz Podada",
    )
    p_ext.add_argument("--glossary", default="glossario_consulta.json", help="Caminho do Glossário Mestre")
    p_ext.add_argument("--db", help="Caminho do banco SQLite")
    p_ext.add_argument("--json", help="Alternativa ao SQLite: arquivo JSON com as falas")
    p_ext.add_argument("--table", default="entries", help="Tabela no SQLite (padrão: entries)")
    p_ext.add_argument("--id-col", default="id", help="Coluna de ID (padrão: id)")
    p_ext.add_argument("--order-col", default=None, help="Coluna de ordem cronológica do roteiro (padrão: --id-col)")
    p_ext.add_argument("--scene-col", help="Coluna de ID de cena (ativa o filtro por --scene-id)")
    p_ext.add_argument("--scene-id", help="Identificador da cena (ex.: SCN_CAP01_01); sem --scene-col é só rótulo")
    p_ext.add_argument("--axis", default="História Principal", help="Eixo temático do bloco")
    p_ext.add_argument("--start-id", help="ID inicial do bloco (comparação natural)")
    p_ext.add_argument("--end-id", help="ID final do bloco (comparação natural)")
    p_ext.add_argument("--lead-in", type=int, default=15, help="Falas anteriores read-only (padrão: 15)")
    p_ext.add_argument("--lead-out", type=int, default=10, help="Falas seguintes read-only (padrão: 10)")
    p_ext.add_argument("--choice-links-col", default=None,
                       help="Coluna com IDs de destino de escolhas (puxa reações não contíguas para branch_context_readonly)")
    p_ext.add_argument("--strip-draft", dest="strip_draft", action="store_true", default=True,
                       help="Oculta por padrão os rascunhos sem aprovação para tradução direta a partir das fontes JA e EN")
    p_ext.add_argument("--keep-draft", dest="strip_draft", action="store_false",
                       help="Mantém textos de rascunho não aprovados no dossiê (apenas para auditoria legada)")
    p_ext.add_argument("--pretty", action="store_true",
                       help="Desativa a compactação de 1 linha por registro de diálogo")
    p_ext.add_argument("--text-cols", default=None,
                       help="Colunas de texto usadas no casamento do Spotlight, separadas por vírgula")
    p_ext.add_argument("--voice-samples", type=int, default=4,
                       help="Máximo de falas aprovadas anteriores por personagem ativo como few-shot de voz (padrão: 4)")
    p_ext.add_argument("--speaker-col", default="speaker", help="Coluna de falante para extrair exemplos de voz")
    p_ext.add_argument("--status-col", default="curation_status", help="Coluna de status editorial")
    p_ext.add_argument("--traducao-col", default="approved_text", help="Coluna de tradução aprovada")
    p_ext.add_argument("--original-col", default="original", help="Coluna do texto original")
    p_ext.add_argument("--output", default="dossie_cena_ativa.json", help="Arquivo JSON de saída do Spotlight")
    p_ext.set_defaults(func=cmd_extract_spotlight)

    # Subcomando: apply-subbatch
    p_app = subparsers.add_parser(
        "apply-subbatch",
        help="Valida no Hard Gate + Dossiê e grava um sub-lote (50-80 linhas) no SQLite com source_hash",
    )
    p_app.add_argument("--db", required=True, help="Caminho do banco SQLite")
    p_app.add_argument("--decisions", "--subbatch", "--input", dest="decisions", required=True, help="JSON com as decisões do sub-lote")
    p_app.add_argument("--table", default="entries", help="Tabela do SQLite (padrão: entries)")
    p_app.add_argument("--id-col", default="id", help="Coluna de ID (padrão: id)")
    p_app.add_argument("--original-col", default="original", help="Coluna do texto original")
    p_app.add_argument("--traducao-col", default="approved_text", help="Coluna do texto revisado")
    p_app.add_argument("--status-col", default="curation_status", help="Coluna de status editorial")
    p_app.add_argument("--notes-col", default="editorial_notes", help="Coluna de notas editoriais/LQA")
    p_app.add_argument("--scene-col", help="Coluna de cena para conferir que os IDs pertencem a --scene-id")
    p_app.add_argument("--scene-id", help="Cena do sub-lote (também lida de 'scene_id' no JSON)")
    p_app.add_argument("--start-id", help="Primeiro ID permitido do bloco")
    p_app.add_argument("--end-id", help="Último ID permitido do bloco")
    p_app.add_argument("--ignore-newlines", action="store_true", help="Ignora contagem de \\n no Hard Gate")
    p_app.add_argument("--allow-var-articles", action="store_true", help="Permite determinantes antes de qualquer variável")
    p_app.add_argument("--allow-var-articles-for", default=None, help="Libera determinante apenas antes destes tokens")
    p_app.add_argument("--allow-control-reorder", action="store_true", help="Permite inverter ordem de variáveis distintas (SOV -> SVO)")
    p_app.add_argument("--ui-mode", action="store_true", help="Escopo UI/menus: flexão por barra/parênteses vira aviso")
    p_app.add_argument("--allow-neutral-language", action="store_true", help="Permite linguagem neutra com 'e' (elu, todes)")
    p_app.add_argument("--bracket-tags", choices=("all", "heuristic"), default="all", help="Modo de colchetes ('all' ou 'heuristic')")
    p_app.add_argument("--ignore-control-tags", default=None, help="Tags de controle separadas por vírgula a ignorar na paridade do Hard Gate (ex.: [XENO:line])")
    p_app.add_argument("--disallow-chars", default="", help="Caracteres proibidos pelo atlas da fonte do jogo")
    p_app.add_argument("--ascii-punctuation", action="store_true", help="Bloqueia travessão, reticências unicode e aspas curvas")
    p_app.add_argument("--strict-terms", action="store_true", help="Promove desvios de termos/leitmotivs do --dossier a erro bloqueante")
    p_app.add_argument("--no-reclassify-unchanged", action="store_true", help="Desativa reclassificação anti-Goodhart de 'rewritten' sem edição")
    p_app.add_argument("--require-brief", default=None, help="Exige scene_brief.json válido antes de gravar")
    p_app.add_argument("--no-create-columns", action="store_true", help="Aborta se colunas de status/notas não existirem")
    p_app.add_argument("--no-history", action="store_true", help="Não registra em curation_history")
    p_app.add_argument("--no-lint", action="store_true", help="Não exibe avisos do Soft Gate")
    p_app.add_argument("--dossier", default=None, help="Dossiê ativo (dossie_cena_ativa.json) ou Glossário para validar termos/políticas")
    p_app.add_argument("--max-line-chars", type=int, default=None, help="Teto de caracteres por linha para o Soft Gate")
    p_app.add_argument("--var-char-estimate", type=int, default=8, help="Largura estimada de variáveis nominais (padrão: 8)")
    p_app.set_defaults(func=cmd_apply_subbatch)

    # Subcomando: write-back
    p_wb = subparsers.add_parser("write-back", help="Realimenta atomicamente o Glossário Mestre com novos termos, matrizes e Scene Handoff")
    p_wb.add_argument("--glossary", default="glossario_consulta.json", help="Caminho do Glossário Mestre")
    p_wb.add_argument("--delta", required=True, help="JSON de delta")
    p_wb.add_argument("--scene-id", default=None, help="Identificador opcional da cena")
    p_wb.add_argument("--last-line-id", type=int, default=None, help="Último ID da cena")
    p_wb.add_argument("--accept-canon-change", action="store_true", help="Autoriza alterar campos canônicos existentes (com log)")
    p_wb.add_argument("--keep-backups", type=int, default=30, help="Gerações de backup datado a manter (padrão: 30)")
    p_wb.add_argument("--dry-run", action="store_true", help="Mostra o resultado previsto sem gravar")
    p_wb.set_defaults(func=cmd_write_back)

    # Subcomando: validate-brief
    p_vb = subparsers.add_parser("validate-brief", help="Valida o scene_brief.json da 1ª Passagem")
    p_vb.add_argument("--brief", required=True, help="Caminho do scene_brief.json")
    p_vb.add_argument("--scene-id", default=None, help="Confere se scene_brief.scene_id coincide com esta cena")
    p_vb.set_defaults(func=cmd_validate_brief)

    # Subcomando: mqm-report
    p_mqm = subparsers.add_parser("mqm-report", help="Valida o parecer do Red Team (MQM + Hard Gate opcional) e exporta sub-lote")
    p_mqm.add_argument("--report", required=True, help="JSON do parecer MQM")
    p_mqm.add_argument("--db", default=None, help="Banco SQLite para validar 'proposed_text' no Hard Gate contra o original")
    p_mqm.add_argument("--table", default="entries", help="Tabela no SQLite (padrão: entries)")
    p_mqm.add_argument("--id-col", default="id", help="Coluna de ID no SQLite")
    p_mqm.add_argument("--scene-col", help="Coluna de cena, detectada automaticamente para scene_id e scene")
    p_mqm.add_argument("--original-col", default="original", help="Coluna do texto original no SQLite")
    p_mqm.add_argument("--dossier", default=None, help="Dossiê/Glossário para políticas técnicas do Hard Gate")
    p_mqm.add_argument("--ignore-newlines", action="store_true")
    p_mqm.add_argument("--allow-control-reorder", action="store_true")
    p_mqm.add_argument("--allow-var-articles-for", default=None)
    p_mqm.add_argument("--ui-mode", action="store_true")
    p_mqm.add_argument("--allow-neutral-language", action="store_true")
    p_mqm.add_argument("--bracket-tags", choices=("all", "heuristic"), default="all")
    p_mqm.add_argument("--export-subbatch", default=None, help="Exporta falas com 'proposed_text' para sublote.json")
    p_mqm.add_argument("--max-penalty-100", type=float, default=None, help="Reprova se penalidade/100 falas exceder este valor")
    p_mqm.set_defaults(func=cmd_mqm_report)

    # Subcomando: audit-canon (Fase 4)
    p_aud = subparsers.add_parser("audit-canon", help="Fase 4: audita deriva retroativa de termos/leitmotivs e source_hash alterado")
    p_aud.add_argument("--db", required=True, help="Caminho do banco SQLite")
    p_aud.add_argument("--glossary", default="glossario_consulta.json", help="Caminho do Glossário Mestre")
    p_aud.add_argument("--table", default="entries")
    p_aud.add_argument("--id-col", default="id")
    p_aud.add_argument("--original-col", default="original")
    p_aud.add_argument("--traducao-col", default="approved_text")
    p_aud.add_argument("--status-col", default="curation_status")
    p_aud.add_argument("--scene-col", default=None)
    p_aud.add_argument("--bracket-tags", choices=("all", "heuristic"), default="all")
    p_aud.add_argument("--report-json", default=None, help="Salva relatório completo em JSON")
    p_aud.add_argument("--fail-on-drift", action="store_true", help="Retorna exit 1 se houver deriva terminológica/leitmotiv")
    p_aud.add_argument("--fail-on-stale-hash", action="store_true", help="Retorna exit 1 se o texto original mudou após a curadoria")
    p_aud.set_defaults(func=cmd_audit_canon)

    # Subcomando: export-lqa (Fase 6)
    p_elqa = subparsers.add_parser("export-lqa", help="Fase 6: exporta linhas 'pendente_verificacao_ingame' para roteiro LQA")
    p_elqa.add_argument("--db", required=True, help="Caminho do banco SQLite")
    p_elqa.add_argument("--output", default="lqa_pendentes.json", help="JSON de saída das pendências")
    p_elqa.add_argument("--markdown", default=None, help="Gera também checklist legível em Markdown (ex.: roteiro_lqa.md)")
    p_elqa.add_argument("--table", default="entries")
    p_elqa.add_argument("--id-col", default="id")
    p_elqa.add_argument("--scene-col", default="scene_id")
    p_elqa.add_argument("--speaker-col", default="speaker")
    p_elqa.add_argument("--original-col", default="original")
    p_elqa.add_argument("--traducao-col", default="approved_text")
    p_elqa.add_argument("--status-col", default="curation_status")
    p_elqa.add_argument("--notes-col", default="editorial_notes")
    p_elqa.set_defaults(func=cmd_export_lqa)

    # Subcomando: resolve-lqa (Fase 6)
    p_rlqa = subparsers.add_parser("resolve-lqa", help="Fase 6: valida no Hard Gate e fecha pendências LQA como 'approved_lqa'")
    p_rlqa.add_argument("--db", required=True, help="Caminho do banco SQLite")
    p_rlqa.add_argument("--resolutions", required=True, help="JSON com resoluções LQA ([{'id':..., 'approved_text':..., 'note':...}])")
    p_rlqa.add_argument("--dossier", default=None, help="Glossário/Dossiê opcional para políticas técnicas")
    p_rlqa.add_argument("--table", default="entries")
    p_rlqa.add_argument("--id-col", default="id")
    p_rlqa.add_argument("--original-col", default="original")
    p_rlqa.add_argument("--traducao-col", default="approved_text")
    p_rlqa.add_argument("--status-col", default="curation_status")
    p_rlqa.add_argument("--notes-col", default="editorial_notes")
    p_rlqa.add_argument("--ignore-newlines", action="store_true")
    p_rlqa.add_argument("--allow-var-articles", action="store_true")
    p_rlqa.add_argument("--allow-var-articles-for", default=None)
    p_rlqa.add_argument("--allow-control-reorder", action="store_true")
    p_rlqa.add_argument("--ui-mode", action="store_true")
    p_rlqa.add_argument("--allow-neutral-language", action="store_true")
    p_rlqa.add_argument("--bracket-tags", choices=("all", "heuristic"), default="all")
    p_rlqa.add_argument("--disallow-chars", default="")
    p_rlqa.add_argument("--ascii-punctuation", action="store_true")
    p_rlqa.add_argument("--max-line-chars", type=int, default=None)
    p_rlqa.set_defaults(func=cmd_resolve_lqa)

    args = parser.parse_args()
    try:
        args.func(args)
    except ValueError as exc:
        print(f"[ERRO] {exc}")
        sys.exit(2)


if __name__ == "__main__":
    main()
