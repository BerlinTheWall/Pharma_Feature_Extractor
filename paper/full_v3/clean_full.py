"""Apply the grounding cleaning step (../v3/clean_grounding.py) to the full-corpus rows.

The copied-example cleaning was already applied during the run. This step re-reads each PDF's
sections exactly as the run did (same bookmark guard), cleans the list fields, and writes:
    rows_clean.jsonl                 (open rows)
    sealed/setB_rows_clean.jsonl     (test-set rows, kept sealed: only counts are printed)
    clean_log.jsonl                  (per monograph and field: items before, removed)
Usage: python clean_full.py
"""
import contextlib
import io
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.argv = sys.argv[:1]
import run_full_v3 as R  # noqa: E402  (same paths, PDF reader, v3 code and bookmark guard)
from clean_grounding import clean_row, LIST_FIELDS  # noqa: E402

CORPUS = R.CORPUS


def texts_for(row):
    path = os.path.join(CORPUS, row["Source PDF"])
    no_bm = not R.outline_readable(path)
    if no_bm:
        R.V3.SEC.bookmarks = lambda reader: []
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            pages = R.extract_pdf_text(path, pages=None)
            texts, how = R.V3.get_texts(path, pages) if pages else ({}, {})
    finally:
        if no_bm:
            R.V3.SEC.bookmarks = R.ORIGINAL_BOOKMARKS
    how = "; ".join(f"{k}={v}" for k, v in how.items())
    return texts, how


def run(src, dst, log, sealed):
    rows = [json.loads(l) for l in open(src, encoding="utf-8")]
    out, n_rem, n_items, n_rows, mismatch = [], 0, 0, 0, 0
    for i, row in enumerate(rows):
        texts, how = texts_for(row)
        if row.get("_sections") and how != row["_sections"]:
            mismatch += 1  # should not happen; the row is left unchanged
            out.append(row)
            continue
        before = {f: len(R.split_items(row.get(f))) for f in LIST_FIELDS}
        new, n = clean_row(row, texts)
        new["_grounding_removed"] = n
        after = {f: len(R.split_items(new.get(f))) for f in LIST_FIELDS}
        n_items += sum(before.values()); n_rem += n; n_rows += bool(n)
        if not sealed:
            for f in LIST_FIELDS:
                if before[f] != after[f]:
                    log.append({"ID": row["ID"], "Drug": row["Drug Name"], "field": f,
                                "before": before[f], "removed": before[f] - after[f]})
        out.append(new)
        if (i + 1) % 100 == 0:
            print(f"  {i + 1}/{len(rows)}", flush=True)
    with open(dst + ".tmp", "w", encoding="utf-8") as f:
        for r in out:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    os.replace(dst + ".tmp", dst)
    print(f"{os.path.basename(src)}: {len(rows)} rows, {n_rows} cleaned, {n_rem} of {n_items} items removed, "
          f"{mismatch} section mismatches -> {os.path.basename(dst)}")


if __name__ == "__main__":
    log = []
    run(os.path.join(HERE, "rows.jsonl"), os.path.join(HERE, "rows_clean.jsonl"), log, sealed=False)
    run(os.path.join(HERE, "sealed", "setB_rows.jsonl"), os.path.join(HERE, "sealed", "setB_rows_clean.jsonl"),
        [], sealed=True)
    with open(os.path.join(HERE, "clean_log.jsonl"), "w", encoding="utf-8") as f:
        for x in log:
            f.write(json.dumps(x, ensure_ascii=False) + "\n")
