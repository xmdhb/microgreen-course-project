"""Idempotent UI-only repair. Does not change carbon/energy calculations."""
from pathlib import Path
import difflib
import hashlib
import json

root = Path(__file__).resolve().parents[1]
record = json.loads((root / "来源文件/selected_source.json").read_text(encoding="utf-8"))
original_root = root / record.get("relative_root", "来源文件/zenodo_v0_original/MicroGreen-main")
source = original_root / "framework/hybrid.py"
target = root / "MicroGreen/framework/hybrid.py"
original = source.read_bytes()
old = b'duty_cycle = row["battery duty cycle (%)"] + row["solar duty cycle (%)"]'
new = b'duty_cycle = row["hybrid duty cycle (%)"]  # UI independent of other modes'
assert original.count(old) == 2
patched = original.replace(old, new)
assert target.read_bytes() in [original, patched], "Working file has unrelated edits"
target.write_bytes(patched)
patch = "".join(difflib.unified_diff(original.decode().splitlines(True), patched.decode().splitlines(True), fromfile="zenodo_v0/framework/hybrid.py", tofile="MicroGreen/framework/hybrid.py"))
(root / "compatibility.patch").write_text(patch, encoding="utf-8")
report = {"file": "framework/hybrid.py", "original_sha256": hashlib.sha256(original).hexdigest(),
          "patched_sha256": hashlib.sha256(patched).hexdigest(),
          "reason": "Two unused plotting labels read columns created only when other power modes ran. Use the already-computed hybrid duty column so hybrid-only UI can run. Carbon equations, returned numeric fields and plotted data unchanged."}
(root / "compatibility.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps(report, ensure_ascii=False))
