"""Thin JSON adapter around the unchanged Zenodo v0 analysis functions."""
import argparse
import contextlib
import io
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "MicroGreen/framework"))


def evaluate(config):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import pandas as pd
    from solar_only import run_solar_harvesting_analysis
    from battery_only import run_battery_powered_analysis
    from hybrid import run_hybrid_powered_analysis

    workload = config["workload"]
    ips = float(config["ips"])
    years = float(config["lifetime_years"])
    irradiance = float(config.get("irradiance_uW_cm2", 1000))
    area = float(config.get("solar_panel_area_cap_cm2", 200))
    modes = config.get("modes", ["solar", "battery", "hybrid"])
    if workload not in ["kws-s", "kws-l", "ppd-s", "ppd-l"]:
        raise ValueError("Unsupported framework workload")
    if min(ips, years, irradiance, area) <= 0:
        raise ValueError("IPS, lifetime, irradiance and area cap must be positive")
    if set(modes) - {"solar", "battery", "hybrid"}:
        raise ValueError("Unknown power mode")
    df = pd.read_csv(ROOT / "MicroGreen/database/profiling_results.csv")
    required = ["inference energy (mJ)", "Total Processing Time (us)", "kg CO2e (capacitor only)",
                "number of capacitors", "minimum supply voltage (V_L)", "maximum supply voltage (V_H)"]
    df = df.dropna(subset=required).rename(columns={"minimum supply voltage (V_L)": "Vl", "maximum supply voltage (V_H)": "Vh"})
    df["Total Processing Time (us)"] = pd.to_numeric(df["Total Processing Time (us)"].astype(str).str.replace(",", "", regex=False))
    df = df[df["Model"] == workload].copy()
    candidates = []
    output = io.StringIO()
    for mode in modes:
        data = df.copy(deep=True)
        duty = data["Total Processing Time (us)"] * 1e-6 * ips * 100
        feasible = duty <= 100
        # The author's hybrid plot reads these two columns, though their sum is
        # unused. Populate the same columns the original main.py creates first.
        data["solar duty cycle (%)"] = duty
        data["battery duty cycle (%)"] = duty
        with contextlib.redirect_stdout(output):
            if not feasible.any():
                result = data.iloc[0:0]
            elif mode == "solar":
                result = run_solar_harvesting_analysis(data, workload, irradiance, ips, years)
            elif mode == "battery":
                result = run_battery_powered_analysis(data, workload, ips, years)
            else:
                result = run_hybrid_powered_analysis(data, workload, irradiance, ips, area, years, False)
        for idx, row in data.iterrows():
            valid = bool(feasible.loc[idx])
            native = result.loc[idx].to_dict() if valid else {}
            total = native.get("total embodied carbon (kg CO2e)")
            components = {k: v for k, v in native.items() if "carbon" in k.lower() or "co2" in k.lower()}
            candidates.append({"device": row["Devices"], "power_mode": mode,
                               "native_latency_feasible": valid, "duty_cycle_percent": float(duty.loc[idx]),
                               "total_carbon_kgCO2e": float(total) if total is not None else None,
                               "monetary_cost_USD": native.get("total monetary cost ($)"),
                               "native_carbon_fields": components, "native_result": native})
        plt.close("all")
    candidates.sort(key=lambda x: (not x["native_latency_feasible"], x["total_carbon_kgCO2e"] or float("inf")))
    report = {"method": "MicroGreen Zenodo 19501837 v0, unchanged equations and constants", "scenario": config,
              "candidates": candidates,
              "field_semantics": {
                  "native_latency_feasible": "Processing time * IPS <= 1 second, exactly the author's filter.",
                  "native_carbon_fields": "Author fields retained verbatim. Board/panel/regulator/switch fields are manufacturing; capacitor and AA battery lifetime fields include modeled storage provisioning and replacement. The original simple model does not separate initial storage from replacement alone or add grid operation for AA cells.",
                  "total_carbon_kgCO2e": "The author's total embodied carbon field, including its modeled lifecycle storage budget.",
                  "monetary_cost_USD": "The author's component cost sum in USD; source constants unchanged."}}

    def clean(value):
        if isinstance(value, dict):
            return {str(k): clean(v) for k, v in value.items()}
        if isinstance(value, list):
            return [clean(v) for v in value]
        if hasattr(value, "item"):
            value = value.item()
        return None if isinstance(value, float) and not math.isfinite(value) else value
    return clean(report), output.getvalue()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    report, native_stdout = evaluate(json.loads(args.config.read_text(encoding="utf-8")))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    args.output.with_suffix(".native_stdout.txt").write_text(native_stdout, encoding="utf-8")
    for candidate in report["candidates"][:3]:
        print(candidate["device"], candidate["power_mode"], candidate["total_carbon_kgCO2e"])
