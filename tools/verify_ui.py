"""Exercise real Streamlit widgets and exported plot data using AppTest."""
import argparse
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "MicroGreen/framework"))
from tools.execute_figure import dump, figure_data
import streamlit as st
from streamlit.testing.v1 import AppTest


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    os.chdir(ROOT / "MicroGreen")
    original_pyplot = st.pyplot
    rendered = []
    phase = "initial"

    def pyplot(fig=None, *a, **kw):
        if fig is not None:
            index = len(rendered)
            path = out / f"{phase}_{index:02d}"
            dump(path.with_suffix(".data.json"), figure_data(fig))
            fig.savefig(path.with_suffix(".png"), dpi=120, bbox_inches="tight")
            rendered.append({"phase": phase, "data": str(path.with_suffix(".data.json")), "image": str(path.with_suffix(".png"))})
        return original_pyplot(fig, *a, **kw)

    st.pyplot = pyplot
    snapshots = []

    def snapshot(at, name):
        item = {"phase": name, "exceptions": [x.message for x in at.exception],
                "checkboxes": [{"label": x.label, "value": x.value} for x in at.checkbox],
                "selectboxes": [{"label": x.label, "value": x.value} for x in at.selectbox],
                "sliders": [{"label": x.label, "value": x.value} for x in at.slider],
                "subheaders": [x.value for x in at.subheader],
                "plots": [x for x in rendered if x["phase"] == name]}
        snapshots.append(item)
        dump(out / "ui_results.json", snapshots)
        if item["exceptions"]:
            raise AssertionError(f"UI exception during {name}: {item['exceptions']}")
        if not item["plots"]:
            raise AssertionError("UI rendered no plot")

    try:
        at = AppTest.from_file(str(ROOT / "MicroGreen/framework/main.py"), default_timeout=45).run()
        snapshot(at, phase)
        phase = "solar_outdoor"
        at.checkbox[0].set_value(True)
        at.checkbox[1].set_value(False)
        at.checkbox[2].set_value(False)
        at.selectbox[0].set_value("kws-l")
        for slider in at.slider:
            if slider.label == "Inferences Per Second": slider.set_value(1.0)
            elif slider.label == "Deployment Lifetime (Years)": slider.set_value(1.0)
            elif slider.label == "Irradiance (uW/cm²)": slider.set_value(60000)
        at.run()
        snapshot(at, phase)
        # Exact UI bars must agree with the graph-8 native totals and ordering.
        data = json.loads(Path(snapshots[-1]["plots"][0]["data"]).read_text(encoding="utf-8"))
        bars = data["axes"][0]["patches"]
        totals = {}
        for bar in bars:
            if bar["type"] == "Rectangle":
                x = round(bar["x"] + bar["width"]/2)
                totals[x] = totals.get(x, 0) + bar["height"]
        labels = data["axes"][0]["xticklabels"]
        measured = {labels[i]: v for i,v in totals.items()}
        assert abs(measured["rp2350"] - 0.5856640582464137) < 1e-10
        assert abs(measured["nxprt1176+TPU"] - 1.3130353919881366) < 1e-10
        dump(out / "solar_output_check.json", {"actual_bars_kgCO2e": measured, "checks_passed": True})
        phase = "hybrid_only"
        at.checkbox[0].set_value(False)
        at.checkbox[1].set_value(False)
        at.checkbox[2].set_value(True)
        at.selectbox[0].set_value("kws-s")
        at.run()
        for slider in at.slider:
            if slider.label == "Inferences Per Second": slider.set_value(10.0)
            elif slider.label == "Deployment Lifetime (Years)": slider.set_value(5.0)
            elif slider.label == "Irradiance (uW/cm²)": slider.set_value(400)
            elif slider.label == "Max Solar Panel Area (cm²)": slider.set_value(275)
        at.run()
        snapshot(at, phase)
    finally:
        st.pyplot = original_pyplot
        dump(out / "ui_results.json", snapshots)
    print(f"Verified {len(snapshots)} UI states and actual graph-8 numeric output: {out}")


if __name__ == "__main__":
    main()
