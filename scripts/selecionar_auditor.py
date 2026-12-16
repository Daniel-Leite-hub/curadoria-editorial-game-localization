"""Sugere um auditor com base nos modelos disponíveis e autorizados. Não envia dados."""
import argparse
import json

from revisao import select_auditor

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--curator", required=True)
    parser.add_argument("--available", nargs="*", default=[])
    parser.add_argument("--authorized", nargs="*", default=[])
    args = parser.parse_args()
    print(json.dumps(select_auditor(args.curator, args.available, args.authorized), ensure_ascii=False))
