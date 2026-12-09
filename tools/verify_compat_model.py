"""Compare complete native result tables before/after the two-line UI fix."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import sys
sys.dont_write_bytecode = True

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "MicroGreen/framework"))
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from hybrid import run_hybrid_powered_analysis

source = json.loads((root / "来源文件/selected_source.json").read_text(encoding="utf-8"))
original_hybrid_path = root / source.get("relative_root", "来源文件/zenodo_v0_original/MicroGreen-main") / "framework/hybrid.py"
spec = importlib.util.spec_from_file_location("original_hybrid", original_hybrid_path)
original = importlib.util.module_from_spec(spec)
spec.loader.exec_module(original)
data = pd.read_csv(root / "MicroGreen/database/profiling_results.csv").rename(columns={"minimum supply voltage (V_L)": "Vl", "maximum supply voltage (V_H)": "Vh"})
checks = []
for workload, ips, irradiance, area, years in [("kws-s",10,400,275,5),("kws-l",6,400,275,5),("ppd-l",1,1000,611,1)]:
    df = data[data["Model"] == workload].copy()
    df["solar duty cycle (%)"] = df["Total Processing Time (us)"] * 1e-6 * ips * 100
    df["battery duty cycle (%)"] = df["solar duty cycle (%)"]
    with contextlib.redirect_stdout(io.StringIO()):
        before = original.run_hybrid_powered_analysis(df.copy(), workload, irradiance, ips, area, years, False)
        after = run_hybrid_powered_analysis(df.copy(), workload, irradiance, ips, area, years, False)
    pd.testing.assert_frame_equal(before, after, check_exact=True)
    checks.append({"workload": workload, "ips": ips, "irradiance_uW_cm2": irradiance, "area_cap_cm2": area,
                   "lifetime_years": years, "rows": len(after), "columns": len(after.columns), "exactly_equal": True})
    plt.close("all")
(root / "results/compatibility_model_equality.json").write_text(json.dumps(checks, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps(checks, ensure_ascii=False))
