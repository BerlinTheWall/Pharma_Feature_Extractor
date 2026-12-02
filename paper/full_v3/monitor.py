"""Progress and live quality of the full-corpus run. Safe to run at any time (read-only).

Shows: progress and time left, how many extracted items are found in the text given to the
model (all monographs vs the last 50, so a drop shows the model starting to make things up),
alerts, Ollama prompt truncations, and, for the 20 development monographs, how close the
answers are to the earlier development run of the same version and model.
Test-set (sealed) monographs are counted in the progress only.

Usage: python monitor.py
"""
import json
import os
import re
import sys

import pandas as pd

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
HERE = os.path.dirname(os.path.abspath(__file__))
PAPER = os.path.dirname(HERE)
LIST_FIELDS = ["Indication of Use", "Contraindications", "Serious warning and precautions",
               "Adverse Events", "Drug Interactions"]
SETA_RUN = os.path.join(PAPER, "v3", "setA_outputs", "llama_v3_setA.xlsx")
SETA_CAND = r"D:\Western University\Project\Received Monographs\Final extractions\gold_sample_candidates.csv"
OLLAMA_LOG = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Ollama", "server.log")
TOTAL = 1433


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


def share(qs):
    res = {}
    for f in LIST_FIELDS:
        n = sum(q[f]["n"] for q in qs if isinstance(q.get(f), dict))
        g = sum(q[f]["grounded"] for q in qs if isinstance(q.get(f), dict))
        res[f] = (g / n * 100) if n else None
    return res


def words(value):
    return {w[:6] for w in re.findall(r"[a-z]{3,}", str(value).lower())}


def main():
    qs, rows = read(os.path.join(HERE, "quality.jsonl")), read(os.path.join(HERE, "rows.jsonl"))
    sealed = read(os.path.join(HERE, "sealed", "setB_quality.jsonl"))
    n_done = len(qs) + len(sealed)
    secs = [q["seconds"] for q in qs + sealed]
    print(f"Progress: {n_done}/{TOTAL} monographs ({n_done / TOTAL * 100:.1f}%), "
          f"{len(sealed)} of them sealed test-set monographs")
    if secs:
        recent = secs[-50:]
        avg = sum(recent) / len(recent)
        left = (TOTAL - n_done) * avg / 3600
        print(f"Time per monograph: {sum(secs) / len(secs) / 60:.1f} min overall, {avg / 60:.1f} min last 50 "
              f"-> about {left:.0f} h ({left / 24:.1f} days) left")
    if not qs:
        return

    print("\nItems found in the text given to the model (%), all vs last 50:")
    a, l = share(qs), share(qs[-50:])
    for f in LIST_FIELDS:
        fa = "-" if a[f] is None else f"{a[f]:.0f}"
        fl = "-" if l[f] is None else f"{l[f]:.0f}"
        warn = "  <-- dropped" if a[f] and l[f] is not None and l[f] < a[f] - 10 else ""
        print(f"  {f:33s} {fa:>4} | {fl:>4}{warn}")

    print("\nCategorical answers, share of each option (%), all vs last 50:")
    for f in ["Liver Function Dose Adjustment", "Kidney Function Dose Adjustment",
              "Pregnancy Recommendation", "Breastfeeding Recommendation"]:
        va, vl = pd.Series([q.get(f) for q in qs]), pd.Series([q.get(f) for q in qs[-50:]])
        pa, pl = va.value_counts(normalize=True) * 100, vl.value_counts(normalize=True) * 100
        parts = [f"{str(o)[:28]} {pa[o]:.0f}|{pl.get(o, 0):.0f}" for o in pa.index]
        print(f"  {f.split()[0]:13s} " + "; ".join(parts))

    empty = {f: sum(1 for q in qs[-50:] if isinstance(q.get(f), dict) and q[f]["n"] == 0) for f in LIST_FIELDS}
    print("Empty list fields in the last 50: " + ", ".join(f"{k.split()[0]} {v}" for k, v in empty.items()))
    errs = [q for q in qs if q.get("error")]
    print(f"Monographs with an error: {len(errs)}" + (f" (last: {errs[-1]['ID']}: {errs[-1]['error']})" if errs else ""))

    alerts = [(q["ID"], a) for q in qs for a in q["alerts"]]
    print(f"\nAlerts: {len(alerts)} in {sum(1 for q in qs if q['alerts'])} monographs. Last 10:")
    for i, a in alerts[-10:]:
        print(f"  {i}: {a}")

    failed = read(os.path.join(HERE, "failed_attempts.jsonl"))
    print(f"\nFailed attempts (not saved, redone later): {len(failed)}"
          + (f" (last: {failed[-1]['ID']}: {failed[-1]['why']} at {failed[-1]['time']})" if failed else ""))
    log = os.path.join(HERE, "run_log.txt")
    if os.path.exists(log):
        with open(log, encoding="utf-8", errors="replace") as f:
            mems = re.findall(r"free RAM ([\d.]+) GB, this script ([\d.]+) GB", f.read())
        if mems:
            print(f"Free memory at the last monograph: {mems[-1][0]} GB (run script uses {mems[-1][1]} GB; "
                  f"lowest so far {min(float(m[0]) for m in mems):.1f} GB)")

    if os.path.exists(OLLAMA_LOG):
        with open(OLLAMA_LOG, encoding="utf-8", errors="replace") as f:
            n_trunc = sum(bool(re.search(r"truncated = [1-9]|truncating input", line)) for line in f)
        print(f"\nOllama prompt truncations in the current server log: {n_trunc}")

    # development monographs: compare with the earlier development run (same version and model)
    if os.path.exists(SETA_RUN) and os.path.exists(SETA_CAND):
        dev = pd.read_excel(SETA_RUN)
        cand = pd.read_csv(SETA_CAND)
        by_file = {os.path.basename(p).lower(): n.strip().lower() for p, n in zip(cand.full_path, cand.drug_name)}
        dev["key"] = dev["Drug Name"].astype(str).str.strip().str.lower()
        dev = dev.set_index("key")
        sims = {f: [] for f in LIST_FIELDS}
        for r in rows:
            name = by_file.get(os.path.basename(r.get("Source PDF", "")).lower())
            if name and name in dev.index:
                for f in LIST_FIELDS:
                    a_, b_ = words(r.get(f)), words(dev.loc[name, f])
                    if a_ or b_:
                        sims[f].append(len(a_ & b_) / len(a_ | b_))
        n = max(len(v) for v in sims.values())
        if n:
            print(f"\nDevelopment monographs reached: {n}/20. Word overlap with the earlier development run (%):")
            for f in LIST_FIELDS:
                if sims[f]:
                    print(f"  {f:33s} {sum(sims[f]) / len(sims[f]) * 100:.0f}")


if __name__ == "__main__":
    main()
