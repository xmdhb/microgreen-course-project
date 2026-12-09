"""Run appendix experiments, retain every failure, return nonzero if any fail."""
import argparse
import datetime as dt
import json
from pathlib import Path
import shutil
import sys
from tools.run_capture import run

ROOT = Path(__file__).resolve().parent
JOBS = [
    (3, "fig03", "scripts/carbon_component_composition_plotter.py", [], {"input": "database/board_carbon.csv", "metric": "component carbon divided by row sum of all carbon components"}),
    (5, "fig05", "scripts/characterization_fig.py", [], {"input": "database/profiling_results.csv", "units": "ms and mJ per inference"}),
    (6, "fig06", "scripts/overall_eval_carbon.py", ["--lifetime-years", "1", "--solar-panel-area-cap", "611"], {"workloads": ["kws-s", "kws-l", "ppd-s", "ppd-l"], "lifetime_years": 1, "power_mode": "hybrid", "irradiance_uW_cm2": [200,10000,40000], "area_cap_cm2": 611, "IPS_grids": "kws: arange(0.1,15,0.01); ppd-s: arange(0.1,15,0.1); ppd-l: arange(0.1,30,0.1)"}),
    (7, "fig07", "scripts/overall_eval_energy.py", [], {"workloads": ["kws-s", "kws-l", "ppd-s", "ppd-l"], "IPS_grids": "same as fig06", "rank_basis": "mJ per inference times IPS, latency filter"}),
    (8, "fig08", "framework/main.py", ["--workload", "kws-l", "--solar-plot"], {"workload": "kws-l", "ips": 1, "lifetime_years": 1, "power_mode": "solar only", "irradiance_uW_cm2": [50,60000], "curve": "arange(10,90000,10)", "area_cap_cm2": None}),
    (9, "fig09", "framework/main.py", ["--workload", "kws-s", "--battery-plot"], {"workload": "kws-s", "ips": [0.1,10], "lifetime_years": 5, "power_mode": "AA battery only"}),
    (10, "fig10", "scripts/network_plot.py", [], {"workload": "ppd-s", "ips": 10/60, "lifetime_years": 2, "power_mode": "AA energy/carbon conversion", "network": "BLE", "batch_minutes": 10, "result_bytes": 4, "raw_bytes": 9216}),
    (11, "fig11", "framework/main.py", ["--workload", "kws-l", "--lifetime-plot"], {"workload": "kws-l", "ips": 6, "native_analysis_horizon_years": 5, "plotted_years": "arange(0,3,0.005)", "irradiance_uW_cm2": 400, "area_cap_cm2": 275}),
    (14, "fig14_simulate", "framework/heterogeneousDeployment.py", [], {"ips": 6, "simulation_seconds": 86400, "visitor_traces": "three archived pickle files", "solar_peak_uW_cm2": [5000,10000,50000], "panel_cm2": [0,74.58,304,611,"average-energy-sized solar"], "hardware": "Coral, image capture + PPD + visitor-triggered YOLO + hourly LoRa"}),
    (14, "fig14_plot", "scripts/case_study_plot.py", [], {"deployment_months": 48, "days_per_month": 30, "homogeneous_definition": "3 * max(location carbon), per strategy", "heterogeneous_definition": "sum over locations of minimum candidate carbon"}),
]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--figures", default="3,5,6,7,8,9,10,11,14")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    requested = {int(x) for x in args.figures.split(",")}
    output = args.output.resolve() if args.output else ROOT / "results" / dt.datetime.now().strftime("run_%Y%m%d_%H%M%S")
    output.mkdir(parents=True, exist_ok=False)
    records = []
    for figure, label, script, extra, settings in JOBS:
        if figure not in requested:
            continue
        command = [sys.executable, str(ROOT / "tools/execute_figure.py"), "--output", str(output / label), script, *extra]
        code = run(command, ROOT / "MicroGreen", output / "logs" / label, {"figure": figure, "settings": settings})
        records.append({"figure": figure, "label": label, "exit_code": code, "settings": settings})
        if label == "fig06" and code == 0:
            shutil.copytree(ROOT / "MicroGreen/intermediate_results", output / label / "native_intermediate_results")
        (output / "suite.json").write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")
    failures = [x for x in records if x["exit_code"]]
    print(f"Completed {len(records)} script calls; failures: {len(failures)}; evidence: {output}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
