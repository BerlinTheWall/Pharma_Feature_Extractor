"""Check the "contraindicated" answers of the four categorical fields against the monograph text.

For each monograph whose answer is "contraindicated", look for the word "contraindicated" (or
"should not be used/given") within 200 characters of a liver / kidney / pregnancy / breastfeeding
word, in the text given to the model for that field or in the Contraindications section. If it is
in neither, the answer is not supported by the monograph text (a likely model error). Automatic check, no model calls; test set left out.
Writes check_categorical.csv. Usage: python check_categorical.py
"""
import collections
import contextlib
import io
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.argv = sys.argv[:1]
import run_full_v3 as R  # noqa: E402

FIELDS = {"Liver Function Dose Adjustment": ("liver", r"hepat|liver|cirrho"),
          "Kidney Function Dose Adjustment": ("kidney", r"renal|kidney|creatinineclearance|dialys"),
          "Pregnancy Recommendation": ("pregnancy", r"pregnan"),
          "Breastfeeding Recommendation": ("breastfeeding", r"breast|nursing|lactat|milk")}
CONTRA = r"contra-?indicat|shouldnotbe(used|given|administered)|mustnotbe(used|given)"


def supported(text, topic):
    # PDF text often splits words with spaces ("hepat ic", "contra indicated"), so all spaces are
    # removed first; 200 characters before and after are about 30 words of normal text
    t = re.sub(r"\s+", "", text or "")
    for m in re.finditer(CONTRA, t, re.I):
        if re.search(topic, t[max(0, m.start() - 200):m.end() + 200], re.I):
            return True
    return False


def main():
    rows = [json.loads(l) for l in open(os.path.join(HERE, "rows_clean.jsonl"), encoding="utf-8")]
    out = []
    for i, r in enumerate(rows):
        want = [f for f in FIELDS if "contraindicated" in str(r.get(f, "")).lower()]
        if not want:
            continue
        path = os.path.join(R.CORPUS, r["Source PDF"])
        no_bm = not R.outline_readable(path)
        if no_bm:
            R.V3.SEC.bookmarks = lambda reader: []
        with contextlib.redirect_stdout(io.StringIO()):
            pages = R.extract_pdf_text(path, pages=None)
            texts = R.V3.get_texts(path, pages)[0] if pages else {}
        if no_bm:
            R.V3.SEC.bookmarks = R.ORIGINAL_BOOKMARKS
        for f in want:
            key, topic = FIELDS[f]
            in_field = supported(texts.get(key, ""), topic)
            # many monographs state the contraindication only in their Contraindications section
            in_contra = supported(texts.get("contraindications", ""), topic)
            out.append({"ID": r["ID"], "Drug": r["Drug Name"], "field": f,
                        "in_field_text": in_field, "in_contraindications": in_contra,
                        "supported": in_field or in_contra})
        if (i + 1) % 200 == 0:
            print(f"  {i + 1}/{len(rows)}", flush=True)
    import pandas as pd
    d = pd.DataFrame(out)
    d.to_csv(os.path.join(HERE, "check_categorical.csv"), index=False)
    s = d.groupby("field").agg(answers=("supported", "size"), in_field_text=("in_field_text", "sum"),
                               in_contraindications=("in_contraindications", "sum"), supported=("supported", "sum"))
    s["not supported %"] = (100 * (1 - s.supported / s.answers)).round(1)
    print(s.to_string())
    for f in FIELDS:
        bad = d[(d.field == f) & ~d.supported]
        print(f"\n{f}: drugs with most unsupported 'contraindicated':",
              collections.Counter(bad.Drug).most_common(8))


if __name__ == "__main__":
    main()
