"""Development-set scores with the cleaned outputs of the improved version (Dec 2026).

Same scoring as compute_ci_rerun.py; only the three improved-version rows read the cleaned files
(*_v3_setA_clean2.xlsx = after both cleaning steps of the pipeline). Results go to ./rerun_clean_dec2026.
"""
import os
import compute_ci_rerun as R  # sets up SYSTEMS / PAIRS
C = R.C
for k, v in list(C.SYSTEMS.items()):
    if k.endswith("third version"):
        C.SYSTEMS[k] = v.replace("_v3_setA.xlsx", "_v3_setA_clean2.xlsx")
        assert os.path.exists(C.SYSTEMS[k]), C.SYSTEMS[k]
C.HERE = os.path.join(os.path.dirname(C.HERE), "rerun_clean_dec2026")
os.makedirs(C.HERE, exist_ok=True)
if __name__ == "__main__":
    for k, v in C.SYSTEMS.items(): print(k, "->", os.path.basename(v))
    C.main()
