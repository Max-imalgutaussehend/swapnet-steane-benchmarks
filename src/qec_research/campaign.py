"""Validate archived job/shot provenance before combining measurements."""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from pathlib import Path

from .swapnet import output_qubit


def key(row: dict) -> tuple[int, str, int, int]:
    return row["layout"], row["basis"], row["rounds"], row["pattern"]


def load(folder: Path) -> tuple[dict, list[dict], dict, dict]:
    plan = json.loads((folder / "plan.json").read_text())
    actual = hashlib.sha256((folder / "circuits.qpy").read_bytes()).hexdigest()
    if actual != plan["circuit_sha256"]:
        raise ValueError("Native circuit archive does not match the recorded SHA-256")
    expected_order = [key(e) for e in plan["entries"]]
    expected_keys = set(expected_order)
    expected_design = {
        (layout, basis, rounds, pattern)
        for layout in (0, 1)
        for basis in ("z", "x")
        for rounds in range(4)
        for pattern in ((0, 7) if rounds == 0 else range(8))
    }
    if expected_keys != expected_design or len(expected_order) != len(expected_keys):
        raise ValueError("The archived plan does not contain the full 104-circuit design")
    merged, batches, jobs = {}, {}, []
    for path in sorted(folder.glob("counts_*.json")):
        label = path.stem.removeprefix("counts_")
        job = json.loads((folder / f"job_{label}.json").read_text())
        if job["state"] != "completed" or job["circuit_sha256"] != actual:
            raise ValueError(f"{label}: results are not from the completed planned job")
        order = job.get("circuit_order", list(range(len(expected_order))))
        if sorted(order) != list(range(len(expected_order))):
            raise ValueError(f"{label}: invalid publication permutation")
        rows = json.loads(path.read_text())
        if [key(r) for r in rows] != [expected_order[i] for i in order]:
            raise ValueError(f"{label}: results do not match the recorded publication order")
        batch = {}
        for row in rows:
            n = row["shots"]
            if n != job["shots_per_circuit"] or not isinstance(n, int) or n < 2:
                raise ValueError(f"{label}: invalid shot count")
            if sum(row["joint_counts"].values()) != n:
                raise ValueError(f"{label}: joint counts do not sum to the shot count")
            successes = 0
            for bits, count in row["joint_counts"].items():
                syn, out = bits.split(":")
                if (
                    set(syn + out) - {"0", "1"}
                    or len(out) != 3
                    or len(syn) != max(1, row["rounds"])
                    or not isinstance(count, int)
                    or count <= 0
                ):
                    raise ValueError(f"{label}: invalid joint measurement")
                q = output_qubit(int(syn, 2), row["rounds"]) if row["rounds"] else 0
                successes += count * (not ((int(out, 2) >> q) & 1))
            if successes != row["successes"]:
                raise ValueError(
                    f"{label}: output selection does not reproduce the archived success count"
                )
            k = key(row)
            batch[k] = row
            if k not in merged:
                merged[k] = {**row, "shots": 0, "joint_counts": Counter()}
            merged[k]["shots"] += n
            merged[k]["joint_counts"].update(row["joint_counts"])
        batches[label] = batch
        jobs.append(job)
    if not batches or len({j["job_id"] for j in jobs}) != len(jobs):
        raise ValueError("Missing results or duplicate IBM job identity")
    return plan, jobs, merged, batches


def verify_manifest(root: Path) -> int:
    manifest = json.loads((root / "results" / "manifest.json").read_text())
    for name, expected in manifest["sha256"].items():
        actual = hashlib.sha256((root / name).read_bytes()).hexdigest()
        if actual != expected:
            raise ValueError(f"Archive checksum mismatch: {name}")
    return len(manifest["sha256"])
