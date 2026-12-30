"""Run with the PoC Python environment. Pass the PoC repository directory."""

import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from openapi_spec_validator import validate

root = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(root))
import main as poc

cases = json.loads(Path(__file__).with_name("fixtures").joinpath("api-9.json").read_text())
checked = 0
with TemporaryDirectory() as folder:
	for case in cases:
		for side in ("baseline", "revision"):
			validate(case[side])
		if not case["poc_check"]:
			continue
		files = []
		for side in ("baseline", "revision"):
			path = Path(folder, side + ".json")
			path.write_text(json.dumps(case[side]))
			files.append(path)
		try:
			findings = poc.compare_contracts(*(poc.load_contract(p) for p in files))
		except poc.AnalysisError as error:
			if case["expected"] != "Incomplete" or "unsupported" not in str(error).lower():
				raise
		else:
			labels = [f.classification for f in findings]
			expected = [] if case["expected"] == "NoChange" else [case["expected"]]
			if labels != expected:
				raise AssertionError((case["id"], labels, expected))
			for finding in findings:
				if case["property_path"] and (
					finding.property_path != case["property_path"] or finding.direction != case["direction"]
				):
					raise AssertionError((case["id"], finding))
		checked += 1
print(f"{len(cases)} valid pairs, {checked} PoC checks passed, {len(cases) - checked} target-only cases")
