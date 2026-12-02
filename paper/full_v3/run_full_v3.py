"""Run the improved version (v3, frozen code in ../v3) on the full corpus of 1,433 monographs.

Model: Llama 3.1 8B (Ollama copy llama3.1-8b-ctx32k, num_ctx 32768), temperature 0.1,
same client as the development and test runs.

Checkpointing
  * one JSON line per monograph, appended and flushed to disk (fsync) right after it finishes;
  * on restart, every monograph already in the files is skipped, so at most the monograph
    that was running is lost; a half-written last line is ignored and that monograph is redone;
  * no Excel file is written during the run (a crash while saving Excel damaged a file before).

Sealing
  * the 20 test-set (Set B) monographs go to sealed/setB_rows.jsonl and are not shown by the
    monitor or put in the export until the physician's answers are frozen.

Live quality checks (written to quality.jsonl, read by monitor.py), see quality() below.

Usage (Git Bash, from this folder):
    PHARMA_EXTRACTOR_MODEL=llama3.1-8b-ctx32k python run_full_v3.py
    python run_full_v3.py --limit 3      # quick test
"""
import argparse
import gc
import json
import os
import re
import sys
import time

import pandas as pd
import psutil

sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
HERE = os.path.dirname(os.path.abspath(__file__))
PAPER = os.path.dirname(HERE)
V3_DIR = os.path.join(PAPER, "v3")
RUNS = os.path.join(PAPER, "heldout", "runs")
sys.path.insert(0, os.path.join(RUNS, "code_aug27"))
sys.path.insert(0, V3_DIR)

import pharma_extractor_package as pkg  # noqa: E402
assert os.path.abspath(pkg.__file__).startswith(os.path.abspath(os.path.join(RUNS, "code_aug27")))
from pharma_extractor_package.config import DEFAULT_MODEL, API_BASE_URL  # noqa: E402
from pharma_extractor_package.api_client import call_ai_api  # noqa: E402
from pharma_extractor_package.pdf_utils import extract_pdf_text  # noqa: E402
import pipeline_v3 as V3  # noqa: E402
from clean_examples import clean_row  # noqa: E402  (removes copied prompt examples)
ORIGINAL_BOOKMARKS = V3.SEC.bookmarks

CORPUS = r"D:\Western University\Project\Received Monographs\Product monograph"
RELEASE = os.path.join(PAPER, "release", "monograph_extractions_release.csv")
SETB_CSV = os.path.join(PAPER, "heldout", "heldout_test_set.csv")
ROWS = os.path.join(HERE, "rows.jsonl")
QUALITY = os.path.join(HERE, "quality.jsonl")
SEALED = os.path.join(HERE, "sealed", "setB_rows.jsonl")
SEALED_Q = os.path.join(HERE, "sealed", "setB_quality.jsonl")
FAILED = os.path.join(HERE, "failed_attempts.jsonl")
MIN_FREE_GB = 0.8
UNLOAD_EVERY = 20  # monographs


