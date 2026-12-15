"""Indicadores editoriais em ordem de cena. Os alertas exigem leitura, sem aprovação automática."""
from statistics import median

from catalogo import digest, pack
from validador_editorial import (auditar_ecos_fronteira, calcular_cps_linha, calcular_taxa_edicao,
                                 remover_controles_para_lint)


def indicators(cat, rows, decisions, *, context=None, originals=None):
    """Use apenas decisões vigentes. Não una falas separadas por lacunas ou ramos."""
    rules = cat.profile.get("validation", {})
    mode = rules.get("bracket_tags", "all")
    previous = None
    lengths, expansions, kept, rates, speeds, echoes, alerts = [], [], [], [], [], [], []
    edits = []
    for row in rows:
        key = cat.ref(row)
        ref = pack(key)
        active = ref in decisions
        item = decisions.get(ref) or (context or {}).get(ref)
        if not item or not item["text"]:
            previous = None
            continue
        text = item["text"]
        if previous and (active or previous[2]):
            warnings = auditar_ecos_fronteira(previous[1], text, previous[0], mode)
            if warnings:
                echoes.append({"from":previous[0], "to":key, "warnings":warnings})
        previous = None if cat.value(row, "links") not in (None, "", "[]") else (key, text, active)
        if not active:
            continue
        old = (originals or {}).get(ref)
        if item["status"] == "proposed" and old and old.strip():
            edits.append((key, calcular_taxa_edicao(old, text)))
        unchanged = item["status"] == "kept"
        rates.append(unchanged)
        if unchanged:
            kept.append(key)
        target = len(remover_controles_para_lint(text, mode).strip())
        primary = len(remover_controles_para_lint(cat.value(row, "primary") or "", mode).strip())
        runtime = len(remover_controles_para_lint(cat.value(row, "runtime") or "", mode).strip())
        lengths.append(target / primary if primary >= 4 and target else None)
        if runtime >= 12 and target:
            expansions.append((key, target / runtime))
        duration = cat.value(row, "duration")
        if duration is not None and rules.get("duration_unit") in ("ms", "s"):
            seconds = float(duration) / (1000 if rules["duration_unit"] == "ms" else 1)
            cps = calcular_cps_linha(text, seconds, modo_colchetes=mode)
            if cps is not None:
                speeds.append((key, cps))
    n = len(rates)
    result = {"evaluated":n, "warnings":alerts, "echoes":echoes,
              "kept_sample_ids":sorted(kept, key=digest)[:5],
              "kept_rate":round(sum(rates)/n, 3) if n else None,
              "cps_measured":len(speeds), "max_cps_observed":max((v for _,v in speeds), default=None),
              "cps_above_limit":[{"id":k,"cps":v} for k,v in speeds
                                 if rules.get("max_cps") is not None and v > rules["max_cps"]]}
    if n and sum(rates)/n > 0.60:
        alerts.append("Mais de 60% dos textos foram mantidos. Releia a amostra.")
    if edits:
        result["median_edit_ratio"] = round(median(r for _,r in edits),3)
        result["small_edit_ids"] = [k for k,r in edits if r < 0.05]
        if result["small_edit_ids"]:
            alerts.append("Mudança inferior a 5% em propostas de revisão. Confira o efeito de cada edição.")
    mid = n // 2
    if n >= 20:
        start, end = sum(rates[:mid])/mid, sum(rates[mid:])/(n-mid)
        result["kept_rate_halves"] = [round(start,3), round(end,3)]
        if end >= start + 0.25 and end > 0.55:
            alerts.append("A taxa de textos mantidos aumentou no fim. Confira a segunda metade.")
    if n >= 16:
        halves = [[v for v in half if v is not None] for half in (lengths[:mid], lengths[mid:])]
        if all(len(h) >= 5 for h in halves):
            start, end = (round(median(h),3) for h in halves)
            result["length_ratio_halves"] = [start, end]
            if start > 0.5 and end <= round(start * 0.72,3):
                alerts.append("Compressão na segunda metade. Confira omissões e perda de ritmo.")
    if expansions:
        values = sorted(v for _,v in expansions)
        outliers = [{"id":key, "ratio":round(v,2)} for key,v in expansions if v > 1.6]
        result["expansion_vs_runtime"] = {"n":len(values), "median":round(median(values),3),
            "p90":round(values[round(0.9*(len(values)-1))],3), "outliers":outliers}
        if outliers:
            alerts.append("Expansão acima de 1,6 vez a referência técnica. Confira sentido e espaço.")
    return result
