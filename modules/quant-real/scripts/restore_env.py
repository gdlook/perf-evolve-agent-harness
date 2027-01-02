#!/usr/bin/env python3
import os
import sys

import yaml

sys.path.insert(0, os.path.dirname(__file__))
from common import dry_run, module_root, write_json
from workload import load_dataset, load_manifest


def block(detail: str) -> None:
    write_json("env.json", {"ok": False, "error_class": "ENV_DRIFT", "detail": detail})
    raise SystemExit(1)


try:
    manifest = load_manifest()
except Exception as exc:
    block(f"invalid snapshot manifest: {exc}")

with open(os.path.join(module_root(), "baseline.yaml"), encoding="utf-8") as fh:
    baseline = yaml.safe_load(fh) or {}
snap = baseline.get("data_snapshot") or {}

if manifest.get("snapshot_id") != snap.get("snapshot_id"):
    block(f"snapshot_id mismatch: manifest={manifest.get('snapshot_id')} baseline={snap.get('snapshot_id')}")
if str(manifest.get("as_of")) != str(snap.get("as_of")):
    block(f"as_of mismatch: manifest={manifest.get('as_of')} baseline={snap.get('as_of')}")
if manifest.get("adjustment") != snap.get("adjustment"):
    block(f"adjustment mismatch: manifest={manifest.get('adjustment')} baseline={snap.get('adjustment')}")
if manifest.get("source_file") != snap.get("source_file"):
    block("source_file mismatch between manifest and baseline")
if manifest.get("source_file_sha256") != snap.get("source_file_sha256"):
    block("source_file_sha256 mismatch between manifest and baseline")

entries = manifest.get("symbols") or []
if len(entries) != 1:
    block(f"expected exactly one snapshot symbol, got {len(entries)}")
entry = entries[0]
if entry.get("code") != snap.get("symbol"):
    block(f"symbol mismatch: manifest={entry.get('code')} baseline={snap.get('symbol')}")
if entry.get("file") != snap.get("file"):
    block(f"slice file mismatch: manifest={entry.get('file')} baseline={snap.get('file')}")
if entry.get("sha256") != snap.get("slice_sha256"):
    block("slice sha256 mismatch between manifest and baseline")
if entry.get("source_file_sha256") != snap.get("source_file_sha256"):
    block("entry source_file_sha256 mismatch between manifest and baseline")
if entry.get("bars") != snap.get("bars"):
    block(f"bar count mismatch: manifest={entry.get('bars')} baseline={snap.get('bars')}")
if str(entry.get("start")) != str(snap.get("start")) or str(entry.get("end")) != str(snap.get("end")):
    block("date range mismatch between manifest and baseline")

try:
    dataset = load_dataset()
except Exception as exc:
    block(f"snapshot load failed: {exc}")
if dataset["data_sha256"] != entry["sha256"]:
    block("snapshot slice checksum mismatch")
if dataset["data_sha256"] != snap["slice_sha256"]:
    block("snapshot slice checksum mismatch with baseline")
if len(dataset["closes"]) != snap["bars"]:
    block(f"loaded bar count {len(dataset['closes'])} != baseline {snap['bars']}")
if str(dataset["dates"][0]) != str(snap["start"]) or str(dataset["dates"][-1]) != str(snap["end"]):
    block("loaded date range does not match baseline")
if dataset["dates"][-1] != manifest.get("as_of"):
    block("last bar date does not match snapshot as_of")
if any(b <= a for a, b in zip(dataset["dates"], dataset["dates"][1:])):
    block("snapshot dates are not strictly increasing")
if any(price <= 0 for price in dataset["opens"] + dataset["closes"]):
    block("snapshot contains non-positive prices")

write_json("env.json", {
    "ok": True,
    "dry_run": dry_run(),
    "snapshot_id": manifest["snapshot_id"],
    "as_of": manifest["as_of"],
    "symbol": entry["code"],
    "name": entry.get("name"),
    "bars": len(dataset["closes"]),
    "start": dataset["dates"][0],
    "end": dataset["dates"][-1],
    "adjustment": manifest.get("adjustment"),
    "data_sha256": dataset["data_sha256"],
    "source_file_sha256": manifest.get("source_file_sha256"),
    "baseline": "modules/quant-real/baseline.yaml",
    "code_level_restore": True,
})