def unload_model():
    """Ask Ollama to free the model; the next call loads it again (same model file and settings)."""
    import urllib.request
    try:
        req = urllib.request.Request("http://localhost:11434/api/generate", method="POST",
                                     data=json.dumps({"model": DEFAULT_MODEL, "keep_alive": 0}).encode(),
                                     headers={"Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=60).read()
        time.sleep(5)
        print("  (model unloaded to free memory)")
    except Exception as e:
        print(f"  (could not unload the model: {e})")

def outline_readable(path, timeout=60):
    """True if PyPDF2 can read the PDF's bookmark tree. On a few PDFs PyPDF2 loops forever on the
    bookmark tree (memory grows without end), so this is tested in a separate process with a time
    limit. A PDF whose bookmarks cannot be read is processed as v3 does when reading them fails
    with an error: no bookmarks, so the text search is used."""
    import subprocess
    code = "import sys, PyPDF2; PyPDF2.PdfReader(sys.argv[1]).outline"
    try:
        subprocess.run([sys.executable, "-c", code, path], timeout=timeout,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True  # an error inside is fine: v3 already treats that as "no bookmarks"
    except subprocess.TimeoutExpired:
        return False


LIST_FIELDS = {"Indication of Use": "indications", "Contraindications": "contraindications",
               "Serious warning and precautions": "serious", "Adverse Events": "adverse",
               "Drug Interactions": "interactions"}
OPTION_FIELDS = ["Liver Function Dose Adjustment", "Kidney Function Dose Adjustment",
                 "Pregnancy Recommendation", "Breastfeeding Recommendation"]


def append_line(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(obj, ensure_ascii=False) + "\n")
        f.flush()
        os.fsync(f.fileno())


def done_ids(path):
    ids = set()
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for line in f:
                try:
                    ids.add(json.loads(line)["ID"])
                except (ValueError, KeyError):
                    pass  # half-written line from a crash: that monograph is redone
    return ids


# ---------- live quality checks ----------
def _prefixes(text):
    return {w[:6] for w in re.findall(r"[a-z]{3,}", str(text).lower())}


def grounded(item, text_prefixes):
    """Same rule as the error analysis: at least 75% of the item's words (first six letters) are in the text."""
    words = [w[:6] for w in re.findall(r"[a-z]{3,}", item.lower())]
    if not words:
        return True
    return sum(w in text_prefixes for w in words) / len(words) >= 0.75


def split_items(value):
    if not isinstance(value, str) or value in ("NONE_FOUND", "SECTION_NOT_FOUND"):
        return []
    return [x.strip() for x in value.split(",") if x.strip()]


def quality(row, texts, old):
    """Numbers only (no extracted text), so the monitor can show them for every monograph."""
    q = {"ID": row["ID"], "seconds": row["_seconds"], "error": row.get("_error"), "alerts": []}
    for field, key in LIST_FIELDS.items():
        items = split_items(row.get(field))
        tp = _prefixes(texts.get(key, ""))
        n_ground = sum(grounded(it, tp) for it in items)
        n_old = len(split_items(old.get(field))) if old is not None else None
        q[field] = {"n": len(items), "grounded": n_ground, "old_n": n_old,
                    "status": row.get(field) if not items else "ok"}
        if len(items) >= 3 and n_ground / len(items) < 0.5:
            q["alerts"].append(f"{field}: only {n_ground}/{len(items)} items found in the given text")
        if n_old is not None and len(items) > 30 and len(items) > 3 * max(n_old, 1):
            q["alerts"].append(f"{field}: {len(items)} items vs {n_old} in the original output")
        lower = [i.lower() for i in items]
        if len(items) >= 10 and len(set(w for i in lower for w in i.split())) < 0.2 * len(items):
            q["alerts"].append(f"{field}: items look repetitive")
    for field in OPTION_FIELDS:
        q[field] = row.get(field)
    n_list_text = sum(bool(str(texts.get(k, "")).strip()) for k in LIST_FIELDS.values())
    n_list_out = sum(q[f]["n"] > 0 for f in LIST_FIELDS)
    if n_list_text >= 3 and n_list_out == 0:
        q["alerts"].append("all list fields empty although sections were found")
    if row["_seconds"] > 1800:
        q["alerts"].append(f"slow: {row['_seconds']:.0f} s")
    if row.get("_error"):
        q["alerts"].append(f"error: {row['_error']}")
    return q


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=None)
    args = ap.parse_args()
    assert "llama3.1" in DEFAULT_MODEL, f"Expected the Llama 3.1 model, got {DEFAULT_MODEL}"

    rel = pd.read_csv(RELEASE)
    setb = set(pd.read_csv(SETB_CSV)["filename"])
    old_rows = rel.set_index("Monograph ID")
    items = [{"id": r["Monograph ID"], "generic": r["Generic Drug"], "class": r["Drug Class"],
              "path": os.path.join(CORPUS, r["Source PDF"]),
              "sealed": os.path.basename(r["Source PDF"]) in setb} for _, r in rel.iterrows()]
    if args.limit:
        items = items[:args.limit]
    done = done_ids(ROWS) | done_ids(SEALED)
    print(f"Model: {DEFAULT_MODEL} | Endpoint: {API_BASE_URL} | v3 full corpus | "
          f"{len(items)} monographs, {len(done)} already done")

    failed_in_a_row = 0
    n_since_unload = 0
    for i, it in enumerate(items):
        if it["id"] in done:
            continue
        n_since_unload += 1
        if n_since_unload >= UNLOAD_EVERY:  # the model server slowly grows in memory; a fresh load resets it
            unload_model()
            n_since_unload = 0
        # memory guard: low memory made PDF reading fail quietly once (wrong sections), so wait or stop
        for _ in range(10):
            mem = psutil.virtual_memory()
            if mem.available >= MIN_FREE_GB * 2**30:
                break
            print(f"  low memory ({mem.available / 2**30:.1f} GB free): unloading the model, waiting 60 s ...")
            unload_model()
            gc.collect()
            time.sleep(60)
        else:
            print(f"\nSTOPPED: free memory stayed below {MIN_FREE_GB} GB. Close other programs, "
                  "then start again with start_run.bat.")
            sys.exit(3)
        rss = psutil.Process().memory_info().rss / 2**30
        print(f"\n[{i + 1}/{len(items)}] {it['generic']} ({os.path.basename(it['path'])}) "
              f"| free RAM {mem.available / 2**30:.1f} GB, this script {rss:.2f} GB")
        t0 = time.time()
        api_failures = [0]

        def call(prompt, system):
            ans = call_ai_api(prompt, system, it["id"], temperature=0.1)
            if ans == "EXTRACTION_FAILED":  # returned by the client only when the server call itself failed
                api_failures[0] += 1
            return ans

        row = {"ID": it["id"], "Drug Name": it["generic"], "Drug Class": it["class"],
               "Source PDF": os.path.relpath(it["path"], CORPUS)}
        no_bookmarks = not outline_readable(it["path"])
        if no_bookmarks:
            print("  bookmark tree cannot be read (PyPDF2 loops on it): using the text search")
            row["_note"] = "bookmark tree could not be read (PyPDF2 loops on it); text search used"
            V3.SEC.bookmarks = lambda reader: []
        try:
            row.update(V3.extract_all(it["path"], it["generic"], call))
        except Exception as e:
            row["_error"] = f"{type(e).__name__}: {e}"[:300]

        # Find the sections a second time: the text for the quality checks, and a check that the
        # section finder gave the same answer both times (it did not, once, when memory was low).
        pages = texts = None
        try:
            pages = extract_pdf_text(it["path"], pages=None)
            texts, how2 = V3.get_texts(it["path"], pages) if pages else ({}, {})
            how2 = "; ".join(f"{k}={v}" for k, v in how2.items())
        except Exception as e:
            texts, how2 = {}, f"failed: {type(e).__name__}"
        if no_bookmarks:
            V3.SEC.bookmarks = ORIGINAL_BOOKMARKS
        if not row.get("_error") and row.get("_sections") and how2 != row["_sections"]:
            row["_error"] = "the section finder gave different results on a second reading"

        # A monograph is saved only if every model call worked; otherwise it is redone later.
        # (A scanned PDF with no text, NO_TEXT_FOUND, is a real result and is saved.)
        if api_failures[0] or (row.get("_error") and row["_error"] != "NO_TEXT_FOUND"):
            failed_in_a_row += 1
            why = row.get("_error") or f"{api_failures[0]} failed model calls"
            print(f"  NOT SAVED ({why}); it will be redone on the next start")
            append_line(FAILED, {"ID": it["id"], "why": why, "time": time.strftime("%Y-%m-%d %H:%M:%S")})
            if failed_in_a_row >= 3:
                print("\nSTOPPED: 3 monographs in a row failed (model server or memory problem). "
                      "Fix the cause, then start again with start_run.bat.")
                sys.exit(2)
            time.sleep(120)  # give the server and memory time to recover
            gc.collect()
            continue
        failed_in_a_row = 0
        row["_seconds"] = round(time.time() - t0, 1)
        row["_finished"] = time.strftime("%Y-%m-%d %H:%M:%S")

        row, row["_examples_removed"] = clean_row(row, texts or {})
        old = old_rows.loc[it["id"]] if it["id"] in old_rows.index else None
        q = quality(row, texts, old)
        q["_finished"] = row["_finished"]

        append_line(SEALED if it["sealed"] else ROWS, row)
        append_line(SEALED_Q if it["sealed"] else QUALITY, q)
        flag = f" | ALERTS: {'; '.join(q['alerts'])}" if q["alerts"] and not it["sealed"] else ""
        print(f"  done in {row['_seconds']}s{flag}")
        del pages, texts
        gc.collect()

    print("\nAll monographs done. Run export.py to build the Excel file.")


if __name__ == "__main__":
    main()
