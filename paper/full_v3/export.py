"""Build the Excel file of the full-corpus run from rows.jsonl (sealed test-set rows excluded).

Usage: python export.py            -> llama_v3_full_corpus.xlsx
       python export.py --sealed   -> also adds the 20 test-set rows (only after the physician's
                                      answers are frozen)
"""
import argparse
import json
import os

import pandas as pd
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE

HERE = os.path.dirname(os.path.abspath(__file__))


def read(path):
    out = []
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for line in f:
                try:
                    out.append(json.loads(line))
                except ValueError:
                    pass
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sealed", action="store_true")
    args = ap.parse_args()
    # cleaned rows (copied examples removed during the run; grounding step by clean_full.py)
    rows = read(os.path.join(HERE, "rows_clean.jsonl"))
    if args.sealed:
        rows += read(os.path.join(HERE, "sealed", "setB_rows_clean.jsonl"))
    df = pd.DataFrame(rows).drop_duplicates("ID", keep="last")
    df = df.map(lambda v: ILLEGAL_CHARACTERS_RE.sub("", v) if isinstance(v, str) else v)
    out = os.path.join(HERE, "llama_v3_full_corpus.xlsx")
    df.to_excel(out + ".tmp.xlsx", index=False)
    os.replace(out + ".tmp.xlsx", out)  # never leaves a half-written file
    print(f"{len(df)} rows -> {out}")


if __name__ == "__main__":
    main()
