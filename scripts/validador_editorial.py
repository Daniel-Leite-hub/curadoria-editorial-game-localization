#!/usr/bin/env python3
"""
validador_editorial.py (v7.5.0)
Utilitário de linha de comando e biblioteca reutilizável para validação determinística
(Hard Gate técnico + Soft Gate de higiene editorial, sociolinguística, prosódia, CPS e
aderência ao dossiê/glossário) em projetos de tradução e curadoria editorial direta em
Díade (JA Soberano + EN Estrutural -> PT-BR), calibrado para LLMs de raciocínio profundo.

Suporta leitura direta de arquivos JSON (--json), bancos SQLite (--db) ou a
combinação dos dois (--json sublote.json --db catalogo.sqlite), em que o JSON
fornece o texto proposto e o banco fornece o original via lookup indexado O(log N).

Changelog v6.0.0:
- Tradução Autoral Direta em Díade (JA + EN -> PT-BR): suporte nativo aos status de
  tradução direta ('approved_direct', 'translated', 'curated') sem exigir comparação com
  rascunho prévio em PT-BR.
- Proteção Anti-Falso-Positivo CJK em Glossários Grandes ('exclude_compounds' /
  'negative_tokens'): remove palavras compostas irrelevantes (ex.: '気持ち', '元気') antes
  de testar kanjis curtos (ex.: '気'), impedindo falsos alertas terminológicos.
- Detector de Context Rot Intrínseco (Tradução Direta sem draft_text): além de monitorar
  saltos na taxa 'validated', detecta compressão anômala ('Telegraphic Drift') na 2ª
  metade do bloco comparando a razão de comprimento len(PT-BR)/len(Fonte) entre as metades.
"""

import os
import re
import sys
import json
import random
import hashlib
import pathlib
import sqlite3
import argparse
import statistics
import unicodedata
from dataclasses import dataclass
from difflib import SequenceMatcher
from collections import Counter
from functools import lru_cache
from typing import Tuple, List, Dict, Any, Optional, Iterable, Set

VERSION = "7.5.0"

# ============================================================================
# 0. UTILITÁRIOS COMPARTILHADOS E MORFOLOGIA (importados pelo gerenciador_spotlight)
# ============================================================================

_IDENTIFICADOR_SQL_REGEX = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_CJK_REGEX = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af\uff66-\uff9f]")
_LATIN_ALNUM_REGEX = re.compile(r"[a-z0-9à-öø-ÿ]")

_CONECTORES_INVARIAVEIS: Set[str] = {
    "de", "das", "dos", "a", "o", "as", "os", "e", "ou", "em", "na", "no", "nas", "nos",
    "por", "pelo", "pela", "pelos", "pelas", "para", "com", "sem", "sob", "sobre",
    "of", "the", "in", "on", "at", "by", "for", "with", "from", "to", "and", "or",
}


def validar_identificador_sql(nome: str, rotulo: str = "identificador") -> str:
    """Impede injeção via nomes de tabela/coluna interpolados no SQL."""
    if not isinstance(nome, str) or not _IDENTIFICADOR_SQL_REGEX.match(nome):
        raise ValueError(f"{rotulo} SQL inválido: {nome!r} (use apenas letras, dígitos e '_').")
    return nome


