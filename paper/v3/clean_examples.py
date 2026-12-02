"""Post-processing step of the improved version: remove copied prompt examples.

The list prompts of the improved version (prompts_v3.py) show two example items to explain the
format: "hereditary angioedema" and "severe hepatic impairment". The models sometimes copy them
into the answer although the monograph does not say them. This step removes an item when it is
one of these two examples and the text given to the model for that field does not contain it.
Nothing else is changed. The same step is applied to the development set, the test set and the
full corpus.

Usage as a module:  clean_row(row, texts) -> (row, n_removed)
Usage as a script:  python clean_examples.py out.xlsx in.xlsx --set A|B   (re-reads the PDFs)
"""
import re

LIST_FIELDS = {"Indication of Use": "indications", "Contraindications": "contraindications",
               "Serious warning and precautions": "serious", "Adverse Events": "adverse",
               "Drug Interactions": "interactions"}

# example item -> pattern that shows the text really says it (spacing and hyphens in PDF text vary)
EXAMPLES = {
    "hereditary angioedema": re.compile(
        r"hereditary\W+(?:\w+\W+){0,4}?angio\W*o?edema|angio\W*o?edema\W+(?:\w+\W+){0,3}?hereditary", re.I),
    "severe hepatic impairment": re.compile(
        r"severe\W+(?:\w+\W+){0,3}?(?:hepatic|liver)\W+(?:impairment|insufficiency|dysfunction|disease|failure)"
        r"|(?:hepatic|liver)\W+(?:impairment|insufficiency|dysfunction|disease|failure)\W+(?:\w+\W+){0,2}?severe"
        r"|severely\W+impaired\W+(?:hepatic|liver)", re.I),
}


def _norm(item):
    return re.sub(r"\s+", " ", re.sub(r"[-‐–]", " ", str(item))).strip().lower()


def clean_value(value, text):
    if not isinstance(value, str) or value in ("NONE_FOUND", "SECTION_NOT_FOUND"):
        return value, 0
    items = [x.strip() for x in value.split(",") if x.strip()]
    keep, removed = [], 0
    for it in items:
        ex = _norm(it)
        if ex in EXAMPLES and not EXAMPLES[ex].search(text or ""):
            removed += 1
            continue
        keep.append(it)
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
    print(f"{a.inp}: removed {total} copied example items -> {a.out}")
