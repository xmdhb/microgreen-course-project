"""Set the original case-study slider value explicitly, retaining its equations."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import streamlit as st
from tools.execute_figure import main as execute

parser = argparse.ArgumentParser()
parser.add_argument("--months", type=int, required=True, choices=range(1,61))
parser.add_argument("--output", type=Path, required=True)
args = parser.parse_args()
output = args.output.resolve()
output.mkdir(parents=True, exist_ok=False)
(output / "explicit_period.json").write_text(json.dumps({"deployment_months": args.months, "method": "Original Streamlit slider value supplied by a CLI adapter; no formula edits"}), encoding="utf-8")
original_slider = st.slider

def slider(label, *a, **kw):
    return args.months if label == "Deployment Months" else original_slider(label, *a, **kw)

st.slider = slider
sys.argv = ["execute_figure.py", "--output", str(output), str(ROOT / "MicroGreen/scripts/case_study_plot.py")]
try:
    execute()
finally:
    st.slider = original_slider
