"""Run an author's script and export its plotted values, without changing equations."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import random
import re
import runpy
import sys

import matplotlib
matplotlib.use("Agg")
from matplotlib.figure import Figure
import numpy as np
import pandas as pd
import polars as pl
import altair as alt


def serial(value):
    if isinstance(value, np.ndarray):
        return serial(value.tolist())
    if isinstance(value, np.generic):
        return serial(value.item())
    if isinstance(value, float) and not math.isfinite(value):
        return None if math.isnan(value) else ("Infinity" if value > 0 else "-Infinity")
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, (list, tuple)):
        return [serial(x) for x in value]
    if isinstance(value, dict):
        return {str(k): serial(v) for k, v in value.items()}
    return value


def dump(path, value):
    path.write_text(json.dumps(serial(value), ensure_ascii=False, indent=2, default=str, allow_nan=False), encoding="utf-8")


def figure_data(fig):
    axes = []
    for ax in fig.axes:
        item = {"title": ax.get_title(), "xlabel": ax.get_xlabel(), "ylabel": ax.get_ylabel(),
                "xscale": ax.get_xscale(), "yscale": ax.get_yscale(),
                "xticks": ax.get_xticks().tolist(), "yticks": ax.get_yticks().tolist(),
                "xticklabels": [t.get_text() for t in ax.get_xticklabels()],
                "yticklabels": [t.get_text() for t in ax.get_yticklabels()],
                "lines": [], "patches": [], "collections": [],
                "texts": [{"text": t.get_text(), "position": t.get_position()} for t in ax.texts]}
        for line in ax.lines:
            item["lines"].append({"label": line.get_label(), "x": serial(line.get_xdata()), "y": serial(line.get_ydata())})
        for patch in ax.patches:
            p = {"type": type(patch).__name__, "label": patch.get_label()}
            for name in ["x", "y", "width", "height"]:
                if hasattr(patch, "get_"+name):
                    p[name] = getattr(patch, "get_"+name)()
            for name in ["theta1", "theta2", "r", "center"]:
                if hasattr(patch, name):
                    p[name] = getattr(patch, name)
            item["patches"].append(p)
        for collection in ax.collections:
            c = {"type": type(collection).__name__, "label": collection.get_label()}
            if hasattr(collection, "get_offsets"):
                c["offsets"] = collection.get_offsets().tolist()
            if hasattr(collection, "get_segments"):
                c["segments"] = serial(collection.get_segments())
            item["collections"].append(c)
        legend = ax.get_legend()
        item["legend"] = [t.get_text() for t in legend.get_texts()] if legend else []
        axes.append(item)
    return {"size_inches": fig.get_size_inches().tolist(), "axes": axes}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--seed", type=int, default=20261209)
    parser.add_argument("script", type=Path)
    parser.add_argument("args", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    (output / "tables").mkdir(exist_ok=True)
    (output / "plots").mkdir(exist_ok=True)
    random.seed(args.seed)
    np.random.seed(args.seed)
    script = args.script.resolve()
    sys.path.insert(0, str(script.parent))
    sys.argv = [str(script), *args.args]
    dump(output / "invocation.json", {"script": str(script), "argv": sys.argv, "seed": args.seed,
                                     "python": sys.version, "executable": sys.executable})
    stage = Path(__file__).resolve().parents[1]
    source_files = [*sorted((stage / "MicroGreen/framework").glob("*.py")),
                    *sorted((stage / "MicroGreen/scripts").glob("*.py")),
                    stage / "MicroGreen/database/board_carbon.csv", stage / "MicroGreen/database/profiling_results.csv"]
    dump(output / "source_hashes.json", {str(p.relative_to(stage)): hashlib.sha256(p.read_bytes()).hexdigest() for p in source_files})
    original_savefig = Figure.savefig
    saved = []

    def savefig(fig, filename, *positional, **kwargs):
        result = original_savefig(fig, filename, *positional, **kwargs)
        if isinstance(filename, (str, Path)):
            stem = Path(filename).stem
            dump(output / "plots" / (stem + ".data.json"), figure_data(fig))
            original_savefig(fig, output / "plots" / (stem + ".png"), dpi=180, bbox_inches="tight", pad_inches=0.04)
            original_savefig(fig, output / "plots" / (stem + ".readable.pdf"), bbox_inches="tight", pad_inches=0.04)
            src = Path(filename)
            if src.exists():
                import shutil
                destination = output / "plots" / src.name
                if destination.resolve() != src.resolve():
                    shutil.copy2(src, destination)
                saved.append({"path": str(src), "copy": str(destination),
                              "sha256": hashlib.sha256(src.read_bytes()).hexdigest()})
        return result

    Figure.savefig = savefig
    original_chart_save = alt.Chart.save

    def chart_save(chart, filename, *positional, **kwargs):
        result = original_chart_save(chart, filename, *positional, **kwargs)
        if isinstance(filename, (str, Path)):
            import shutil
            stem = Path(filename).stem
            dump(output / "plots" / (stem + ".vega.json"), chart.to_dict())
            original_chart_save(chart, output / "plots" / (stem + ".png"), scale_factor=2)
            destination = output / "plots" / Path(filename).name
            shutil.copy2(filename, destination)
            saved.append({"path": str(filename), "copy": str(destination),
                          "sha256": hashlib.sha256(Path(filename).read_bytes()).hexdigest()})
        return result

    alt.Chart.save = chart_save
    try:
        values = runpy.run_path(str(script), run_name="__main__")
    finally:
        Figure.savefig = original_savefig
        alt.Chart.save = original_chart_save
        dump(output / "saved_figures.json", saved)
    arrays = {}
    def tables(name, value):
        safe_name = re.sub(r"[^A-Za-z0-9_.-]", "_", name)
        if isinstance(value, (pd.DataFrame, pd.Series)):
            value.to_csv(output / "tables" / (safe_name + ".csv"), index=True)
        elif isinstance(value, pl.DataFrame):
            value.write_csv(output / "tables" / (safe_name + ".csv"))
        elif isinstance(value, dict):
            for k, v in value.items():
                if isinstance(v, (dict, pd.DataFrame, pd.Series, pl.DataFrame)):
                    tables(name+"__"+str(k), v)

    for name, value in values.items():
        if name.startswith("_"):
            continue
        tables(name, value)
        if isinstance(value, np.ndarray) and value.size < 1000000:
            arrays[name] = value
        elif isinstance(value, (dict, list, tuple, str, int, float, bool)):
            try:
                encoded = json.dumps(serial(value))
                if len(encoded) < 5000000:
                    arrays[name] = serial(value)
            except (TypeError, ValueError):
                pass
    dump(output / "script_globals.json", arrays)
    print(f"Exported {len(saved)} native figures and numerical evidence to {output}")


if __name__ == "__main__":
    main()
