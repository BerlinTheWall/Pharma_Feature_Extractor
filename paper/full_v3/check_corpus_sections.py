"""Check the section finder of the improved version on a random sample of the corpus (no model calls).

For each monograph and field: how the text was found, its length, and simple signs that it is the
right text (the expected heading at the start, the expected words inside, no runaway length).
The 20 test-set monographs are left out of the sample.

Usage: python check_corpus_sections.py [--n 100]
"""
import argparse
import contextlib
import io
import os
import random
import re
import sys

import pandas as pd

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
HERE = os.path.dirname(os.path.abspath(__file__))
PAPER = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(PAPER, "heldout", "runs", "code_aug27"))
sys.path.insert(0, os.path.join(PAPER, "v3"))
from pharma_extractor_package.pdf_utils import extract_pdf_text  # noqa: E402
import pipeline_v3 as V3  # noqa: E402
sys.path.insert(0, HERE)
from run_full_v3 import outline_readable, ORIGINAL_BOOKMARKS  # noqa: E402

CORPUS = r"D:\Western University\Project\Received Monographs\Product monograph"
# expected heading at the start of the text, and words the text should contain
CHECKS = {
    "indications": (r"indication", r"indicated|indication"),
    "contraindications": (r"contra", r"contraindicat|shouldnotbe(used|given)"),
    "adverse": (r"adverse|sideeffect", r"adverse|reaction|sideeffect"),
    "interactions": (r"interaction", r"interact|concomitant|co-?administ"),
    "serious": (r"warning|precaution|serious", r"warn|caution|risk"),
    "liver": (None, r"hepat|liver"),
    "kidney": (None, r"renal|kidney"),
    "pregnancy": (None, r"pregnan"),
    "breastfeeding": (None, r"breast|nursing|lactat|milk"),
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=100)
    args = ap.parse_args()
    rel = pd.read_csv(os.path.join(PAPER, "release", "monograph_extractions_release.csv"))
    setb = set(pd.read_csv(os.path.join(PAPER, "heldout", "heldout_test_set.csv"))["filename"])
    pool = [s for s in rel["Source PDF"] if os.path.basename(s) not in setb]
    sample = random.Random(20261125).sample(pool, args.n)

    rows = []
    for i, src in enumerate(sample):
        path = os.path.join(CORPUS, src)
        no_bm = not outline_readable(path)  # same guard as the run (PyPDF2 loops on a few bookmark trees)
        if no_bm:
            V3.SEC.bookmarks = lambda reader: []
        with contextlib.redirect_stdout(io.StringIO()):
            pages = extract_pdf_text(path, pages=None)
            t, how = V3.get_texts(path, pages) if pages else ({}, {})
        if no_bm:
            V3.SEC.bookmarks = ORIGINAL_BOOKMARKS
        for k, (head, words) in CHECKS.items():
            txt = re.sub(r"\s+", " ", t.get(k) or "")
            # PDF text often splits words with spaces ("INDICA TIONS", "DRUG I NTERACTIONS"), so the
            # heading and the words are looked for in the text with all spaces removed
            packed = txt.replace(" ", "")
            rows.append({
                "pdf": src, "field": k, "how": how.get(k), "chars": len(txt),
                "empty": not txt.strip(),
                "heading_ok": True if head is None or not txt else bool(re.search(head, packed[:200], re.I)),
                "words_ok": bool(re.search(words, packed, re.I)) if txt else False,
                "start": txt[:120],
            })
        print(f"{i + 1}/{len(sample)} {src}", file=sys.stderr)

    d = pd.DataFrame(rows)
    out = os.path.join(HERE, "check_corpus_sections.csv")
    d.to_csv(out, index=False, encoding="utf-8")
    print(f"\nSample: {len(sample)} monographs (test set left out)\n")
    s = d.groupby("field").agg(empty=("empty", "sum"), heading_wrong=("heading_ok", lambda x: (~x).sum()),
                               words_missing=("words_ok", lambda x: (~x).sum()),
                               median_chars=("chars", "median"), max_chars=("chars", "max"))
    print(s.to_string())
    print("\nHow the sections were found:")
    print(d.groupby("field")["how"].value_counts().unstack(fill_value=0).to_string())
    bad = d[(~d.heading_ok) | (~d.words_ok)]
    print(f"\nCases to look at: {len(bad)} (saved in {out})")
    for _, r in bad.head(25).iterrows():
        print(f"  {r.field:17s} {os.path.basename(r.pdf)[:40]:40s} how={r.how} chars={r.chars} | {r.start[:80]}")


if __name__ == "__main__":
    main()