def abrir_sqlite_somente_leitura(db_path: str) -> sqlite3.Connection:
    """Abre o banco SQLite em modo imutável somente leitura (URI ?mode=ro)."""
    if db_path == ":memory:":
        conn = sqlite3.connect(db_path)
    else:
        caminho_abs = pathlib.Path(db_path).resolve()
        if not caminho_abs.exists():
            raise sqlite3.OperationalError(f"Banco SQLite não encontrado: {db_path}")
        uri = f"{caminho_abs.as_uri()}?mode=ro"
        conn = sqlite3.connect(uri, uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def calcular_hash_origem(texto_original: Optional[str]) -> str:
    """Gera hash SHA-256 curto (16 hex) normalizado em NFC para rastreabilidade de origem."""
    normalizado = unicodedata.normalize("NFC", texto_original or "")
    return hashlib.sha256(normalizado.encode("utf-8")).hexdigest()[:16]


def calcular_taxa_edicao(texto_anterior: Optional[str], texto_novo: Optional[str]) -> float:
    """
    Retorna razão de alteração [0.0, 1.0] baseada em subsequência comum (0.0 = idêntico).
    Permite auditar reescritas cosméticas e prevenir distorção de validated_rate (Lei de Goodhart).
    """
    a = (texto_anterior or "").strip()
    b = (texto_novo or "").strip()
    if a == b:
        return 0.0
    if not a or not b:
        return 1.0
    return round(1.0 - SequenceMatcher(None, a, b).ratio(), 4)


def normalizar_texto_busca(valor: str) -> str:
    """NFKC + minúsculas: unifica katakana de meia largura, largura total e ligaduras."""
    return unicodedata.normalize("NFKC", valor or "").lower()


def _padrao_palavra_flexionada(palavra: str) -> str:
    """Gera padrão regex que aceita singular e plurais regulares em PT/EN para uma palavra."""
    esc = re.escape(palavra)
    if len(palavra) < 3:
        return esc
    alternativas = [esc + r"(?:s|es)?"]
    if palavra.endswith("ão") and len(palavra) >= 4:
        alternativas.append(re.escape(palavra[:-2]) + r"(?:ões|ães|ãos)")
    elif palavra.endswith("m") and len(palavra) >= 4:
        alternativas.append(re.escape(palavra[:-1]) + r"ns")
    elif palavra.endswith(("al", "el", "ol", "ul")) and len(palavra) >= 4:
        alternativas.append(re.escape(palavra[:-1]) + r"[ií]s")
        if palavra.endswith("el"):
            alternativas.append(re.escape(palavra[:-2]) + r"eis")
    elif palavra.endswith("il") and len(palavra) >= 4:
        alternativas.append(re.escape(palavra[:-2]) + r"(?:is|eis|éis)")
    elif palavra.endswith("y") and len(palavra) >= 4 and palavra[-2] not in "aeiouáéíóúâêô":
        alternativas.append(re.escape(palavra[:-1]) + r"ies")
    elif palavra.endswith("fe") and len(palavra) >= 4:
        alternativas.append(re.escape(palavra[:-2]) + r"ves")
    elif palavra.endswith("f") and len(palavra) >= 4:
        alternativas.append(re.escape(palavra[:-1]) + r"ves")

    if len(alternativas) == 1:
        return alternativas[0]
    return "(?:" + "|".join(dict.fromkeys(alternativas)) + ")"


def padrao_termo_flexionado(candidato: str) -> str:
    """
    Gera padrão regex para termos simples ou compostos ('Espada da Aurora' -> 'Espadas da Aurora',
    'Sword of Dawn' -> 'Swords of Dawn', 'Projétil Mágico' -> 'Projéteis Mágicos').
    """
    partes = [p for p in candidato.strip().split() if p]
    if not partes:
        return ""
    if len(partes) == 1:
        return _padrao_palavra_flexionada(partes[0])

    tokens_regex: List[str] = []
    for tok in partes:
        if tok in ("da", "do"):
            tokens_regex.append(re.escape(tok) + r"s?")
        elif tok in _CONECTORES_INVARIAVEIS or len(tok) < 3:
            tokens_regex.append(re.escape(tok))
        else:
            tokens_regex.append(_padrao_palavra_flexionada(tok))
    return r"\s+".join(tokens_regex)


def remover_compostos_excluidos(corpus_lower: str, exclude_compounds: Optional[Iterable[str]]) -> str:
    """
    Remove compostos negativos ('exclude_compounds' / 'negative_tokens') antes do casamento CJK
    para evitar falsos positivos de kanjis curtos em glossários grandes (ex.: '気' dentro de '気持ち', '元気').
    """
    if not corpus_lower or not exclude_compounds:
        return corpus_lower
    limpo = corpus_lower
    for comp in exclude_compounds:
        if isinstance(comp, str) and comp.strip():
            alvo = normalizar_texto_busca(comp.strip())
            if alvo and alvo in limpo:
                limpo = limpo.replace(alvo, " ")
    return limpo


@lru_cache(maxsize=None)
def _compilar_regex_termo(candidato: str) -> Optional[re.Pattern]:
    """Compila e cacheia regex de fronteira de palavra com flexão para evitar thrashing de re._cache."""
    padrao = padrao_termo_flexionado(candidato)
    if not padrao:
        return None
    return re.compile(r"(?<!\w)" + padrao + r"(?!\w)")


def casa_no_corpus(
    candidato: str,
    corpus_lower: str,
    exclude_compounds: Optional[Iterable[str]] = None,
) -> bool:
    """CJK: substring (com máscara opcional de exclude_compounds). Demais escritas: fronteira de palavra com plural simples/composto."""
    if not candidato:
        return False
    texto_alvo = remover_compostos_excluidos(corpus_lower, exclude_compounds) if exclude_compounds else corpus_lower
    if _CJK_REGEX.search(candidato):
        return candidato in texto_alvo
    if len(candidato) < 2:
        return False
    rx = _compilar_regex_termo(candidato)
    if rx is None:
        return False
    return rx.search(texto_alvo) is not None


def chave_id_natural(valor: Any) -> Tuple[int, Any]:
    """Chave de ordenação natural: IDs numéricos por valor, demais por texto."""
    if isinstance(valor, bool):
        return (1, str(valor))
    if isinstance(valor, (int, float)):
        return (0, valor)
    texto = str(valor).strip()
    if re.fullmatch(r"-?\d+", texto):
        return (0, int(texto))
    return (1, texto)


def id_no_intervalo(valor: Any, inicio: Any = None, fim: Any = None) -> bool:
    """Compara IDs de forma natural (numérica quando ambos são numéricos)."""
    chave = chave_id_natural(valor)
    if inicio is not None and inicio != "":
        k_ini = chave_id_natural(inicio)
        if chave[0] != k_ini[0] or chave < k_ini:
            return False
    if fim is not None and fim != "":
        k_fim = chave_id_natural(fim)
        if chave[0] != k_fim[0] or chave > k_fim:
            return False
    return True


COLUNAS_FALLBACK_TRADUCAO = ("approved_text", "draft_text", "translation", "pt_br", "automatic_text", "automatic")
CHAVES_ORIGINAL_JSON = ("original", "source", "source_text", "orig", "ja", "text_ja")
CHAVES_TRADUCAO_JSON = ("approved_text", "translation", "pt_br", "trad", "draft_text", "automatic_text", "automatic")


def primeiro_texto(registro: Dict[str, Any], chaves: Iterable[str]) -> Optional[str]:
    for chave in chaves:
        if chave and chave in registro and registro[chave] not in (None, ""):
            return str(registro[chave])
    return None


def configurar_saida_utf8() -> None:
    """Evita UnicodeEncodeError em consoles/pipes Windows (cp1252)."""
    for fluxo in (sys.stdout, sys.stderr):
        try:
            fluxo.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


# ============================================================================
# 1. PADRÕES DE TAGS DE CONTROLE E BUNDLES IMUTÁVEIS DE CONFIGURAÇÃO
# ============================================================================

BRACKET_TAG_ALL = r"\[[0-9A-Za-z_:#@-]+\]"
BRACKET_TAG_HEURISTIC = (
    r"(?-i:\[(?:[0-9A-Z_:#@-]+|[0-9A-Za-z_:#@-]*[0-9_:#@][0-9A-Za-z_:#@-]*)\])"
)

_OUTROS_CONTROLES = [
    r"＠[0-9]{6}#[0-9]{2}",                                # Tags de disparo proprietárias de RPGs ＠034023#00
    r"\x1b(?:\[[0-9;]*[A-Za-z]|[A-Z][0-9]*)",              # Escape real: CSI ANSI (\x1b[0m) ou letra + dígitos (\x1bC2, \x1bR)
    r"\\x1[bB](?:\[[0-9;]*[A-Za-z]|[A-Z][0-9]*)",          # Mesmo escape gravado como texto literal "\x1bC2"
    r"<[^<>\s][^<>]*>",                                    # Tags HTML/XML (<color=#ff0000>, <br>)
    r"\{[0-9A-Za-z_][0-9A-Za-z_:.\-]*\}",                  # Variáveis {0}, {player_name}, {item.name}, {0:N2}
    r"%%|%(?:\d+\$)?[-+0#]*\d*(?:\.\d+)?[sdifxXuc]",       # printf: %s, %d, %02d, %1$s, %.2f e %% literal
]

_BRACE_CONTROL_TAG_REGEX = re.compile(
    r"\{/?(?:w|p|nw|b|i|s|u|r|c|n|br|nl|lf|wait|pause|delay|speed|cps|shake|quake|flash|"
    r"sfx|se|bgm|bgs|me|voice|vo|color|col|size|font|style|align|alpha|opacity|ruby|rt|"
    r"page|clear|reset|end|icon|img|anim|emotion|face|pose|cam|camera|sync)"
    r"(?:[:=_.\-][^}]*)?\}",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class _RegexBundle:
    control_regex: "re.Pattern"
    transparent_regex: "re.Pattern"


def _criar_bundle(padrao_colchete: str) -> _RegexBundle:
    padroes_controle = [padrao_colchete] + _OUTROS_CONTROLES
    ctrl_re = re.compile("|".join(f"(?:{p})" for p in padroes_controle))
    transp_re = re.compile(
        "|".join([
            padrao_colchete,
            r"＠[0-9]{6}#[0-9]{2}",
            r"\x1b(?:\[[0-9;]*[A-Za-z]|[A-Z][0-9]*)",
            r"\\x1[bB](?:\[[0-9;]*[A-Za-z]|[A-Z][0-9]*)",
            r"<[^<>\s][^<>]*>",
            _BRACE_CONTROL_TAG_REGEX.pattern,
        ]),
        re.IGNORECASE,
    )
    return _RegexBundle(control_regex=ctrl_re, transparent_regex=transp_re)


_BUNDLES_COLCHETE: Dict[str, _RegexBundle] = {
    "all": _criar_bundle(BRACKET_TAG_ALL),
    "heuristic": _criar_bundle(BRACKET_TAG_HEURISTIC),
}

BRACKET_TAGS_MODE = "all"
COMBINED_CONTROL_REGEX = _BUNDLES_COLCHETE["all"].control_regex
_TRANSPARENT_INLINE_TAG_REGEX = _BUNDLES_COLCHETE["all"].transparent_regex


@dataclass(frozen=True)
class ValidationConfig:
    """Configuração imutável de validação (evita efeitos colaterais de estado global)."""
    bracket_tags: str = "all"
    ignorar_quebras: bool = False
    permitir_colisao_variavel: bool = False
    permitir_reordenacao_controles: bool = False
    variaveis_liberadas: Tuple[str, ...] = ()
    modo_ui: bool = False
    permitir_linguagem_neutra: bool = False
    disallow_chars: str = ""
    ignorar_tags_controle: Tuple[str, ...] = ()
    permitir_rubricas_acessiveis: bool = False


def _obter_bundle(modo: Optional[str] = None) -> _RegexBundle:
    m = modo or BRACKET_TAGS_MODE
    if m not in _BUNDLES_COLCHETE:
        raise ValueError(f"--bracket-tags inválido: {m!r} (use 'all' ou 'heuristic').")
    return _BUNDLES_COLCHETE[m]


def configurar_tags_colchete(modo: str = "all") -> None:
    """
    Define o modo padrão de '[...]' ('all' ou 'heuristic') para chamadas legadas sem
    bracket_tags explícito, reutilizando bundles pré-compilados.
    """
    global COMBINED_CONTROL_REGEX, _TRANSPARENT_INLINE_TAG_REGEX, BRACKET_TAGS_MODE
    bundle = _obter_bundle(modo)
    COMBINED_CONTROL_REGEX = bundle.control_regex
    _TRANSPARENT_INLINE_TAG_REGEX = bundle.transparent_regex
    BRACKET_TAGS_MODE = modo


# ============================================================================
# 2. PADRÕES DE HARD GATE (ERROS BLOQUEANTES DE INTEGRIDADE E REGRAS CANÔNICAS)
# ============================================================================

# Substantivos/gerúndios/radicais que, ao iniciar *...*, (...) ou [...], indicam rubrica teatral
_RUBRICAS_NOMINAIS = (
    r"suspir\w*|risos?|risadas?|risadinhas?|rindo|tossindo|gemidos?|gemendo|"
    r"soluços?|soluçando|fungando|fungada|arfando|arfante|pigarr\w*|bocej\w*|"
    r"sighs?|sighing|chuckles?|chuckling|gasps?|gasping|groans?|groaning|coughs?|coughing|"
    r"sobs|sobbing|laughs?|laughing|giggles?|sniffs?|yawns?"
)
# Formas verbais curtas ('ri', 'tosse', 'geme'...) que podem ocorrer em itálico dramático
# legítimo ('Ele sempre *ri da desgraça alheia*'): só bloqueiam quando isoladas ou seguidas
# apenas de modificador adverbial típico de rubrica antes do delimitador de fechamento.
_RUBRICAS_VERBOS_MOD = (
    r"(?:ri|tosse|geme|soluça|funga|arfa)"
    r"(?:\s+(?:baixinho|alto|forte|fraco|seco|frio|nervos\w*|sozinh\w*|aliviad\w*|"
    r"irônic\w*|sarcástic\w*|sem\s+graça|de\s+leve|de\s+nervoso|[a-zà-öø-ÿ]{3,}mente))?"
)

FORBIDDEN_STAGE_DIRECTIONS_REGEX = re.compile(
    rf"\*\s*(?:(?:{_RUBRICAS_NOMINAIS})\b[^*\n]{{0,30}}|{_RUBRICAS_VERBOS_MOD}\s*)\*"
    rf"|\(\s*(?:(?:{_RUBRICAS_NOMINAIS})\b[^()\n]{{0,30}}|{_RUBRICAS_VERBOS_MOD}\s*)\)"
    rf"|\[\s*(?:(?:{_RUBRICAS_NOMINAIS})\b[^\[\]\n]{{0,30}}|{_RUBRICAS_VERBOS_MOD}\s*)\]"
    r"|(?m:^\s*(?:suspiro|suspira|risos|tosse|sigh|chuckle|gasp|groan)\s*(?:\.{2,}|…|[.!])?\s*$)",
    re.IGNORECASE,
)

# Contração Zero ampliada (v5.0.0): artigos, contrações, demonstrativos soltos/contraídos,
# possessivos e quantificadores flexionados antes de variável procedural nominal.
VARIABLE_ARTICLE_COLLISION_REGEX = re.compile(
    r"\b("
    r"o|a|os|as|um|uma|uns|umas|do|da|dos|das|no|na|nos|nas|pelo|pela|pelos|pelas|ao|à|aos|às|"
    r"num|numa|nuns|numas|dum|duma|duns|dumas|"
    r"este|esta|estes|estas|esse|essa|esses|essas|aquele|aquela|aqueles|aquelas|"
    r"deste|desta|destes|destas|desse|dessa|desses|dessas|daquele|daquela|daqueles|daquelas|"
    r"neste|nesta|nestes|nestas|nesse|nessa|nesses|nessas|naquele|naquela|naqueles|naquelas|"
    r"àquele|àquela|àqueles|àquelas|"
    r"meu|minha|meus|minhas|teu|tua|teus|tuas|seu|sua|seus|suas|nosso|nossa|nossos|nossas|vosso|vossa|vossos|vossas|"
    r"todo|toda|todos|todas|outro|outra|outros|outras|algum|alguma|alguns|algumas|nenhum|nenhuma|nenhuns|nenhumas|"
    r"muito|muita|muitos|muitas|pouco|pouca|poucos|poucas|tanto|tanta|tantos|tantas|quanto|quanta|quantos|quantas|"
    r"certo|certa|certos|certas|vários|várias|diversos|diversas|mesmo|mesma|mesmos|mesmas|próprio|própria|próprios|próprias"
    r")\s+"
    r"(\{[A-Za-z0-9_][A-Za-z0-9_:.\-]*\}|%(?:\d+\$)?[sd]\b)",
    re.IGNORECASE,
)

FORBIDDEN_GENDER_SLASH_REGEX = re.compile(
    r"\b[A-Za-zÀ-ÖØ-öø-ÿ]{3,}(?:\(a\)|\(o\)|\(as\)|\(os\)|/a\b|/o\b|/as\b|/os\b)",
    re.IGNORECASE,
)
FORBIDDEN_GRAPHIC_NEUTRAL_REGEX = re.compile(
    r"\b(?:todxs|todx|amigxs|amigx|elxs|elx|amig@s?|tod@s?)(?=\W|$)",
    re.IGNORECASE,
)
NEUTRAL_E_LANGUAGE_REGEX = re.compile(
    r"\b(?:todes|elu|elus|delu|delus|nelu|nelus|amigues|amigue|menines|meninu|querides)\b",
    re.IGNORECASE,
)

ORPHAN_PUNCTUATION_REGEX = re.compile(r"\n[ \t]*(?!\.\.\.)[.,;:?!]+")
EMOTICON_REGEX = re.compile(r"(?:[:;=8][\-^]?[()])|(?:[()][\-^]?[:;=])")

ASCII_PUNCTUATION_FORBIDDEN = "—–…“”‘’«»"

# ============================================================================
# 3. PADRÕES DE SOFT GATE (PROSÓDIA, DECALQUES, SOCIOLINGUÍSTICA E FRATURAS)
# ============================================================================

SYNTACTIC_FRACTURE_NEWLINE_REGEX = re.compile(
    r"\b(o|a|os|as|um|uma|de|do|da|dos|das|em|no|na|nos|nas|por|pelo|pela|para|com|sem|sob|que|se|me|te|lhe)[ \t]*\n",
    re.IGNORECASE,
)

ECHO_WINDOW_WORDS = 12
ECHO_STOPWORDS = {
    "não", "são", "estão", "então", "tão", "vão", "dão", "hão", "mão", "mãos", "pão", "pães",
    "chão", "chãos", "cão", "cães", "irmão", "irmãos", "senão", "serão", "terão", "irão",
    "farão", "dirão", "darão", "verão", "estarão", "poderão", "somente", "mente", "semente",
    "sementes", "clemente", "inclemente", "veemente", "demente", "dormente", "dormentes",
    "dor", "por", "for", "flor", "cor", "pior", "maior", "menor", "melhor", "amor",
    "favor", "senhor", "redor", "quando", "mundo", "fundo", "segundo",
}
ECHO_GROUPS = [
    ("-ão/-ção/-são", re.compile(r"(?:ão|ões)$"), 3),
    ("-mente", re.compile(r"mente$"), 2),
    ("-dade", re.compile(r"dades?$"), 3),
    ("-oso/-osa", re.compile(r"os[oa]s?$"), 3),
    ("-dor/-tor", re.compile(r"(?:d|t)or(?:es)?$"), 3),
    ("-ndo (gerúndio)", re.compile(r"[aeio]ndo$"), 3),
]
_PALAVRA_REGEX = re.compile(r"[A-Za-zÀ-ÖØ-öø-ÿ]+(?:-[A-Za-zÀ-ÖØ-öø-ÿ]+)*")

EDITORIAL_LINT_PATTERNS = [
    (
        re.compile(r"\batravés\s+d(?:e|o|a|os|as)\b", re.IGNORECASE),
        "Decalque potencial ('através de'): se indicar meio/instrumento e não travessia física, prefira 'por meio de', 'com' ou 'mediante'.",
    ),
    (
        re.compile(r"\bem\s+termos\s+de\b", re.IGNORECASE),
        "Decalque sintático ('em termos de'): prefira 'quanto a', 'no quesito' ou 'sob o aspecto'.",
    ),
    (
        re.compile(r"\b(?:ao|no)\s+final\s+do\s+dia\b", re.IGNORECASE),
        "Decalque ('at the end of the day'): se não for literal, prefira 'no fim das contas' ou 'afinal'.",
    ),
    (
        re.compile(r"\b(?:era|foi|seria|fui|fomos|eram)\s+capaz(?:es)?\s+de\b", re.IGNORECASE),
        "Decalque potencial ('was able to'): se não indicar capacidade moral/potencial, prefira 'conseguia', 'pôde' ou o verbo direto.",
    ),
    (
        re.compile(r"\bpref(?:er|ir)\w*\b[^.!?\n]*?\bdo\s+que\b", re.IGNORECASE),
        "Regência de 'preferir' (Critério 6): em registro culto, 'preferir' rege 'a' ('preferia a morte à desonra'), sem 'do que'.",
    ),
    (
        re.compile(
            r"\bimpli(?:c(?:a|ar|ará|arão|aria|ariam|am|ava|avam|ando|ado|ou|aram|asse)|qu(?:e|em))"
            r"\s+(?:em|no|na|nos|nas|num|numa)\b",
            re.IGNORECASE,
        ),
        "Regência de 'implicar' (Critério 6): no sentido de acarretar, é transitivo direto (sem 'em').",
    ),
    (
        re.compile(r"\bpor\s+cada\b", re.IGNORECASE),
        "Cacófato ('por cada' → 'porcada'): prefira 'a cada' ou 'para cada'.",
    ),
    (
        re.compile(r"\bboca\s+dela\b", re.IGNORECASE),
        "Cacófato ('boca dela' → 'cadela'): reestruture ('a boca da moça', 'seus lábios').",
    ),
    (
        re.compile(r"\bvez\s+passada\b", re.IGNORECASE),
        "Cacófato ('vez passada' → 'vespa'): prefira 'da última vez' ou 'na ocasião anterior'.",
    ),
    (
        re.compile(r"\balma\s+minha\b", re.IGNORECASE),
        "Cacófato ('alma minha' → 'maminha'): prefira 'minha alma'.",
    ),
    (
        re.compile(r"\b(?:dar|dê|dá|deu|dou|dando)\s+uma\s+mão\b", re.IGNORECASE),
        "Cacófato ('uma mão' → 'mamão'): prefira 'dar uma ajuda', 'dar uma força'.",
    ),
    (
        re.compile(r"\b[A-Za-zÀ-ÖØ-öø-ÿ]{3,}\((?:s|es|m)\)", re.IGNORECASE),
        "Flexão de número entre parênteses ('tentativa(s)', 'Resta(m)'): use a forma anunciativa ('Tentativas restantes: {count}.').",
    ),
    (
        re.compile(
            r"\bassist(?:i|iu|ir|imos|iram|ia|iam|e|em|o|indo|isse)\s+"
            r"(?:o|os|a|as)\b(?!\s+(?:um|uma|uns|umas)\b)",
            re.IGNORECASE,
        ),
        "Regência de 'assistir' (Critério 6): no sentido de presenciar, registro culto pede 'assistir a/ao/à' "
        "('assistiu ao duelo'). Em fala coloquial, aceite se coerente com a voz (Critério 5).",
    ),
    (
        re.compile(
            r"\bvis(?:a|am|o|ava|avam|ou|aram|ar|ando|asse)\s+"
            r"(?:o|os|a|as)\b(?!\s+(?:um|uma|uns|umas)\b)",
            re.IGNORECASE,
        ),
        "Regência de 'visar' (Critério 6): no sentido de pretender, a norma tradicional pede 'visar ao/à'; "
        "o uso direto é abonado (Bechara, Luft) e cabe em fala coloquial.",
    ),
    (
        re.compile(
            r"\b(?:des)?obedec(?:e|em|i|eu|eram|er|ia|iam|endo|esse|a|am)\s+"
            r"(?:o|os|a|as)\b(?!\s+(?:um|uma|uns|umas)\b)",
            re.IGNORECASE,
        ),
        "Regência de 'obedecer' (Critério 6): registro culto pede 'obedecer ao/à/aos/às'. Em fala popular, aceite se coerente com a voz.",
    ),
    (
        re.compile(
            r"\b(?:época|tempo|momento|dia|noite|ano|anos|era|hora|ocasião|situação|batalha|guerra|luta|"
            r"carta|livro|tratado|acordo|conversa|reunião|caso|ideia|plano|sonho|história|fase|capítulo)\s+onde\b",
            re.IGNORECASE,
        ),
        "'Onde' com antecedente não espacial (Critério 6): em narração/registro culto, prefira 'em que', "
        "'no qual' ou 'quando'. Em fala popular, aceite se coerente com a voz.",
    ),
    (
        re.compile(
            r"\b(?:p[ôo]s|p[õo]e|colocou|coloca|levantou|levanta|ergueu|ergue|abaixou|baixou|balançou|balança|"
            r"coçou|coça|fechou|fecha|abriu|abre|estendeu|estende|cruzou|cruza|apertou|aperta)\s+"
            r"(?:sua|seu|suas|seus)\s+"
            r"(?:mão|mãos|cabeça|olhos|braço|braços|perna|pernas|rosto|boca|punho|punhos|dedo|dedos|testa)\b",
            re.IGNORECASE,
        ),
        "Decalque de possessivo (Critério 7, Rónai): com partes do corpo o PT-BR usa artigo "
        "('levantou a mão', não 'levantou sua mão').",
    ),
    (
        re.compile(
            r"\b(eu|você|ele|ela|nós|eles|elas)\s+"
            r"(?:acho|achava|acha|penso|pensava|pensa|creio|cria|sei|sabia|sabe|disse|falei|quero|queria|quer)\s+"
            r"que\s+\1\b",
            re.IGNORECASE,
        ),
        "Sujeito pronominal duplicado (Critério 7): se for decalque mecânico de 'I think that I', omita o 2º pronome "
        "('Acho que deveria ir'); em fala espontânea, mantenha apenas quando houver foco contrastivo ou desambiguação (Duarte, 1995).",
    ),
    # --- v5.0.0: Sociolinguística do PB (Cyrino, 1997; Bagno, 2012) e anti-translationese ---
    (
        re.compile(
            r"\b[A-Za-zÀ-ÖØ-öø-ÿ]{2,}-(?:me|te|se|o|a|os|as|lo|la|los|las|no|na|nos|nas|lhe|lhes)-"
            r"(?:ei|ás|á|emos|eis|ão|ia|ias|íamos|íeis|iam)\b",
            re.IGNORECASE,
        ),
        "Mesóclise detectada (P0 / Critério 6): soa artificial em PT-BR salvo personagem deliberadamente arcaico/litúrgico.",
    ),
    (
        re.compile(
            r"\b(?:pra|tá|tô|cê|cês|né|num|numa|a\s+gente)\b[^.!?\n]{0,40}"
            r"(?:\b[A-Za-zÀ-ÖØ-öø-ÿ]{2,}-(?:lo|la|los|las|no|na|nos|nas|o|a|os|as|lhe|lhes)\b|\b(?:o|a|os|as)\s+[A-Za-zÀ-ÖØ-öø-ÿ]+(?:ou|aram|ei|eu|iu|iram)\b)",
            re.IGNORECASE,
        ),
        "Choque sociolinguístico de registro (Critério 6, Cyrino/Bagno): marca oral ('pra/tá/tô/cê/a gente') combinada a "
        "clítico acusativo literário ('-lo/-la', 'o/a + verbo'). Na fala coloquial em PT-BR, prefira objeto nulo ('Vi ontem') ou reestruturação.",
    ),
    (
        re.compile(
            r"\b(?:vou|vai|vamos|vão|irei|irá|iremos|irão)\s+estar\s+[A-Za-zÀ-ÖØ-öø-ÿ]+ndo\b",
            re.IGNORECASE,
        ),
        "Gerundismo ('vai estar fazendo' — Critério 7): substitua pelo futuro simples ou perifrástico ('vai fazer' / 'fará').",
    ),
]


# ============================================================================
# 4. FUNÇÕES NÚCLEO DE EXTRAÇÃO, SANITIZAÇÃO, CPS, DOSSIÊ E VALIDAÇÃO
# ============================================================================

def extrair_controles(
    texto: str,
    incluir_quebras: bool = True,
    modo_colchetes: Optional[str] = None,
) -> List[str]:
    """Extrai a sequência ordenada de comandos de controle (e quebras de linha se incluir_quebras=True)."""
    bundle = _obter_bundle(modo_colchetes)
    controles: List[str] = []
    linhas = texto.split("\n")
    for i, linha in enumerate(linhas):
        controles.extend(m.group(0) for m in bundle.control_regex.finditer(linha))
        if incluir_quebras and i < len(linhas) - 1:
            controles.append("\n")
    return controles


def remover_controles_para_lint(texto: str, modo_colchetes: Optional[str] = None) -> str:
    """Remove tags técnicas de controle para análise limpa de texto e prosódia."""
    return _obter_bundle(modo_colchetes).control_regex.sub("", texto or "")


def remover_controles_para_medicao(
    texto: str,
    var_char_estimate: int = 8,
    modo_colchetes: Optional[str] = None,
) -> str:
    """
    Remove tags invisíveis de formatação/efeito (0 chars) e substitui variáveis
    nominais de runtime ({player_name}, %s) por um placeholder de largura estimada.
    """
    bundle = _obter_bundle(modo_colchetes)
    sem_invisiveis = bundle.transparent_regex.sub("", texto or "")
    placeholder = "X" * max(0, int(var_char_estimate or 0))

    def _sub_var(match: re.Match) -> str:
        tok = match.group(0)
        if tok == "%%":
            return "%"
        return placeholder

    return bundle.control_regex.sub(_sub_var, sem_invisiveis)


def calcular_cps_linha(
    traduzido: str,
    duracao_segundos: float,
    var_char_estimate: int = 8,
    modo_colchetes: Optional[str] = None,
) -> Optional[float]:
    """Calcula caracteres visíveis por segundo (CPS) para legendas/barks com tempo de áudio."""
    if duracao_segundos is None or duracao_segundos <= 0:
        return None
    medido = remover_controles_para_medicao(
        traduzido or "", var_char_estimate=var_char_estimate, modo_colchetes=modo_colchetes
    )
    visiveis = len(medido.replace("\n", " ").strip())
    if visiveis == 0:
        return 0.0
    return round(visiveis / float(duracao_segundos), 2)


def sanitizar_pontuacao_orfa(texto: str) -> str:
    """
    Sugere correção para pontuações soltas após quebras de linha indevidas
    ("palavra\\n," -> "palavra,\\n"), preservando reticências de início de linha.
    """
    texto = re.sub(r"[ \t]*\n[ \t]*(?!\.\.\.)([.,?!:;]+)[ \t]*$", r"\1", texto)
    texto = re.sub(r"[ \t]*\n[ \t]*(?!\.\.\.)([.,?!:;]+)[ \t]*", r"\1\n", texto)
    return texto


sanitizar_pontuacao_orfã = sanitizar_pontuacao_orfa

_XML_TAG_NAME_REGEX = re.compile(r"^<(/?)([A-Za-z0-9_:-]+)")


def _ordem_fechamento_tags_valida(tags_inline: List[str]) -> bool:
    """Garante que nenhuma tag de fechamento </tag> ocorra antes da respectiva abertura <tag...>."""
    pilha: List[str] = []
    for tok in tags_inline:
        if not (tok.startswith("<") and tok.endswith(">")) or tok.endswith("/>"):
            continue
        m = _XML_TAG_NAME_REGEX.match(tok)
        if not m:
            continue
        fechando, nome = bool(m.group(1)), m.group(2).lower()
        if nome in ("br", "hr", "img", "p", "page"):
            continue
        if not fechando:
            pilha.append(nome)
        else:
            if nome not in pilha:
                return False
            for idx in range(len(pilha) - 1, -1, -1):
                if pilha[idx] == nome:
                    pilha.pop(idx)
                    break
    return True


def validar_paridade(
    original: str,
    traduzido: str,
    ignorar_quebras: bool = False,
    permitir_reordenacao_controles: bool = False,
    modo_colchetes: Optional[str] = None,
    ignorar_tags_controle: Optional[Iterable[str]] = None,
) -> Tuple[bool, Optional[str]]:
    """
    Verifica se a tradução preserva rigorosamente a identidade e quantidade de controles
    e quebras de linha do texto original (desacoplando posição de '\\n' e tags inline).
    """
    if original.strip() and not traduzido.strip():
        return False, "Tradução vazia para um texto original não vazio."

    tags_orig = extrair_controles(original, incluir_quebras=False, modo_colchetes=modo_colchetes)
    tags_trad = extrair_controles(traduzido, incluir_quebras=False, modo_colchetes=modo_colchetes)
    if ignorar_tags_controle:
        ignorar_set = set(ignorar_tags_controle)
        tags_orig = [t for t in tags_orig if t not in ignorar_set]
        tags_trad = [t for t in tags_trad if t not in ignorar_set]

    if permitir_reordenacao_controles:
        if Counter(tags_orig) != Counter(tags_trad) or not _ordem_fechamento_tags_valida(tags_trad):
            return False, (
                f"Divergência de tags de controle (mesmo com reordenação permitida):\n"
                f"  Esperado ({len(tags_orig)}): {tags_orig}\n"
                f"  Obtido   ({len(tags_trad)}): {tags_trad}"
            )
    else:
        if tags_orig != tags_trad:
            return False, (
                f"Divergência de tags de controle:\n"
                f"  Esperado ({len(tags_orig)}): {tags_orig}\n"
                f"  Obtido   ({len(tags_trad)}): {tags_trad}"
            )

    if not ignorar_quebras:
        quebras_orig = original.count("\n")
        quebras_trad = traduzido.count("\n")
        if quebras_orig != quebras_trad:
            ctrl_orig = extrair_controles(original, incluir_quebras=True, modo_colchetes=modo_colchetes)
            ctrl_trad = extrair_controles(traduzido, incluir_quebras=True, modo_colchetes=modo_colchetes)
            return False, (
                f"Divergência de controles/quebras ('\\n' esperado: {quebras_orig}, obtido: {quebras_trad}):\n"
                f"  Esperado ({len(ctrl_orig)}): {ctrl_orig}\n"
                f"  Obtido   ({len(ctrl_trad)}): {ctrl_trad}"
            )

    return True, None


def _contar_sem_emoticons(texto: str, caractere: str) -> int:
    return EMOTICON_REGEX.sub("", texto).count(caractere)


def _nome_variavel(token: str) -> str:
    if token.startswith("{") and token.endswith("}"):
        return token[1:-1].lower()
    return token.lower()


def _variavel_liberada(token: str, liberadas: Optional[Iterable[str]]) -> bool:
    if not liberadas:
        return False
    conj = set(liberadas)
    nome = _nome_variavel(token)
    base = re.split(r"[.:]", nome, maxsplit=1)[0]
    return nome in conj or base in conj


def normalizar_lista_variaveis(valor: Optional[Any]) -> Set[str]:
    """Aceita 'a,b', ['a','{b}'] ou None; devolve nomes normalizados sem chaves."""
    if not valor:
        return set()
    itens = valor.split(",") if isinstance(valor, str) else list(valor)
    return {str(i).strip().strip("{}").lower() for i in itens if str(i).strip()}


def normalizar_lista_tags_controle(valor: Optional[Any]) -> Set[str]:
    """Aceita 'tag1,tag2', ['tag1','tag2'] ou None; remove espaços externos e vazios."""
    if not valor:
        return set()
    itens = valor.split(",") if isinstance(valor, str) else list(valor)
    return {str(i).strip() for i in itens if str(i).strip()}


def validar_hard_gate(
    original: str,
    traduzido: str,
    ignorar_quebras: bool = False,
    permitir_colisao_variavel: bool = False,
    permitir_reordenacao_controles: bool = False,
    variaveis_liberadas: Optional[Set[str]] = None,
    modo_ui: bool = False,
    permitir_linguagem_neutra: bool = False,
    disallow_chars: str = "",
    modo_colchetes: Optional[str] = None,
    config: Optional[ValidationConfig] = None,
    ignorar_tags_controle: Optional[Iterable[str]] = None,
) -> Tuple[bool, List[str]]:
    """
    Executa todas as verificações determinísticas bloqueantes (Hard Gate):
    1. Paridade de tags de controle e quebras de linha;
    2. Pontuações órfãs pós-quebra de linha (reticências permitidas);
    3. Proibição de rubricas teatrais descritivas (*suspiro*, (risos), [suspiro], *ri*);
    4. Blindagem morfossintática de variáveis procedurais (artigos, possessivos, demonstrativos e quantificadores);
    5. Critério 10: barras/parênteses de flexão, neutro gráfico 'x'/'@' e neutro com 'e';
    6. Balanceamento de delimitadores;
    7. Restrição opcional de glifos/caracteres não suportados pela fonte da engine (disallow_chars).
    """
    if config is not None:
        modo_colchetes = config.bracket_tags
        ignorar_quebras = config.ignorar_quebras
        permitir_colisao_variavel = config.permitir_colisao_variavel
        permitir_reordenacao_controles = config.permitir_reordenacao_controles
        variaveis_liberadas = set(config.variaveis_liberadas)
        modo_ui = config.modo_ui
        permitir_linguagem_neutra = config.permitir_linguagem_neutra
        disallow_chars = config.disallow_chars
        ignorar_tags_controle = config.ignorar_tags_controle

    bundle = _obter_bundle(modo_colchetes)
    erros: List[str] = []
    original = original or ""
    traduzido = traduzido or ""

    if original.strip() and not traduzido.strip():
        erros.append("Tradução vazia para um texto original não vazio.")
        return False, erros

    # 1. Paridade de controles e quebras de linha
    ok_paridade, msg_paridade = validar_paridade(
        original,
        traduzido,
        ignorar_quebras=ignorar_quebras,
        permitir_reordenacao_controles=permitir_reordenacao_controles,
        modo_colchetes=modo_colchetes,
        ignorar_tags_controle=ignorar_tags_controle,
    )
    if not ok_paridade and msg_paridade:
        erros.append(msg_paridade)

    # 2. Pontuação órfã após \n
    if ORPHAN_PUNCTUATION_REGEX.search(traduzido):
        sugestao = sanitizar_pontuacao_orfa(traduzido)
        erros.append(
            "Pontuação órfã detectada imediatamente após quebra de linha ('\\n,' ou similar). "
            f"Sugestão: {sugestao!r}"
        )

    # 3. Rubricas teatrais proibidas (Critério 4)
    match_rubrica = FORBIDDEN_STAGE_DIRECTIONS_REGEX.search(traduzido)
    if match_rubrica and not (config and config.permitir_rubricas_acessiveis):
        erros.append(
            f"Rubrica teatral proibida pelo Critério 4 detectada: '{match_rubrica.group(0).strip()}'. "
            "Use emissão vocal natural ('Haa...', 'Uff...', 'Hehe')."
        )

    # 4. Colisão de artigo/possessivo/demonstrativo/quantificador antes de variável nominal
    if not permitir_colisao_variavel:
        texto_para_colisao = bundle.transparent_regex.sub("", traduzido)
        for match_colisao in VARIABLE_ARTICLE_COLLISION_REGEX.finditer(texto_para_colisao):
            if _variavel_liberada(match_colisao.group(2), variaveis_liberadas):
                continue
            erros.append(
                f"Risco de colisão de gênero/número antes de variável ('{match_colisao.group(0)}'). "
                "Aplique a hierarquia de blindagem de tokens (references/tecnico_tokens.md) ou, se o "
                "comportamento do token for fixo e comprovado (ex.: sempre nome próprio sem artigo), "
                f"libere-o com --allow-var-articles-for {_nome_variavel(match_colisao.group(2)).strip('%')}."
            )
            break

    # 5. Critério 10: flexão por barra/parênteses e linguagem neutra
    if not modo_ui:
        match_barra = FORBIDDEN_GENDER_SLASH_REGEX.search(traduzido)
        if match_barra:
            erros.append(
                f"Construção artificial de gênero variável detectada ('{match_barra.group(0)}'). "
                "Reescreva com construção invariável natural (Critério 10). Em UI/menus, use --ui-mode."
            )
    match_grafico = FORBIDDEN_GRAPHIC_NEUTRAL_REGEX.search(traduzido)
    if match_grafico:
        erros.append(
            f"Neutro gráfico impronunciável detectado ('{match_grafico.group(0)}'). 'x' e '@' são sempre "
            "bloqueados (Critério 10)."
        )
    if not permitir_linguagem_neutra:
        match_neutro = NEUTRAL_E_LANGUAGE_REGEX.search(traduzido)
        if match_neutro:
            erros.append(
                f"Linguagem neutra com 'e' detectada ('{match_neutro.group(0)}'). Só é permitida quando a "
                "política do projeto registrar personagem não binário canônico (characters.<id>.pronoun_policy) "
                "e a validação usar --allow-neutral-language (Critério 10)."
            )

    # 6. Delimitadores desbalanceados (apenas quando o original está balanceado)
    for abre, fecha, nome in [("“", "”", "aspas curvas"), ("«", "»", "aspas angulares"), ("(", ")", "parênteses")]:
        if _contar_sem_emoticons(original, abre) == _contar_sem_emoticons(original, fecha):
            n_abre = _contar_sem_emoticons(traduzido, abre)
            n_fecha = _contar_sem_emoticons(traduzido, fecha)
            if n_abre != n_fecha:
                erros.append(f"Desbalanceamento de {nome}: '{abre}' ({n_abre}) != '{fecha}' ({n_fecha}).")
    if original.count('"') % 2 == 0 and traduzido.count('"') % 2 != 0:
        erros.append(f"Aspas retas em número ímpar ({traduzido.count(chr(34))}).")

    # 7. Caracteres proibidos pelo atlas de glifos da fonte do jogo
    if disallow_chars:
        proibidos_presentes = sorted({ch for ch in disallow_chars if ch in traduzido and ch not in original})
        if proibidos_presentes:
            erros.append(
                f"Caractere(s) fora do perfil tipográfico/atlas da fonte: {proibidos_presentes}. "
                "Substitua por equivalentes suportados (ex.: '--' ou '-' para '—', '...' para '…')."
            )

    return len(erros) == 0, erros


def _compilar_entrada_busca(candidato: str) -> Tuple[str, bool, bool, Optional[re.Pattern]]:
    """Pré-classifica um candidato normalizado (CJK vs. latino) e compila sua regex se aplicável."""
    is_cjk = bool(_CJK_REGEX.search(candidato))
    needs_latin = (not is_cjk) and bool(_LATIN_ALNUM_REGEX.search(candidato))
    rx = None if (is_cjk or len(candidato) < 2) else _compilar_regex_termo(candidato)
    return (candidato, is_cjk, needs_latin, rx)


def _casa_entrada_compilada(
    entrada: Tuple[str, bool, bool, Optional[re.Pattern]],
    texto_alvo: str,
    has_latin: bool,
) -> bool:
    """Executa busca equivalente a casa_no_corpus sobre uma entrada pré-compilada."""
    candidato, is_cjk, needs_latin, rx = entrada
    if not candidato:
        return False
    if is_cjk:
        return candidato in texto_alvo
    if needs_latin and not has_latin:
        return False
    if rx is None:
        return False
    return rx.search(texto_alvo) is not None


def compilar_indice_terminologia(dossie_ou_glossario: Dict[str, Any]) -> Dict[str, Any]:
    """
    Pré-normaliza e compila termos e leitmotivs de um dossiê/glossário uma única vez
    para evitar recomputação por linha durante auditorias globais.
    """
    spotlight = dossie_ou_glossario.get("scene_spotlight")
    if isinstance(spotlight, dict):
        termos = spotlight.get("matched_terms") or {}
        leitmotivs = spotlight.get("matched_leitmotivs") or {}
    else:
        termos = dossie_ou_glossario.get("terms") or {}
        leitmotivs = dossie_ou_glossario.get("leitmotivs") or {}

    termos_compilados: List[Tuple[str, str, Tuple[str, ...], List[Tuple[str, bool, bool, Optional[re.Pattern]]], List[Tuple[str, bool, bool, Optional[re.Pattern]]]]] = []
    for term_key, dados in termos.items():
        if not isinstance(dados, dict):
            continue
        canon_pt = str(dados.get("canonical_pt") or dados.get("pt_br") or "").strip()
        if not canon_pt:
            continue

        fontes_orig: List[str] = []
        for k, v in dados.items():
            if k.startswith("source_") and isinstance(v, str) and v.strip():
                fontes_orig.append(normalizar_texto_busca(v.strip()))
        for raiz in (dados.get("search_roots") or []):
            if isinstance(raiz, str) and raiz.strip():
                fontes_orig.append(normalizar_texto_busca(raiz.strip()))
        if not fontes_orig:
            continue

        excluidos_norm = tuple(
            alvo
            for comp in (dados.get("exclude_compounds") or []) + (dados.get("negative_tokens") or [])
            if isinstance(comp, str) and comp.strip()
            for alvo in (normalizar_texto_busca(comp.strip()),)
            if alvo
        )

        fontes_compiladas = [_compilar_entrada_busca(f) for f in fontes_orig]

        alvos_pt = [normalizar_texto_busca(canon_pt)]
        for campo_alias in ("aliases_pt", "accepted_pt", "search_tokens"):
            for al in (dados.get(campo_alias) or []):
                if isinstance(al, str) and al.strip() and not _CJK_REGEX.search(al):
                    alvos_pt.append(normalizar_texto_busca(al.strip()))
        alvos_compilados = [_compilar_entrada_busca(a) for a in alvos_pt]

        termos_compilados.append((term_key, canon_pt, excluidos_norm, fontes_compiladas, alvos_compilados))

    _strip_punct = " \t\r\n.,!?;:…—–\"'“”‘’«»"
    leitmotivs_compilados: List[Tuple[str, str, List[Tuple[str, bool, bool, Optional[re.Pattern]]], Tuple[str, bool, bool, Optional[re.Pattern]]]] = []
    for lm_key, dados in leitmotivs.items():
        if not isinstance(dados, dict):
            continue
        canon_pt = str(dados.get("canonical_pt") or "").strip()
        if not canon_pt:
            continue

        frases_fonte: List[str] = []
        for k, v in dados.items():
            if k.startswith("phrase_") and isinstance(v, str) and v.strip():
                frases_fonte.append(normalizar_texto_busca(v.strip()).strip(_strip_punct))
        for raiz in (dados.get("search_roots") or []):
            if isinstance(raiz, str) and raiz.strip():
                frases_fonte.append(normalizar_texto_busca(raiz.strip()).strip(_strip_punct))
        frases_compiladas = [_compilar_entrada_busca(f) for f in frases_fonte if f]

        nucleo_pt = normalizar_texto_busca(canon_pt).strip(_strip_punct)
        nucleo_compilado = _compilar_entrada_busca(nucleo_pt) if nucleo_pt else ("", False, False, None)
        leitmotivs_compilados.append((lm_key, canon_pt, frases_compiladas, nucleo_compilado))

    return {
        "termos": termos_compilados,
        "leitmotivs": leitmotivs_compilados,
    }


def auditar_dossie_terminologia(
    original: str,
    traduzido: str,
    dossie_ou_glossario: Optional[Dict[str, Any]],
    modo_colchetes: Optional[str] = None,
    _indice: Optional[Dict[str, Any]] = None,
) -> List[str]:
    """
    Audita deterministicamente se termos e leitmotivs presentes no texto original
    foram traduzidos com suas formas canônicas em PT-BR segundo o dossiê/glossário.
    """
    if not dossie_ou_glossario or not isinstance(dossie_ou_glossario, dict):
        return []

    orig_limpo = normalizar_texto_busca(remover_controles_para_lint(original or "", modo_colchetes=modo_colchetes))
    trad_limpo = normalizar_texto_busca(remover_controles_para_lint(traduzido or "", modo_colchetes=modo_colchetes))
    if not orig_limpo or not trad_limpo:
        return []

    indice = _indice if _indice is not None else compilar_indice_terminologia(dossie_ou_glossario)
    orig_has_latin = bool(_LATIN_ALNUM_REGEX.search(orig_limpo))
    trad_has_latin = bool(_LATIN_ALNUM_REGEX.search(trad_limpo))

    desvios: List[str] = []

    # 1. Termos canônicos
    for term_key, canon_pt, excluidos_norm, fontes_compiladas, alvos_compilados in indice["termos"]:
        texto_alvo = orig_limpo
        has_latin = orig_has_latin
        if excluidos_norm:
            alterado = False
            for alvo in excluidos_norm:
                if alvo in texto_alvo:
                    texto_alvo = texto_alvo.replace(alvo, " ")
                    alterado = True
            if alterado:
                has_latin = bool(_LATIN_ALNUM_REGEX.search(texto_alvo))

        fonte_casada: Optional[str] = None
        for entrada in fontes_compiladas:
            if _casa_entrada_compilada(entrada, texto_alvo, has_latin):
                fonte_casada = entrada[0]
                break
        if not fonte_casada:
            continue

        if not any(_casa_entrada_compilada(alvo_ent, trad_limpo, trad_has_latin) for alvo_ent in alvos_compilados):
            desvios.append(
                f"[DOSSIÊ / TERMO] Fonte '{fonte_casada}' ('{term_key}') detectada no original, "
                f"mas o termo canônico '{canon_pt}' não consta na tradução (confira padronização ou elipse)."
            )

    # 2. Leitmotivs e frases-eco
    for lm_key, canon_pt, frases_compiladas, nucleo_compilado in indice["leitmotivs"]:
        fonte_lm: Optional[str] = None
        for entrada in frases_compiladas:
            f = entrada[0]
            if f in orig_limpo or _casa_entrada_compilada(entrada, orig_limpo, orig_has_latin):
                fonte_lm = f
                break
        if not fonte_lm:
            continue

        nucleo_pt = nucleo_compilado[0]
        if nucleo_pt and nucleo_pt not in trad_limpo and not _casa_entrada_compilada(nucleo_compilado, trad_limpo, trad_has_latin):
            desvios.append(
                f"[DOSSIÊ / LEITMOTIV] Leitmotiv '{lm_key}' detectado no original ('{fonte_lm}'), "
                f"mas a tradução diverge do cânone '{canon_pt}'."
            )

    return desvios


def extrair_politicas_dossie(dossie_ou_glossario: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Extrai políticas técnicas reutilizáveis (variáveis seguras, linguagem neutra, glifos) de um dossiê/glossário."""
    if not isinstance(dossie_ou_glossario, dict):
        return {}
    spotlight = dossie_ou_glossario.get("scene_spotlight")
    global_core = (
        spotlight.get("global_core", {})
        if isinstance(spotlight, dict)
        else dossie_ou_glossario.get("global_core", {})
    )
    policies = global_core.get("policies", {}) if isinstance(global_core, dict) else {}
    if not isinstance(policies, dict):
        return {}

    vars_seguras: Set[str] = set()
    tok_pol = policies.get("token_policies")
    if isinstance(tok_pol, dict):
        for tok, regra in tok_pol.items():
            regra_s = str(regra or "").lower()
            if any(chave in regra_s for chave in ("sem_artigo", "invariavel", "invariável", "allow", "seguro", "numeral")):
                vars_seguras.add(str(tok).strip().strip("{}").lower())

    neutro = str(policies.get("neutral_language") or "").strip().lower()
    disallow = str(policies.get("disallow_chars") or "")
    if policies.get("ascii_punctuation") is True and not disallow:
        disallow = ASCII_PUNCTUATION_FORBIDDEN

    return {
        "allow_var_articles_for": vars_seguras,
        "allow_neutral_language": neutro not in ("", "bloqueada", "blocked", "false", "nao", "não"),
        "disallow_chars": disallow,
    }


_DEMONSTRATIVOS = {
    "aquele": re.compile(r"(?:(?:n|d)?aquel[ea]s?|àquel[ea]s?|(?:n|d)?aquilo|àquilo)"),
    "esse": re.compile(r"(?:n|d)?(?:ess[ea]s?|isso)"),
    "este": re.compile(r"(?:n|d)?(?:est[ea]s?|isto)"),
}


def ecos_lexicais(texto):
    """Detecte famílias de demonstrativos próximos sem confundir 'esta' com 'está'."""
    matches = list(_PALAVRA_REGEX.finditer(texto))
    words = [m.group().casefold() for m in matches]
    alerts = []
    for family, pattern in _DEMONSTRATIVOS.items():
        hits = [(i, w) for i, w in enumerate(words, 1) if pattern.fullmatch(w)]
        for i in range(len(hits)-2):
            if hits[i+2][0]-hits[i][0] < ECHO_WINDOW_WORDS:
                excerpt = texto[matches[hits[i][0]-1].start():matches[hits[i+2][0]-1].end()]
                alerts.append({"family": family, "excerpt": excerpt, "positions": [n for n, _ in hits[i:i+3]],
                               "words": [w for _, w in hits[i:i+3]]})
                break
    return alerts


def _auditar_ecos(texto_limpo: str) -> List[str]:
    """Detecta terminações idênticas próximas (janela de ECHO_WINDOW_WORDS palavras)."""
    avisos: List[str] = []
    for echo in ecos_lexicais(texto_limpo):
        avisos.append("[Eco lexical] " + echo["excerpt"] +
                      ". Confira a intenção e o ritmo. Preserve repetições expressivas.")
    palavras = [p.lower() for p in _PALAVRA_REGEX.findall(texto_limpo)]
    for rotulo, regex_fim, minimo in ECHO_GROUPS:
        posicoes = [
            (i, p) for i, p in enumerate(palavras)
            if len(p) >= 4 and p not in ECHO_STOPWORDS and regex_fim.search(p)
        ]
        if len(posicoes) < minimo:
            continue
        for ini in range(len(posicoes) - minimo + 1):
            janela = posicoes[ini:ini + minimo]
            inicio_janela = janela[0][0]
            if janela[-1][0] - inicio_janela < ECHO_WINDOW_WORDS:
                ocorrencias = [
                    palavra for pos, palavra in posicoes
                    if inicio_janela <= pos < inicio_janela + ECHO_WINDOW_WORDS
                ]
                avisos.append(
                    f"Eco sonoro em '{rotulo}' ({len(ocorrencias)} ocorrências em até "
                    f"{ECHO_WINDOW_WORDS} palavras: {', '.join(ocorrencias)})."
                )
                break
    return avisos


def auditar_ecos_fronteira(
    traduzido_anterior: str,
    traduzido_atual: str,
    id_anterior: Any = None,
    modo_colchetes: Optional[str] = None,
) -> List[str]:
    """
    Detecta ecos sonoros que atravessam a fronteira entre duas falas contíguas
    (últimas 6 palavras da fala anterior + primeiras 6 palavras da fala atual).
    """
    avisos: List[str] = []
    limpo_ant = remover_controles_para_lint(traduzido_anterior or "", modo_colchetes=modo_colchetes)
    limpo_atu = remover_controles_para_lint(traduzido_atual or "", modo_colchetes=modo_colchetes)
    meia_janela = ECHO_WINDOW_WORDS // 2

    cauda_ant = [p.lower() for p in _PALAVRA_REGEX.findall(limpo_ant)][-meia_janela:]
    cabeca_atu = [p.lower() for p in _PALAVRA_REGEX.findall(limpo_atu)][:meia_janela]
    if not cauda_ant or not cabeca_atu:
        return avisos

    fronteira_idx = len(cauda_ant)
    palavras = cauda_ant + cabeca_atu
    rotulo_ant = f" (com ID '{id_anterior}')" if id_anterior is not None else ""

    for rotulo, regex_fim, minimo in ECHO_GROUPS:
        posicoes = [
            (i, p) for i, p in enumerate(palavras)
            if len(p) >= 4 and p not in ECHO_STOPWORDS and regex_fim.search(p)
        ]
        if len(posicoes) < minimo:
            continue
        tem_ant = any(i < fronteira_idx for i, _ in posicoes)
        tem_atu = any(i >= fronteira_idx for i, _ in posicoes)
        if not (tem_ant and tem_atu):
            continue
        ocorrencias = [p for _, p in posicoes]
        avisos.append(
            f"[Eco entre falas contíguas{rotulo_ant}] '{rotulo}' "
            f"({len(ocorrencias)} ocorrências na transição: {', '.join(ocorrencias)})."
        )
    return avisos


def auditar_estilo_editorial(
    traduzido: str,
    max_line_chars: Optional[int] = None,
    var_char_estimate: int = 8,
    modo_ui: bool = False,
    duracao_segundos: Optional[float] = None,
    max_cps: Optional[float] = None,
    modo_colchetes: Optional[str] = None,
) -> List[str]:
    """
    Executa o Soft Gate Editorial (avisos de prosódia, eufonia, regência, sociolinguística,
    decalques sintáticos, escansão por grupos de fôlego, largura visual e CPS).
    """
    avisos: List[str] = []
    texto_limpo = remover_controles_para_lint(traduzido or "", modo_colchetes=modo_colchetes)

    if not texto_limpo.strip():
        return avisos

    if modo_ui:
        match_barra = FORBIDDEN_GENDER_SLASH_REGEX.search(texto_limpo)
        if match_barra:
            avisos.append(
                f"[UI] Flexão por barra/parênteses ('{match_barra.group(0)}'): tolerada em UI, mas prefira "
                "forma invariável quando couber ('Boas-vindas!', 'Que bom ter você aqui')."
            )

    # 1. Fraturas sintáticas em quebras de linha
    for match in SYNTACTIC_FRACTURE_NEWLINE_REGEX.finditer(texto_limpo):
        avisos.append(
            f"Fratura de grupo de fôlego: partícula '{match.group(1)}' isolada no fim da linha antes de '\\n'."
        )

    # 2. Caça aos ecos em prosa (Othon Garcia — Critério 7), por proximidade
    avisos.extend(_auditar_ecos(texto_limpo))

    # 3. Decalques sintáticos, regência, sociolinguística, cacófatos e flexão parentética
    for regex, mensagem in EDITORIAL_LINT_PATTERNS:
        if regex.search(texto_limpo):
            avisos.append(mensagem)

    # 4. Largura máxima por linha visível
    if max_line_chars and max_line_chars > 0:
        texto_medicao = remover_controles_para_medicao(
            traduzido or "", var_char_estimate=var_char_estimate, modo_colchetes=modo_colchetes
        )
        linhas_limpas = texto_limpo.split("\n")
        for idx_linha, linha_med in enumerate(texto_medicao.split("\n"), 1):
            comp = len(linha_med.strip())
            if comp > max_line_chars:
                amostra = (
                    linhas_limpas[idx_linha - 1].strip()[:40]
                    if idx_linha - 1 < len(linhas_limpas)
                    else linha_med.strip()[:40]
                )
                avisos.append(
                    f"Linha {idx_linha} excede o teto visual ({comp}/{max_line_chars} chars): '{amostra}...'"
                )

    # 5. Velocidade de leitura em legendas/barks cronometrados (CPS)
    if duracao_segundos and duracao_segundos > 0 and max_cps and max_cps > 0:
        cps = calcular_cps_linha(
            traduzido or "",
            duracao_segundos=duracao_segundos,
            var_char_estimate=var_char_estimate,
            modo_colchetes=modo_colchetes,
        )
        if cps is not None and cps > max_cps:
            avisos.append(
                f"[CPS] Velocidade de leitura elevada ({cps:.1f} CPS > limite {max_cps:.1f} CPS em {duracao_segundos:.2f}s). "
                "Preserve o texto integral. Confira a duração no jogo após a tradução e discuta qualquer corte com o usuário."
            )

    return avisos


# ============================================================================
# 5. CARREGAMENTO DE DADOS (JSON, SQLITE INDEXADO OU AMBOS) E CLI
# ============================================================================

def carregar_linhas_sqlite(db_path: str, table: str, read_only: bool = True) -> List[Dict[str, Any]]:
    """Carrega linhas de uma tabela como dicionários (identificador validado)."""
    validar_identificador_sql(table, "Tabela")
    conn = abrir_sqlite_somente_leitura(db_path) if read_only else sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        cur = conn.execute(f"SELECT * FROM {table}")
        return [dict(r) for r in cur.fetchall()]
    finally:
        conn.close()


def carregar_linhas_por_ids_sqlite(
    db_path: str,
    table: str,
    id_col: str,
    ids: Iterable[Any],
    chunk_size: int = 500,
) -> Dict[str, Dict[str, Any]]:
    """
    Carrega apenas os registros solicitados via índice SQLite ('WHERE id IN (...)'),
    evitando varredura integral O(N) em catálogos grandes.
    """
    validar_identificador_sql(table, "Tabela")
    validar_identificador_sql(id_col, "Coluna de ID")

    lista_ids: List[Any] = []
    for valor in ids:
        if valor is None:
            continue
        lista_ids.append(valor)
        texto = str(valor).strip()
        if re.fullmatch(r"-?\d+", texto):
            num = int(texto)
            if num != valor:
                lista_ids.append(num)
        elif isinstance(valor, int):
            lista_ids.append(str(valor))

    vistos: List[Any] = list(dict.fromkeys(lista_ids))
    if not vistos:
        return {}

    resultado: Dict[str, Dict[str, Any]] = {}
    conn = abrir_sqlite_somente_leitura(db_path)
    try:
        for i in range(0, len(vistos), chunk_size):
            fatia = vistos[i:i + chunk_size]
            marcadores = ", ".join("?" for _ in fatia)
            sql = f"SELECT * FROM {table} WHERE {id_col} IN ({marcadores})"
            for row in conn.execute(sql, fatia).fetchall():
                d = dict(row)
                key = str(d[id_col])
                if key in resultado:
                    raise ValueError(f"ID ambíguo {key!r}. Use uma chave estrutural em curadoria.py.")
                resultado[key] = d
    finally:
        conn.close()
    return resultado


def carregar_itens_sqlite(
    db_path: str,
    table: str,
    id_col: str,
    original_col: str,
    traducao_col: str,
    where_clause: Optional[str] = None,
    scene_col: Optional[str] = None,
    scene_id: Optional[str] = None,
    start_id: Optional[Any] = None,
    end_id: Optional[Any] = None,
) -> List[Dict[str, Any]]:
    """Carrega registros do banco SQLite em modo somente leitura com filtro e ordenação naturais."""
    for nome, rotulo in (
        (table, "Tabela"),
        (id_col, "Coluna de ID"),
        (original_col, "Coluna original"),
        (traducao_col, "Coluna de tradução"),
    ):
        validar_identificador_sql(nome, rotulo)
    if scene_col:
        validar_identificador_sql(scene_col, "Coluna de cena")

    conn = abrir_sqlite_somente_leitura(db_path)
    try:
        sql = f"SELECT * FROM {table}"
        params: List[Any] = []
        condicoes = []
        if scene_col and scene_id:
            condicoes.append(f"{scene_col} = ?")
            params.append(scene_id)
        # Empurra intervalo numérico simples ao índice SQL antes do refinamento natural em Python
        if start_id is not None and re.fullmatch(r"-?\d+", str(start_id).strip()):
            if end_id is not None and re.fullmatch(r"-?\d+", str(end_id).strip()):
                condicoes.append(f"CAST({id_col} AS INTEGER) BETWEEN ? AND ?")
                params.extend([int(str(start_id).strip()), int(str(end_id).strip())])
        if where_clause:
            condicoes.append(f"({where_clause})")
        if condicoes:
            sql += " WHERE " + " AND ".join(condicoes)
        rows = [dict(r) for r in conn.execute(sql, params).fetchall()]
    finally:
        conn.close()

    rows = [r for r in rows if id_no_intervalo(r.get(id_col), start_id, end_id)]
    rows.sort(key=lambda r: chave_id_natural(r.get(id_col)))
    return [
        {"id": r.get(id_col), "orig": r.get(original_col) or "", "trad": r.get(traducao_col) or "", "row": r}
        for r in rows
    ]


def _extrair_registros_brutos_json(dados: Any) -> List[Dict[str, Any]]:
    if isinstance(dados, list):
        return dados
    if isinstance(dados, dict):
        return dados.get("decisions") or dados.get("entries") or dados.get("block_entries") or []
    return []


def carregar_itens_json(
    json_path: str,
    original_key: Optional[str],
    traducao_key: Optional[str],
    db_lookup: Optional[Dict[str, Dict[str, Any]]] = None,
    original_col: str = "original",
    traducao_col: str = "approved_text",
) -> Tuple[List[Dict[str, Any]], List[str]]:
    """
    Carrega itens de JSON (lote, sub-lote de decisões ou dossiê de cena).
    Detecta chaves automaticamente; com db_lookup, busca o original e metadados no banco.
    """
    with open(json_path, "r", encoding="utf-8") as f:
        dados = json.load(f)
    brutos = _extrair_registros_brutos_json(dados)

    chaves_orig = (original_key,) if original_key else CHAVES_ORIGINAL_JSON
    chaves_trad = (traducao_key,) if traducao_key else CHAVES_TRADUCAO_JSON

    itens: List[Dict[str, Any]] = []
    erros_carga: List[str] = []
    for idx, item in enumerate(brutos, 1):
        item_id = item.get("id", idx)
        linha_db = db_lookup.get(str(item_id)) if db_lookup is not None else None

        orig = (primeiro_texto(linha_db, (original_col,)) if linha_db is not None
                else primeiro_texto(item, chaves_orig))

        trad = primeiro_texto(item, chaves_trad)
        acao = str(item.get("action", "")).lower()
        if trad is None and linha_db is not None and acao in ("validated", "approved", "mantida", "approved_validated"):
            trad = primeiro_texto(linha_db, (traducao_col,) + COLUNAS_FALLBACK_TRADUCAO)

        if db_lookup is not None and linha_db is None:
            erros_carga.append(f"ID '{item_id}': não encontrado no banco informado.")
        if orig is None:
            erros_carga.append(
                f"ID '{item_id}': texto original ausente (informe --original-key ou --db para conferir paridade)."
            )
        if trad is None:
            erros_carga.append(f"ID '{item_id}': texto traduzido/aprovado ausente (informe --traducao-key).")

        row_combinada = {**(linha_db or {}), **item}
        itens.append({"id": item_id, "orig": orig or "", "trad": trad or "", "row": row_combinada})
    return itens, erros_carga


STATUS_VALIDADO = {"approved_validated", "validated", "approved", "mantida"}
STATUS_TRADUCAO_DIRETA = {
    "approved_direct",
    "translated",
    "traduzida",
    "direct",
    "curated",
    "approved_rewritten",
    "rewritten",
    "reescrita",
}
STATUS_CARIMBADOS = STATUS_VALIDADO | STATUS_TRADUCAO_DIRETA | {
    "pendente_verificacao_ingame",
    "pending_ingame",
    "approved_lqa",
}
EXPANSAO_MIN_CHARS_REF = 12


def _extrair_duracao_segundos(row: Dict[str, Any], duration_col: Optional[str], duration_unit: str = "auto") -> Optional[float]:
    if not duration_col or not isinstance(row, dict):
        return None
    bruto = row.get(duration_col)
    if bruto in (None, ""):
        return None
    try:
        val = float(bruto)
    except (TypeError, ValueError):
        return None
    if val <= 0:
        return None
    unidade = duration_unit
    if unidade == "auto":
        unidade = "ms" if duration_col.lower().endswith("_ms") or val > 120.0 else "s"
    return val / 1000.0 if unidade == "ms" else val


def calcular_metricas_processo(
    itens: List[Dict[str, Any]],
    status_col: str = "curation_status",
    max_validated_rate: Optional[float] = 0.6,
    sample_validated: int = 0,
    seed: str = "",
    expansion_ref_col: Optional[str] = None,
    expansion_alert: float = 1.6,
    draft_col: Optional[str] = "draft_text",
) -> Tuple[Dict[str, Any], List[str]]:
    """
    Métricas de processo anti-viés e anti-Goodhart:
    - contagem de linhas carimbadas vs. não carimbadas (unstamped_ids);
    - taxa de linhas 'validated' global e por metade do bloco (alerta de Context Rot no fim do bloco);
    - taxa média de edição real em linhas 'rewritten' quando há coluna de rascunho;
    - amostra reprodutível de linhas validadas para releitura do Orquestrador;
    - razão de expansão len(PT)/len(referência), mediana, p90 e outliers.
    """
    metricas: Dict[str, Any] = {}
    alertas: List[str] = []

    status_por_id = []
    for it in itens:
        row = it.get("row") or {}
        st = row.get(status_col) or row.get("action") or ""
        status_por_id.append((it["id"], str(st).strip().lower()))

    carimbados = [(i, s) for i, s in status_por_id if s in STATUS_CARIMBADOS]
    nao_carimbados = [i for i, s in status_por_id if s not in STATUS_CARIMBADOS]
    validados = [i for i, s in carimbados if s in STATUS_VALIDADO]

    metricas["total_items"] = len(itens)
    metricas["stamped_count"] = len(carimbados)
    metricas["unstamped_count"] = len(nao_carimbados)
    if nao_carimbados:
        metricas["unstamped_ids"] = nao_carimbados[:50]
        if carimbados:
            alertas.append(
                f"[ALERTA DE COBERTURA] {len(nao_carimbados)}/{len(itens)} linha(s) do escopo estão SEM carimbo "
                f"editorial (ex.: {nao_carimbados[:10]}). Use --require-full-stamp no fechamento do bloco."
            )

    if carimbados:
        taxa = len(validados) / len(carimbados)
        metricas["validated_rate"] = round(taxa, 3)
        if max_validated_rate is not None and taxa > max_validated_rate:
            alertas.append(
                f"[ALERTA DE PROCESSO] {taxa:.0%} das linhas carimbadas foram mantidas sem alteração "
                f"(limite configurado: {max_validated_rate:.0%}). Pode ser uma base excelente ou aprovação "
                "mecânica: o Orquestrador deve reler a amostra abaixo antes de aceitar o bloco."
            )

        # Monitor posicional intra-bloco (Context Rot / fadiga nos sub-lotes finais)
        if len(carimbados) >= 20:
            meio = len(carimbados) // 2
            metade_1 = carimbados[:meio]
            metade_2 = carimbados[meio:]
            taxa_1 = sum(1 for _, s in metade_1 if s in STATUS_VALIDADO) / len(metade_1)
            taxa_2 = sum(1 for _, s in metade_2 if s in STATUS_VALIDADO) / len(metade_2)
            metricas["validated_rate_first_half"] = round(taxa_1, 3)
            metricas["validated_rate_second_half"] = round(taxa_2, 3)
            if (taxa_2 - taxa_1) >= 0.25 and taxa_2 > 0.55:
                alertas.append(
                    f"[FADIGA DE FIM DE BLOCO / CONTEXT ROT] Taxa 'validated' subiu de {taxa_1:.0%} (1ª metade) "
                    f"para {taxa_2:.0%} (2ª metade). Audite com rigor os sub-lotes finais da cena."
                )

    # Monitor de Context Rot na Tradução Direta (sem draft_text): compressão anômala na 2ª metade
    if len(itens) >= 16:
        meio_it = len(itens) // 2
        razoes_m1: List[float] = []
        razoes_m2: List[float] = []
        for idx_it, it in enumerate(itens):
            orig_l = remover_controles_para_lint(it.get("orig") or "").strip()
            trad_l = remover_controles_para_lint(it.get("trad") or "").strip()
            if len(orig_l) < 4 or not trad_l:
                continue
            r_len = len(trad_l) / len(orig_l)
            if idx_it < meio_it:
                razoes_m1.append(r_len)
            else:
                razoes_m2.append(r_len)
        if len(razoes_m1) >= 5 and len(razoes_m2) >= 5:
            med_1 = round(statistics.median(razoes_m1), 3)
            med_2 = round(statistics.median(razoes_m2), 3)
            metricas["length_ratio_first_half"] = med_1
            metricas["length_ratio_second_half"] = med_2
            if med_1 > 0.5 and med_2 <= round(med_1 * 0.72, 3):
                alertas.append(
                    f"[FADIGA DE FIM DE BLOCO / CONTEXT ROT — COMPRESSÃO ANÔMALA] A razão mediana "
                    f"len(PT-BR)/len(Fonte) caiu de {med_1:.2f}x (1ª metade) para {med_2:.2f}x (2ª metade). "
                    "Indício de tradução telegráfica ou perda de subtexto nos sub-lotes finais."
                )

    # Distância de edição real nas linhas marcadas como reescritas (quando há rascunho base)
    if draft_col:
        taxas_edicao: List[float] = []
        edicoes_cosmeticas: List[Any] = []
        for it in itens:
            row = it.get("row") or {}
            st = str(row.get(status_col) or row.get("action") or "").strip().lower()
            if st not in ("approved_rewritten", "rewritten", "reescrita"):
                continue
            rascunho = row.get(draft_col)
            if isinstance(rascunho, str) and rascunho.strip():
                te = calcular_taxa_edicao(rascunho, it.get("trad") or "")
                taxas_edicao.append(te)
                if te < 0.05:
                    edicoes_cosmeticas.append(it["id"])
        if taxas_edicao:
            metricas["rewritten_median_edit_ratio"] = round(statistics.median(taxas_edicao), 3)
            if edicoes_cosmeticas:
                metricas["cosmetic_rewrites_ids"] = edicoes_cosmeticas[:20]
                alertas.append(
                    f"[ANTI-GOODHART] {len(edicoes_cosmeticas)} linha(s) marcada(s) como 'rewritten' têm alteração "
                    f"inferior a 5% sobre '{draft_col}' (IDs: {edicoes_cosmeticas[:10]})."
                )

    if sample_validated and validados:
        rng = random.Random(f"curadoria::{seed}")
        amostra = rng.sample(validados, min(sample_validated, len(validados)))
        amostra.sort(key=chave_id_natural)
        metricas["validated_sample_ids"] = amostra
        alertas.append(f"[AMOSTRA PARA RELEITURA] IDs validados sorteados: {amostra}")

    if expansion_ref_col:
        razoes: List[Tuple[Any, float]] = []
        for it in itens:
            ref = (it.get("row") or {}).get(expansion_ref_col)
            if not isinstance(ref, str):
                continue
            ref_limpo = remover_controles_para_lint(ref).strip()
            trad_limpo = remover_controles_para_lint(it.get("trad") or "").strip()
            if len(ref_limpo) < EXPANSAO_MIN_CHARS_REF or not trad_limpo:
                continue
            razoes.append((it["id"], len(trad_limpo) / len(ref_limpo)))
        if razoes:
            valores = sorted(r for _, r in razoes)
            p90 = valores[min(len(valores) - 1, int(round(0.9 * (len(valores) - 1))))]
            metricas["expansion_vs_ref"] = {
                "ref_col": expansion_ref_col,
                "n": len(valores),
                "median": round(statistics.median(valores), 3),
                "p90": round(p90, 3),
            }
            outliers = [(i, r) for i, r in razoes if r > expansion_alert]
            metricas["expansion_vs_ref"]["outliers"] = [{"id": i, "ratio": round(r, 2)} for i, r in outliers]
            for i, r in outliers[:20]:
                alertas.append(
                    f"[EXPANSÃO] ID '{i}': PT-BR com {r:.2f}x o tamanho de '{expansion_ref_col}' "
                    f"(> {expansion_alert}). Confira enobrecimento/explicitação (Princípio P0) e layout."
                )
            if len(outliers) > 20:
                alertas.append(f"[EXPANSÃO] ... e mais {len(outliers) - 20} outliers (veja --report-json).")
    return metricas, alertas


def main():
    configurar_saida_utf8()
    parser = argparse.ArgumentParser(
        description=f"Validador Determinístico Hard Gate + Soft Gate Editorial (v{VERSION})"
    )
    # Fontes de dados
    parser.add_argument("--json", help="Arquivo JSON de lote, sub-lote de decisões ou dossiê para validar")
    parser.add_argument("--original-key", default=None, help="Chave do texto original no JSON (padrão: detecção automática)")
    parser.add_argument("--traducao-key", default=None, help="Chave do texto traduzido no JSON (padrão: detecção automática, approved_text primeiro)")

    parser.add_argument("--db", help="Banco SQLite do projeto (sozinho: valida o banco; com --json: fornece os originais)")
    parser.add_argument("--table", default="entries", help="Tabela do SQLite (padrão: entries)")
    parser.add_argument("--id-col", default="id", help="Coluna de ID no SQLite (padrão: id)")
    parser.add_argument("--original-col", default="original", help="Coluna do texto original no SQLite")
    parser.add_argument("--traducao-col", default="approved_text", help="Coluna da tradução revisada no SQLite")
    parser.add_argument("--scene-col", help="Coluna identificadora de cena/bloco no SQLite")
    parser.add_argument("--scene-id", help="Valor do ID da cena/bloco a validar")
    parser.add_argument("--start-id", help="ID inicial do intervalo (comparação natural)")
    parser.add_argument("--end-id", help="ID final do intervalo (comparação natural)")
    parser.add_argument("--where", help="Cláusula SQL WHERE adicional para filtragem (conexão somente leitura)")

    # Dossiê / Glossário e políticas de validação
    parser.add_argument("--dossier", "--glossary", dest="dossier", default=None,
                        help="Dossiê ativo (dossie_cena_ativa.json) ou Glossário Mestre para validar termos/leitmotivs e políticas")
    parser.add_argument("--strict-terms", action="store_true",
                        help="Promove desvios de mandatory_terms / mandatory_leitmotivs do dossiê a erro bloqueante no Hard Gate")
    parser.add_argument("--lint", action="store_true",
                        help="Ativa o Soft Gate Editorial (ecos, fraturas de \\n, decalques, regência, sociolinguística, CPS e dossiê)")
    parser.add_argument("--max-line-chars", type=int, default=None,
                        help="Teto opcional de caracteres visíveis por linha para alerta de layout")
    parser.add_argument("--var-char-estimate", type=int, default=8,
                        help="Largura estimada de variáveis nominais ({player_name}, %%s) em --max-line-chars/CPS (padrão: 8)")
    parser.add_argument("--duration-col", default=None,
                        help="Coluna de duração do áudio (ex.: duration_ms ou duration_sec) para cálculo real de CPS")
    parser.add_argument("--duration-unit", choices=("auto", "ms", "s"), default="auto",
                        help="Unidade de --duration-col ('ms', 's' ou 'auto'; padrão: auto)")
    parser.add_argument("--max-cps", type=float, default=17.0,
                        help="Teto de CPS quando --duration-col estiver ativo (padrão: 17.0 adulto; use 14.0 combate / 13.0 infantil)")
    parser.add_argument("--ignore-newlines", action="store_true",
                        help="Valida tags de controle mas ignora a contagem de \\n (engines com word-wrap dinâmico)")
    parser.add_argument("--allow-var-articles", action="store_true",
                        help="Não bloqueia determinantes antes de variáveis quando o jogo possuir gênero fixo comprovado")
    parser.add_argument("--allow-control-reorder", action="store_true",
                        help="Permite inverter a ordem de variáveis distintas (transição SOV -> SVO), validando multiconjunto")
    parser.add_argument("--allow-var-articles-for", default=None,
                        help="Libera artigo/preposição só antes destes tokens, separados por vírgula (ex.: recipient,hour)")
    parser.add_argument("--ui-mode", action="store_true",
                        help="Escopo UI/menus: flexão por barra/parênteses vira aviso em vez de erro (Critério 10)")
    parser.add_argument("--allow-neutral-language", action="store_true",
                        help="Permite linguagem neutra com 'e' (elu, todes) quando a política do projeto exigir")
    parser.add_argument("--bracket-tags", choices=("all", "heuristic"), default="all",
                        help="'all' (padrão): todo [palavra] é controle; 'heuristic': só [0012], [NAME], [A], [x_y]")
    parser.add_argument("--ignore-control-tags", default=None,
                        help="Tags de controle separadas por vírgula a ignorar na paridade do Hard Gate (ex.: [XENO:line])")
    parser.add_argument("--disallow-chars", default="",
                        help="Caracteres proibidos pelo atlas da fonte do jogo (bloqueados no Hard Gate se ausentes no original)")
    parser.add_argument("--ascii-punctuation", action="store_true",
                        help="Atalho para motores retro: bloqueia travessão (—), reticências unicode (…) e aspas curvas (“”«»)")

    # Métricas de processo e fechamento
    parser.add_argument("--status-col", default="curation_status", help="Coluna de status editorial (métricas)")
    parser.add_argument("--draft-col", default="draft_text", help="Coluna de rascunho base para medir distância de edição")
    parser.add_argument("--require-full-stamp", action="store_true",
                        help="Reprova (exit 1) se qualquer linha do bloco estiver sem status carimbado no banco")
    parser.add_argument("--max-validated-rate", type=float, default=0.6,
                        help="Alerta se a fração de linhas 'validated' exceder este valor (padrão: 0.6; 0 desativa)")
    parser.add_argument("--sample-validated", type=int, default=0,
                        help="Sorteia N linhas 'validated' (semente = cena) para releitura do Orquestrador")
    parser.add_argument("--expansion-ref-col", default=None,
                        help="Coluna de referência para razão de expansão (ex.: text_en)")
    parser.add_argument("--expansion-alert", type=float, default=1.6,
                        help="Razão len(PT)/len(ref) acima da qual a linha é listada (padrão: 1.6)")
    parser.add_argument("--report-json", help="Salva o relatório detalhado de erros e avisos em um arquivo JSON")

    args = parser.parse_args()

    try:
        configurar_tags_colchete(args.bracket_tags)
    except ValueError as exc:
        print(f"[ERRO] {exc}")
        sys.exit(2)

    if not args.json and not args.db:
        print("Execute com --json <arquivo.json>, --db <banco.sqlite> ou ambos para validar.")
        sys.exit(2)
    if args.scene_id and not args.scene_col and not args.json:
        print("[ERRO] --scene-id exige --scene-col (sem ela o filtro seria ignorado e a tabela inteira validada).")
        sys.exit(2)

    dossie_dados: Optional[Dict[str, Any]] = None
    if args.dossier:
        try:
            with open(args.dossier, "r", encoding="utf-8") as df:
                dossie_dados = json.load(df)
        except (OSError, json.JSONDecodeError) as exc:
            print(f"[ERRO DE CARGA] Não foi possível ler --dossier '{args.dossier}': {exc}")
            sys.exit(2)

    pol_dossie = extrair_politicas_dossie(dossie_dados)
    variaveis_liberadas = normalizar_lista_variaveis(args.allow_var_articles_for) | pol_dossie.get("allow_var_articles_for", set())
    permitir_neutro = bool(args.allow_neutral_language or pol_dossie.get("allow_neutral_language"))
    disallow_chars = args.disallow_chars or (ASCII_PUNCTUATION_FORBIDDEN if args.ascii_punctuation else "") or pol_dossie.get("disallow_chars", "")

    erros_carga: List[str] = []
    try:
        if args.json:
            db_lookup = None
            if args.db:
                with open(args.json, "r", encoding="utf-8") as jf:
                    brutos_preview = _extrair_registros_brutos_json(json.load(jf))
                ids_necessarios = [it.get("id", idx) for idx, it in enumerate(brutos_preview, 1)]
                db_lookup = carregar_linhas_por_ids_sqlite(args.db, args.table, args.id_col, ids_necessarios)
            itens, erros_carga = carregar_itens_json(
                args.json, args.original_key, args.traducao_key, db_lookup,
                original_col=args.original_col, traducao_col=args.traducao_col,
            )
        else:
            itens = carregar_itens_sqlite(
                db_path=args.db, table=args.table, id_col=args.id_col,
                original_col=args.original_col, traducao_col=args.traducao_col,
                where_clause=args.where, scene_col=args.scene_col, scene_id=args.scene_id,
                start_id=args.start_id, end_id=args.end_id,
            )
    except (ValueError, sqlite3.Error, OSError, json.JSONDecodeError) as exc:
        print(f"[ERRO DE CARGA] {exc}")
        sys.exit(2)

    for e in erros_carga:
        print(f"[ERRO DE CARGA] {e}")

    if not itens:
        print("[ERRO] Nenhum item encontrado para validar (confira filtros e chaves).")
        sys.exit(1)

    total_erros_hard = 0
    total_avisos_soft = 0
    relatorio_detalhado: List[Dict[str, Any]] = []

    cfg = ValidationConfig(
        bracket_tags=args.bracket_tags,
        ignorar_quebras=args.ignore_newlines,
        permitir_colisao_variavel=args.allow_var_articles,
        permitir_reordenacao_controles=args.allow_control_reorder,
        variaveis_liberadas=tuple(sorted(variaveis_liberadas)),
        modo_ui=args.ui_mode,
        permitir_linguagem_neutra=permitir_neutro,
        disallow_chars=disallow_chars,
        ignorar_tags_controle=tuple(sorted(normalizar_lista_tags_controle(args.ignore_control_tags))),
    )

    for idx_item, item in enumerate(itens):
        item_id, orig, trad = item["id"], item["orig"], item["trad"]
        row = item.get("row") or {}

        ok_hard, erros_hard = validar_hard_gate(orig, trad, config=cfg)

        desvios_dossie = (
            auditar_dossie_terminologia(orig, trad, dossie_dados, modo_colchetes=args.bracket_tags)
            if dossie_dados and (args.lint or args.strict_terms)
            else []
        )
        if args.strict_terms and desvios_dossie:
            erros_hard = list(erros_hard) + desvios_dossie
            ok_hard = False

        duracao_s = _extrair_duracao_segundos(row, args.duration_col, args.duration_unit)
        avisos_soft = (
            auditar_estilo_editorial(
                trad,
                max_line_chars=args.max_line_chars,
                var_char_estimate=args.var_char_estimate,
                modo_ui=args.ui_mode,
                duracao_segundos=duracao_s,
                max_cps=args.max_cps if duracao_s else None,
                modo_colchetes=args.bracket_tags,
            )
            if args.lint
            else []
        )
        if args.lint and not args.strict_terms and desvios_dossie:
            avisos_soft.extend(desvios_dossie)

        if args.lint and idx_item > 0:
            item_ant = itens[idx_item - 1]
            avisos_soft.extend(
                auditar_ecos_fronteira(
                    item_ant["trad"], trad, id_anterior=item_ant["id"], modo_colchetes=args.bracket_tags
                )
            )

        if not ok_hard:
            total_erros_hard += 1
            for e in erros_hard:
                print(f"[HARD GATE ERRO] ID '{item_id}': {e}")

        if avisos_soft:
            total_avisos_soft += len(avisos_soft)
            for a in avisos_soft:
                print(f"[SOFT GATE LINT] ID '{item_id}': {a}")

        if not ok_hard or avisos_soft:
            relatorio_detalhado.append(
                {"id": item_id, "hard_gate_errors": erros_hard, "soft_gate_warnings": avisos_soft}
            )

    metricas, alertas_processo = calcular_metricas_processo(
        itens,
        status_col=args.status_col,
        max_validated_rate=args.max_validated_rate if args.max_validated_rate and args.max_validated_rate > 0 else None,
        sample_validated=args.sample_validated,
        seed=str(args.scene_id or args.start_id or args.json or ""),
        expansion_ref_col=args.expansion_ref_col,
        expansion_alert=args.expansion_alert,
        draft_col=args.draft_col,
    )
    for alerta in alertas_processo:
        print(alerta)
    if "expansion_vs_ref" in metricas:
        exp = metricas["expansion_vs_ref"]
        print(f"[MÉTRICA] Expansão vs. '{exp['ref_col']}': mediana {exp['median']}x, p90 {exp['p90']}x (n={exp['n']}).")
    if "validated_rate" in metricas:
        print(f"[MÉTRICA] Taxa de 'validated': {metricas['validated_rate']:.0%} de {metricas['stamped_count']} linhas carimbadas.")

    falha_cobertura = bool(args.require_full_stamp and metricas.get("unstamped_count", 0) > 0)
    if falha_cobertura:
        print(
            f"[HARD GATE COBERTURA] --require-full-stamp reprovou o bloco: "
            f"{metricas['unstamped_count']} linha(s) sem carimbo em '{args.status_col}' "
            f"(IDs: {metricas.get('unstamped_ids', [])[:15]})."
        )

    if args.report_json:
        with open(args.report_json, "w", encoding="utf-8") as rf:
            json.dump(
                {
                    "validator_version": VERSION,
                    "total_analyzed": len(itens),
                    "load_errors": erros_carga,
                    "hard_gate_failed_items": total_erros_hard,
                    "unstamped_failed": falha_cobertura,
                    "soft_gate_warnings_count": total_avisos_soft,
                    "process_metrics": metricas,
                    "issues": relatorio_detalhado,
                },
                rf,
                ensure_ascii=False,
                indent=2,
            )

    resumo_lint = f" ({total_avisos_soft} avisos estilísticos do Soft Gate)" if args.lint else ""
    if total_erros_hard == 0 and not erros_carga and not falha_cobertura:
        print(f"Validação concluída: {len(itens)} itens analisados, 0 erros encontrados!{resumo_lint}")
    else:
        print(
            f"Validação REPROVADA: {total_erros_hard} itens reprovados no Hard Gate, "
            f"{len(erros_carga)} erros de carga"
            + (f" e {metricas['unstamped_count']} sem carimbo" if falha_cobertura else "")
            + f" em {len(itens)} itens{resumo_lint}."
        )
        sys.exit(1)


if __name__ == "__main__":
    main()
