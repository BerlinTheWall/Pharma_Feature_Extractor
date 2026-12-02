"""Post-processing step of the improved version: clean list fields that are mostly not in the given text.

An item is "found in the text" if at least 75% of its words (words of 3+ letters, compared by
their first six letters) appear in the text given to the model for that field (the same rule as
the error analysis and the live check of the full-corpus run).

A field is cleaned only when it has 3 or more items and fewer than half of them are found in the
text; then the items not found are removed. Fields that are mostly found are left unchanged, so
correct items written in other words are not lost. This removes invented runs of items (for
example "severe asthma, severe psoriasis, ...") and the model's own comments written into the
answer. Development set (cleaned file vs not): no change in recall for any model; Llama
contraindication precision 77.8 -> 82.1.

It runs after clean_examples.py. The same step is applied to the development set, the test set
and the full corpus.

Usage as a module:  clean_row(row, texts) -> (row, n_removed)
Usage as a script:  python clean_grounding.py out.xlsx in.xlsx --set A|B   (re-reads the PDFs)
"""
import re

LIST_FIELDS = {"Indication of Use": "indications", "Contraindications": "contraindications",
               "Serious warning and precautions": "serious", "Adverse Events": "adverse",
               "Drug Interactions": "interactions"}
THRESHOLD = 0.75   # share of an item's words that must be in the text
FIELD_CUT = 0.5    # a field is cleaned only if fewer than this share of its items are found
MIN_ITEMS = 3


def _words(text):
    return [w[:6] for w in re.findall(r"[a-z]{3,}", str(text).lower())]


def grounded(item, text_prefixes):
    words = _words(item)
    if not words:
        return True
    return sum(w in text_prefixes for w in words) / len(words) >= THRESHOLD


def clean_value(value, text):
    if not isinstance(value, str) or value in ("NONE_FOUND", "SECTION_NOT_FOUND"):
        return value, 0
    if not str(text or "").strip():
        return value, 0  # no text to check against: leave unchanged
    tp = set(_words(text))
    items = [x.strip() for x in value.split(",") if x.strip()]
    keep = [it for it in items if grounded(it, tp)]
    if len(items) < MIN_ITEMS or len(keep) / len(items) >= FIELD_CUT:
        return value, 0
    removed = len(items) - len(keep)
    if not removed:
        return value, 0
    return (", ".join(keep) if keep else "NONE_FOUND"), removed


def clean_row(row, texts):
    row = dict(row)
    total = 0
    for field, key in LIST_FIELDS.items():
        if field in row:
            row[field], n = clean_value(row[field], texts.get(key, ""))
            total += n
    return row, total


if __name__ == "__main__":
    import argparse
    import contextlib
    import io
    import os
    import sys

    import pandas as pd

    HERE = os.path.dirname(os.path.abspath(__file__))
    RUNS = os.path.join(HERE, "..", "heldout", "runs")
    sys.path.insert(0, os.path.join(RUNS, "code_aug27"))
    sys.path.insert(0, RUNS)
    sys.path.insert(0, HERE)
    from pharma_extractor_package.pdf_utils import extract_pdf_text  # noqa: E402
    import pipeline_v3 as V3  # noqa: E402
    import run_setB  # noqa: E402

    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("inp")
    ap.add_argument("--set", choices=["A", "B"], required=True)
    a = ap.parse_args()
    if a.set == "A":
        paths = {it["id"]: it["path"] for it in run_setB.set_a_items()}
    else:
        import csv
        with open(run_setB.SET_CSV, encoding="utf-8") as f:
            rows_b = list(csv.DictReader(f))
        pdf_files = {fn.split(" - ", 1)[1]: fn for fn in os.listdir(run_setB.PDF_DIR)}
        paths = {r["filename"].lower().replace(".pdf", "").strip(): os.path.join(run_setB.PDF_DIR, pdf_files[r["filename"]])
                 for r in rows_b}
    df = pd.read_excel(a.inp)
    out, total = [], 0
    for _, r in df.iterrows():
        with contextlib.redirect_stdout(io.StringIO()):
            pages = extract_pdf_text(paths[str(r["ID"])], pages=None)
            texts = V3.get_texts(paths[str(r["ID"])], pages)[0] if pages else {}
        row, n = clean_row(r.to_dict(), texts)
        total += n
        out.append(row)
    pd.DataFrame(out).to_excel(a.out, index=False)
    print(f"{a.inp}: removed {total} items not found in the given text -> {a.out}")
