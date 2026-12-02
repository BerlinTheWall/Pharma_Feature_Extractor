"""Build the released dataset, version 2: nine fields from the improved version.

Starts from the first release (monograph_extractions_release_original_pipeline.csv, made by
build_release.py from the original pipeline) and replaces the nine evaluated fields with the
output of the improved version on the full corpus (../full_v3, Llama 3.1 8B, cleaned:
copied prompt examples removed during the run, then clean_grounding.py by clean_full.py).
The 14 other fields, the links, the DINs and the notes are kept.

Output: monograph_extractions_release.csv and .xlsx (1,433 rows)
"""
import json
import os

import pandas as pd
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE

HERE = os.path.dirname(os.path.abspath(__file__))
FULL = os.path.join(HERE, "..", "full_v3")
FIRST = os.path.join(HERE, "monograph_extractions_release_original_pipeline.csv")
NINE = ["Indication of Use", "Contraindications", "Serious warning and precautions", "Adverse Events",
        "Drug Interactions", "Kidney Function Dose Adjustment", "Liver Function Dose Adjustment",
        "Pregnancy Recommendation", "Breastfeeding Recommendation"]
SCANNED_NOTE = ("Scanned PDF with almost no text layer: the nine fields of the improved version are "
                "mostly empty (section_not_found), and the 14 other fields were mostly not taken from "
                "the document and should not be used.")


def read(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f]


def main():
    rel = pd.read_csv(FIRST)
    rows = read(os.path.join(FULL, "rows_clean.jsonl")) + read(os.path.join(FULL, "sealed", "setB_rows_clean.jsonl"))
    v3 = pd.DataFrame(rows).drop_duplicates("ID", keep="last").set_index("ID")
    assert set(rel["Monograph ID"]) == set(v3.index) and len(rel) == 1433
    same_pdf = (rel["Source PDF"].str.replace("\\", "/").values ==
                v3.loc[rel["Monograph ID"], "Source PDF"].str.replace("\\", "/").values)
    assert same_pdf.all(), "a row of the improved version comes from another PDF"

    out = rel.copy()
    for f in NINE:
        out[f] = out["Monograph ID"].map(v3[f])
        # same spelling of "not found" as the first release
        out[f] = out[f].replace({"SECTION_NOT_FOUND": "section_not_found", "NONE_FOUND": "none_found"})
    out.loc[out["Note"].notna(), "Note"] = SCANNED_NOTE
    out = out.map(lambda v: ILLEGAL_CHARACTERS_RE.sub("", v) if isinstance(v, str) else v)
    assert out[NINE].notna().all().all()

    out.to_csv(os.path.join(HERE, "monograph_extractions_release.csv"), index=False, encoding="utf-8")
    out.to_excel(os.path.join(HERE, "monograph_extractions_release.xlsx"), index=False)
    print(len(out), "rows;", out["DIN"].notna().sum(), "DINs;",
          out["Monograph PDF (Health Canada)"].notna().sum(), "PDF links;", out["Note"].notna().sum(), "notes")
    for f in NINE[:5]:
        print(f"  {f}: {(out[f] == 'section_not_found').sum()} section_not_found, {(out[f] == 'none_found').sum()} none_found")


if __name__ == "__main__":
    main()
