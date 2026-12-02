"""error_analysis.py with the cleaned improved-version outputs (writes to rerun_clean_dec2026)."""
import os
import error_analysis as E
for k, v in list(E.SYSTEMS.items()):
    if "final" in k:
        E.SYSTEMS[k] = v.replace("_v3_setA.xlsx", "_v3_setA_clean2.xlsx"); assert os.path.exists(E.SYSTEMS[k])
E.OUT = os.path.join(E.HERE, "rerun_clean_dec2026")
if __name__ == "__main__":
    E.main()
