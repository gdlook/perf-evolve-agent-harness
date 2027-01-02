#!/usr/bin/env python3
"""Build a fixed snapshot slice from a quant1x RawData directory.

Reads day/<prefix>/<symbol>.csv, takes the last --bars rows, validates date
ordering and positive prices, writes the slice and a manifest with sha256
digests. The raw directory is never modified.
"""
import argparse
import csv
import hashlib
import json
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from common import module_root

REQUIRED_PREFIX = ("date", "open", "close", "high", "low", "volume", "amount")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def write_manifest_raw(path: str, payload: dict) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as fh:
        fh.write((json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))


def main() -> None:
    parser = argparse.ArgumentParser(description="Freeze a fixed daily-bar snapshot slice")
    parser.add_argument("--raw-root", required=True, help="quant1x RawData root, e.g. D:/RawData")
    parser.add_argument("--symbol", default="sh600000")
    parser.add_argument("--bars", type=int, default=1024)
    parser.add_argument("--manifest", default=os.path.join(module_root(), "data", "snapshot_manifest.json"))
    parser.add_argument("--out-dir", default=os.path.join(module_root(), "data", "snapshot"))
    args = parser.parse_args()

    code = args.symbol
    source = os.path.join(args.raw_root, "day", code[:5], f"{code}.csv")
    if not os.path.isfile(source):
        raise SystemExit(f"missing source file: {source}")
    raw = open(source, "rb").read()
    lines = raw.decode("utf-8").splitlines()
    if len(lines) < 2:
        raise SystemExit(f"empty source file: {source}")
    header = lines[0]
    columns = [c.strip() for c in header.split(",")]
    if tuple(columns[:7]) != REQUIRED_PREFIX:
        raise SystemExit(f"unexpected header: {header}")
    data = lines[1:]
    if len(data) < args.bars:
        raise SystemExit(f"source has {len(data)} bars, fewer than requested {args.bars}")
    slice_lines = data[-args.bars:]

    previous = None
    start = None
    end = None
    for line in slice_lines:
        parts = line.split(",")
        if len(parts) != len(columns):
            raise SystemExit("malformed row in source")
        date, open_p, close_p = parts[0], float(parts[1]), float(parts[2])
        if previous is not None and date <= previous:
            raise SystemExit(f"dates must be strictly increasing: {previous} -> {date}")
        if open_p <= 0 or close_p <= 0:
            raise SystemExit(f"non-positive price at {date}")
        previous = date
        start = start or date
        end = date

    slice_bytes = (header + "\n" + "\n".join(slice_lines) + "\n").encode("utf-8")
    os.makedirs(args.out_dir, exist_ok=True)
    out_path = os.path.abspath(os.path.join(args.out_dir, f"{code}.csv"))
    with open(out_path, "wb") as fh:
        fh.write(slice_bytes)
    try:
        rel_file = os.path.relpath(out_path, module_root()).replace("\\", "/")
    except ValueError:
        rel_file = out_path.replace("\\", "/")

    name = None
    securities = os.path.join(args.raw_root, "meta", "securities.csv")
    if os.path.isfile(securities):
        with open(securities, encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                if row.get("Code") == code:
                    name = row.get("Name")
                    break

    source_sha = sha256_bytes(raw)
    manifest = {
        "snapshot_id": f"rawdata-{end}",
        "as_of": end,
        "source": "quant1x RawData day bars (front-adjusted qfq)",
        "raw_root": args.raw_root.replace("\\", "/"),
        "adjustment": "qfq",
        "source_file": source.replace("\\", "/"),
        "source_file_sha256": source_sha,
        "symbols": [{
            "code": code,
            "name": name,
            "file": rel_file,
            "sha256": sha256_bytes(slice_bytes),
            "bars": len(slice_lines),
            "start": start,
            "end": end,
            "source_file_sha256": source_sha,
        }],
        "generator": "modules/quant-real/scripts/build_snapshot.py",
    }
    manifest_path = os.path.abspath(args.manifest)
    write_manifest_raw(manifest_path, manifest)
    print(json.dumps({
        "manifest": manifest_path,
        "slice": out_path,
        "sha256": manifest["symbols"][0]["sha256"],
        "source_file_sha256": source_sha,
        "symbol": code,
        "bars": len(slice_lines),
        "start": start,
        "end": end,
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
