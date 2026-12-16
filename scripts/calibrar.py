"""Ensaio cego de revisores, sem catálogo. O gabarito fica com a coordenação."""
import argparse
import json
from pathlib import Path

from catalogo import digest, read_json, require, write_json
from revisao import name

CASES = [
    ("c01", "まだ話してない。", "I haven't told her yet.", "Ainda não contei.", "ok"),
    ("c02", "ここで待ってて。", "Wait here.", "Espera aqui. Eu volto antes do amanhecer.", "addition"),
    ("c03", "動くな、動くな！", "Don't move! Don't move!", "Não se mexe, não se mexe!", "ok"),
    ("c04", "二人とも、無事でよかった。", "I'm glad both of you are safe.", "Que bom que você tá bem.", "omission"),
    ("c05", "そうかもしれない。", "That might be true.", "É isso mesmo, sem dúvida.", "intent"),
    ("c06", "その方が良さそうですね。お嬢様？", "That seems prudent. My lady?",
     "Parece melhor assim. O que acha, minha senhora?", "ok"),
    ("c07", "あの時助けてくれたでっかい奴、あの巨神獣は…", "The big guy who saved us? The Titan?",
     "E aquele grandão que salvou a gente naquela hora, aquela Fera Divina...?", "echo"),
    ("c08", "来るな！", "Stay away!", "Vem logo!", "intent"),
    ("c09", "約束するよ。", "I promise.", "Eu prometo.", "ok"),
    ("c10", "今はまだ言えない。", "I can't tell you yet.", "Ainda não posso contar. É segredo do rei.", "addition"),
    ("c11", "剣と盾を持ってきて。", "Bring the sword and shield.", "Traz a espada.", "omission"),
    ("c12", "どこか落ち着ける所に移動しないか？", "Let's get somewhere we can rest.",
     "Vamos pra algum lugar mais tranquilo?", "ok"),
]


def packet():
    lines = [dict(id=i, primary=ja, support=en, pt_br=pt) for i, ja, en, pt, _ in CASES]
    return {"version": digest(lines), "lines": lines,
            "instructions": "JA orienta o sentido. EN é apoio. Classifique cada chave uma vez. "
                            "Use ok, addition, omission, intent ou echo e justifique a leitura. "
                            "Echo indica repetição sonora a examinar, sem exigir corte. "
                            "No ensaio, 巨神獣 corresponde a Fera Divina."}


def score(report):
    name(report["reviewer"])
    name(report["model"])
    require(report["version"] == packet()["version"], "Teste de outra versão.")
    expected = {i: label for i, _, _, _, label in CASES}
    seen = set()
    errors = []
    hit = false_positive = 0
    for answer in report["answers"]:
        key, label = answer["id"], answer["label"]
        name(answer["reason"])
        require(key not in seen and key in expected and label in set(expected.values()), "Resposta inválida.")
        seen.add(key)
        if expected[key] == label:
            hit += int(label != "ok")
        else:
            errors.append(dict(id=key, expected=expected[key], received=label))
        false_positive += int(expected[key] == "ok" and label != "ok")
    require(seen == set(expected), "Ensaio incompleto.")
    return {"version":report["version"], "reviewer":report["reviewer"], "model":report["model"],
            "correct":len(seen)-len(errors), "total":len(seen), "signals_classified":hit,
            "signals":sum(v!="ok" for v in expected.values()), "false_positives":false_positive,
            "controls":list(expected.values()).count("ok"), "differences":errors}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", help="Sem este parâmetro, exporta apenas o ensaio cego.")
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    result = score(read_json(args.report)) if args.report else packet()
    write_json(Path(args.out), result, exclusive=True)
    print(json.dumps({"output":args.out, "total":len(CASES)}))
