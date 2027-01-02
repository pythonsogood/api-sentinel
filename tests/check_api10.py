"""Verify API-10 examples and reference evidence with the PoC Python environment."""

import json
from copy import deepcopy
from pathlib import Path

import yaml
from jsonschema import Draft202012Validator
from yaml.events import AliasEvent
from yaml.nodes import MappingNode

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples/consumers"


class InvalidManifest(ValueError):
	pass


class ManifestLoader(yaml.SafeLoader):
	def compose_node(self, parent, index):
		if self.check_event(AliasEvent):
			raise InvalidManifest("yaml-alias")
		return super().compose_node(parent, index)

	def construct_mapping(self, node, deep=False):
		if not isinstance(node, MappingNode):
			return super().construct_mapping(node, deep=deep)
		result = {}
		for key_node, value_node in node.value:
			key = self.construct_object(key_node, deep=deep)
			if not isinstance(key, str):
				raise InvalidManifest("yaml-key-type")
			if key in result:
				raise InvalidManifest("duplicate-yaml-key")
			result[key] = self.construct_object(value_node, deep=deep)
		return result


def load_manifest(text):
	try:
		return yaml.load(text, Loader=ManifestLoader)
	except yaml.YAMLError as error:
		raise InvalidManifest("yaml-syntax") from error


def require_unique(items, error):
	seen = set()
	for item in items:
		if item in seen:
			raise InvalidManifest(error)
		seen.add(item)


def validate_batch(manifests, validator):
	for manifest in manifests.values():
		error = next(validator.iter_errors(manifest), None)
		if error is not None:
			path = "".join(f"/{part}" for part in error.absolute_path) or "/"
			raise InvalidManifest(f"schema:{path}:{error.validator}")
		# JSON Schema considers 1.0 integral; the YAML contract requires an integer.
		if type(manifest["version"]) is not int:
			raise InvalidManifest("version-scalar-type")
		operations = manifest.get("dependencies", [])
		require_unique(((op["method"], op["path"]) for op in operations), "duplicate-operation")
		for op in operations:
			require_unique(
				((r["status"], r["media_type"]) for r in op.get("responses", [])),
				"duplicate-response",
			)
	require_unique(((m["provider"], m["consumer"]) for m in manifests.values()), "duplicate-identity")


def case_inputs(case, examples):
	if "inputs" not in case:
		return None
	manifests = {}
	for source, spec in case["inputs"].items():
		if "yaml" in spec:
			manifests[source] = load_manifest(spec["yaml"])
			continue
		manifest = examples[spec["example"]]
		if "edits" in spec:
			manifest = deepcopy(manifest)
		for address, *value in spec.get("edits", []):
			*parents, key = address
			target = manifest
			for part in parents:
				target = target[part]
			if not value:
				del target[key]
			elif key == "-":
				target.append(value[0])
			else:
				target[key] = value[0]
		manifests[source] = manifest
	return manifests


def removed_target(snapshots, target):
	"""Membership in normalized API-9-style locations, not an OpenAPI diff."""
	method, path, *field = target
	operation = f"{method} {path}"
	baseline, revision = snapshots["baseline"], snapshots["revision"]
	if not field:
		return operation in baseline and operation not in revision
	return (
		operation in revision  # An operation removal subsumes all its fields.
		and field in baseline.get(operation, [])
		and field not in revision[operation]
	)


def match_removal(manifest, target):
	method, path, *field = target
	operations = manifest.get("dependencies")
	if operations is None:
		return "Unknown impact", "/provider"
	freshness = manifest.get("freshness", "unknown")
	direct = "Confirmed dependency match" if freshness == "current" else "Potential impact"
	for i, op in enumerate(operations):
		if (op["method"].lower(), op["path"]) != (method, path):
			continue
		location = f"/dependencies/{i}"
		if not field:
			return direct, location
		if "responses" not in op:
			return "Potential impact", location
		status, media_type, removed = field
		for j, response in enumerate(op["responses"]):
			if (response["status"], response["media_type"]) != (status, media_type):
				continue
			for k, declared in enumerate(response["fields"]):
				if declared == removed or declared.startswith(removed + "/"):
					return direct, f"{location}/responses/{j}/fields/{k}"
	return "No recorded match", None


def reference_evidence(manifests, provider, snapshots, target):
	if manifests is None:
		return {"state": "no-input"}
	if not manifests:
		return {"state": "empty-input", "diagnostics": ["empty-input"]}
	diagnostics = []
	matches = {}
	selected = False
	for source, manifest in manifests.items():
		if manifest["provider"] != provider:
			diagnostics.append(f"wrong-provider:{source}:{manifest['provider']}")
			continue
		selected = True
		freshness = manifest.get("freshness", "unknown")
		if freshness == "stale":
			diagnostics.append(f"stale:{source}")
		if removed_target(snapshots, target):
			label, witness = match_removal(manifest, target)
			matches[manifest["consumer"]] = [label, manifest.get("coverage", "unknown"), freshness, source, witness]
	return {
		"state": "selected" if selected else "no-selected-provider",
		"diagnostics": diagnostics,
		"matches": matches,
	}


def main():
	schema = json.loads((ROOT / "schemas/consumer-manifest.v1.schema.json").read_text(encoding="utf-8"))
	Draft202012Validator.check_schema(schema)
	validator = Draft202012Validator(schema)
	print("Draft 2020-12 schema: valid")

	fixture = json.loads((ROOT / "tests/fixtures/api-10.json").read_text(encoding="utf-8"))
	examples = {
		name: load_manifest((EXAMPLES / f"{name}.yaml").read_text(encoding="utf-8")) for name in fixture["examples"]
	}
	validate_batch(examples, validator)
	print(f"YAML examples: {len(examples)} valid")

	cases = fixture["cases"]
	require_unique((case["id"] for case in cases), "duplicate-case-id")
	counts = {"validation": 0, "evidence": 0}
	failures = 0
	for case in cases:
		kind = case["kind"]
		try:
			manifests = case_inputs(case, examples)
			if manifests is not None:
				validate_batch(manifests, validator)
		except InvalidManifest as error:
			actual = {"error": str(error)}
		else:
			actual = (
				reference_evidence(
					manifests,
					fixture["provider"],
					fixture["snapshots"],
					case.get("target", fixture["target"]),
				)
				if kind == "evidence"
				else {"valid": True}
			)
		if actual == case["expected"]:
			counts[kind] += 1
			print(f"PASS {case['id']}")
		else:
			failures += 1
			print(f"FAIL {case['id']}: expected {case['expected']!r}, got {actual!r}")
	print(
		f"{counts['validation']} validation cases and {counts['evidence']} reference evidence cases passed; {failures} failed"
	)
	return 1 if failures else 0


if __name__ == "__main__":
	raise SystemExit(main())
