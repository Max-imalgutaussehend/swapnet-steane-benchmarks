"""Prepare, submit and retrieve a bounded personal Open Plan experiment.

Plan and fetch are read-only against IBM. Submit is the sole QPU-consuming step.
It requires --execute, a matching validated QPY digest, a verified personal Open
Plan instance and a fresh usage check. No global account changes or paid fallback.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
import warnings
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
from qiskit import QuantumCircuit, QuantumRegister, qpy
from qiskit.transpiler.preset_passmanagers import generate_preset_pass_manager
from qiskit_aer import AerSimulator
from qiskit_ibm_runtime import QiskitRuntimeService, SamplerV2

from .swapnet import build, joint_reference, output_qubit

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_FOLDER = ROOT / "results" / "swapnet_pilot"
AUTHORIZED_RU = 4.396453
SEED = 47


def now() -> str:
    return datetime.now(UTC).isoformat()


def write(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(data, indent=2, default=str) + "\n")
    temp.replace(path)


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def service() -> QiskitRuntimeService:
    profile = os.environ.get("QEC_IBM_PROFILE")
    if not profile:
        raise RuntimeError("Set QEC_IBM_PROFILE to the name of a saved Open Plan account")
    warnings.filterwarnings("ignore", category=UserWarning, module="qiskit_ibm_runtime")
    logging.getLogger("qiskit_ibm_runtime").setLevel(logging.ERROR)
    svc = QiskitRuntimeService(name=profile)
    active = next(i for i in svc.instances() if i["crn"] == svc.active_instance())
    if active["plan"] != "open":
        raise RuntimeError("The personal account's active instance is not Open Plan")
    return svc


def budget(svc: QiskitRuntimeService) -> dict:
    usage = svc.usage()
    # Omit account/instance identifiers from the shareable research artifacts.
    return {k: v for k, v in usage.items() if k.startswith("usage_")}


def layouts(backend) -> list[list[int]]:
    """Two disjoint connected four-qubit regions with low calibration errors.

    Selection uses calibration only, never experiment outcomes. The ancilla is
    placed on a highest-degree vertex in each chosen region. No optimality claim.
    """
    edges = backend.coupling_map.get_edges()
    neighbors = {q: set() for q in range(backend.num_qubits)}
    for a, b in edges:
        neighbors[a].add(b)
        neighbors[b].add(a)
    candidates = {frozenset([q]) for q in neighbors}
    for _ in range(3):
        candidates = {
            region | {q} for region in candidates for a in region for q in neighbors[a] - region
        }

    def score(region):
        readout = [backend.target["measure"][(q,)].error or 0 for q in region]
        two_q = []
        for a in region:
            for b in neighbors[a] & region:
                prop = backend.target["cz"].get((a, b))
                if prop is None:
                    prop = backend.target["cz"].get((b, a))
                if prop is not None:
                    two_q.append(prop.error or 0)
        return float(np.mean(readout) + 10 * np.mean(two_q)), tuple(sorted(region))

    selected, used = [], set()
    for region in sorted(candidates, key=score):
        if used & region:
            continue
        anc = min(region, key=lambda q: (-len(neighbors[q] & region), q))
        selected.append(sorted(region - {anc}) + [anc])
        used.update(region)
        if len(selected) == 2:
            return selected
    raise RuntimeError("Cannot find two disjoint connected layouts")


def compact(circuit: QuantumCircuit) -> QuantumCircuit:
    """Drop idle hardware qubits while preserving control-flow argument mapping."""
    used = sorted({circuit.find_bit(q).index for inst in circuit for q in inst.qubits})
    index = {q: k for k, q in enumerate(used)}
    reduced = QuantumCircuit(QuantumRegister(len(used), "compact"), *circuit.cregs)
    for inst in circuit:
        reduced.append(
            inst.operation,
            [reduced.qubits[index[circuit.find_bit(q).index]] for q in inst.qubits],
            list(inst.clbits),
        )
    reduced.metadata = circuit.metadata
    return reduced


def validate_control_flow(circuit: QuantumCircuit, conditional: bool = False) -> None:
    """Reject documented IBM restrictions before a QPU-consuming submission."""
    for inst in circuit:
        name = inst.operation.name
        if conditional and name in ("measure", "measure_2", "reset", "if_else"):
            raise ValueError(f"IBM does not support {name} inside a conditional")
        blocks = getattr(inst.operation, "blocks", ())
        if blocks:
            if name != "if_else":
                raise ValueError(f"Unsupported hardware control flow: {name}")
            for block in blocks:
                validate_control_flow(block, conditional=True)


def resources(circuit, backend, physical=None) -> tuple[Counter, float]:
    """Worst-path operation counts and conservative SERIAL duration estimate.

    This is not scheduled execution time. Add a 10us heuristic per feedforward
    operation and count all gates serially, even those executable in parallel.
    """
    physical = list(range(circuit.num_qubits)) if physical is None else physical
    counts, seconds = Counter(), 0.0
    for inst in circuit:
        name = inst.operation.name
        args = [physical[circuit.find_bit(q).index] for q in inst.qubits]
        if name == "barrier":
            continue
        blocks = getattr(inst.operation, "blocks", ())
        if blocks:
            variants = [resources(b, backend, args) for b in blocks]
            branch, duration = max(variants, key=lambda x: x[1])
            counts.update(branch)
            counts["if_else"] += 1
            seconds += duration + 10e-6
        else:
            counts[name] += 1
            if name in backend.target:
                prop = backend.target[name].get(tuple(args))
                if prop is not None:
                    seconds += prop.duration or 0.0
    return counts, seconds


def _joint_counts(counts, rounds):
    out = {}
    for bits, count in counts.items():
        if rounds:
            syn, data = bits.split()
            key = int(syn, 2), int(data, 2)
        else:
            key = 0, int(bits, 2)
        out[key] = count
    return out


def plan(folder: Path, backend_name: str | None) -> None:
    if (folder / "plan.json").exists():
        raise FileExistsError("Plan already exists; choose a fresh folder")
    svc = service()
    backend = (
        svc.backend(backend_name)
        if backend_name
        else svc.least_busy(operational=True, simulator=False)
    )
    if "dynamic_circuits" not in backend.configuration().supported_features:
        raise RuntimeError("This experiment requires dynamic-circuit support")
    selected = layouts(backend)
    folder.mkdir(parents=True, exist_ok=True)
    entries, circuits = [], []
    for layout_id, initial in enumerate(selected):
        pm = generate_preset_pass_manager(
            backend=backend,
            optimization_level=3,
            initial_layout=initial,
            seed_transpiler=SEED,
        )
        for basis in ("z", "x"):
            # Two all-equal baseline patterns suffice for a one-copy mixed state.
            for rounds in range(4):
                patterns = (0, 7) if rounds == 0 else range(8)
                for pattern in patterns:
                    original = build(pattern, basis, rounds)
                    isa = pm.run(original)
                    validate_control_flow(isa)
                    counts, duration = resources(isa, backend)
                    entry = dict(
                        original.metadata,
                        layout=layout_id,
                        initial_layout=initial,
                        native_operations=dict(counts),
                        serial_duration_s=duration,
                        active_qubits=compact(isa).num_qubits,
                    )
                    entries.append(entry)
                    circuits.append(isa)
    # Validate exactly the native circuits that will be submitted, including routing
    # and final physical-to-classical measurement mapping, with an independent reference.
    sim = AerSimulator(method="matrix_product_state", max_parallel_threads=2)
    shots = 4096
    simulated = sim.run(
        [compact(c) for c in circuits], shots=shots, seed_simulator=SEED
    ).result()
    for i, entry in enumerate(entries):
        expected = joint_reference(entry["pattern"], entry["basis"], entry["rounds"])
        observed = _joint_counts(simulated.get_counts(i), entry["rounds"])
        if not set(observed) <= set(expected):
            raise RuntimeError(f"Native-circuit check: unexpected outcomes at {i}")
        for key, prob in expected.items():
            sigma = np.sqrt(prob * (1 - prob) / shots)
            if abs(observed.get(key, 0) / shots - prob) > 7 * sigma + 1 / shots:
                raise RuntimeError(f"Native-circuit distribution check failed at {i}, {key}")
        entry["ideal_native_check"] = True
    circuit_file = folder / "circuits.qpy"
    with circuit_file.open("wb") as handle:
        qpy.dump(circuits, handle)
    # Save the calibration used for reproducible selection and resource accounting.
    write(folder / "calibration.json", backend.properties().to_dict())
    report = {
        "created": now(),
        "profile": "personal-open-plan",
        "plan": "open",
        "authorized_ru": AUTHORIZED_RU,
        "backend": backend.name,
        "instance_sha256": hashlib.sha256(svc.active_instance().encode()).hexdigest(),
        "budget_before": budget(svc),
        "layouts": selected,
        "seed_transpiler": SEED,
        "rep_delay_s": backend.configuration().default_rep_delay,
        "circuit_sha256": digest(circuit_file),
        "entries": entries,
        "validation_shots_per_native_circuit": shots,
        "estimate_note": "Serial gate durations + default repetition delay; heuristic overhead, not a billing quote",
    }
    write(folder / "plan.json", report)
    print(json.dumps({k: report[k] for k in ("backend", "layouts", "budget_before")}, indent=2))
    print(f"Validated {len(entries)} native circuits; plan: {folder}", flush=True)


def submit(folder: Path, label: str, shots: int, max_seconds: int, execute: bool) -> None:
    report = json.loads((folder / "plan.json").read_text())
    path = folder / f"job_{label}.json"
    if path.exists():
        raise FileExistsError(f"{path} already exists: refuse duplicate submission")
    if digest(folder / "circuits.qpy") != report["circuit_sha256"]:
        raise RuntimeError("Circuit digest changed")
    if not all(e["ideal_native_check"] for e in report["entries"]):
        raise RuntimeError("Native-circuit checks did not pass")
    svc = service()
    if hashlib.sha256(svc.active_instance().encode()).hexdigest() != report["instance_sha256"]:
        raise RuntimeError("Personal Open Plan instance changed")
    current = budget(svc)
    ledger = [json.loads(p.read_text()) for p in (ROOT / "results").rglob("job_*.json")]
    if any(j["state"] not in ("completed", "failed") for j in ledger):
        raise RuntimeError("Resolve the previous submission before starting another job")
    spent_ru = sum(j["charged_ru"] for j in ledger)
    remaining_ru = min(current["usage_remaining_ru"], AUTHORIZED_RU - spent_ru)
    # Current IBM accounting uses RU, not the deprecated seconds allowance.
    seconds_limit = remaining_ru * 60
    if shots <= 0 or max_seconds <= 0 or max_seconds > seconds_limit:
        raise RuntimeError(
            f"Requested execution cap exceeds current budget: {seconds_limit:.1f} s"
        )
    estimate = 10 + sum(
        shots * (report["rep_delay_s"] + e["serial_duration_s"]) + 0.01
        for e in report["entries"]
    )
    safety_factor, calibration_job = 1.5, None
    references = [
        j
        for j in ledger
        if j["state"] == "completed"
        and j["circuit_sha256"] == report["circuit_sha256"]
        and j.get("metrics", {}).get("circuits_execution_time_ns", 0) > 0
    ]
    if references:
        reference = max(references, key=lambda j: j["created"])
        # Same native circuits, backend, repetition delay, no mitigation/twirling.
        # Calibrate the shot-dependent execution cost against the completed pilot;
        # Allow >=5s fixed overhead initially, >=3s after two matching completed
        # jobs, plus 10% headroom instead of the initial heuristic.
        native_s = reference["metrics"]["circuits_execution_time_ns"] / 1e9
        fixed_overhead = 3.0 if len(references) >= 2 else 5.0
        observed_overhead = max(
            j["metrics"]["usage"]["qpu_charge_time_seconds"]
            - j["metrics"]["circuits_execution_time_ns"] / 1e9
            for j in references
        )
        estimate = (
            max(fixed_overhead, observed_overhead)
            + native_s * shots / reference["shots_per_circuit"]
        )
        safety_factor, calibration_job = 1.1, reference["job_id"]
    if estimate * safety_factor > max_seconds:
        raise RuntimeError(
            f"Estimate {estimate:.1f} s, {safety_factor}x {estimate * safety_factor:.1f} s exceeds cap {max_seconds}s"
        )
    print(
        json.dumps(
            {
                "label": label,
                "shots_per_circuit": shots,
                "circuits": len(report["entries"]),
                "estimated_seconds": estimate,
                "max_execution_time": max_seconds,
                "remaining_ru": remaining_ru,
                "safety_factor": safety_factor,
                "calibration_job": calibration_job,
                "execute": execute,
            }
        ),
        flush=True,
    )
    if not execute:
        return
    with (folder / "circuits.qpy").open("rb") as handle:
        circuits = qpy.load(handle)
    for circuit in circuits:
        validate_control_flow(circuit)
    backend = svc.backend(report["backend"])
    sampler = SamplerV2(
        mode=backend,
        options={
            "max_execution_time": max_seconds,
            "execution": {"init_qubits": True, "rep_delay": report["rep_delay_s"]},
            "twirling": {"enable_gates": False, "enable_measure": False},
            "dynamical_decoupling": {"enable": False},
            "environment": {"job_tags": ["qec-research", "swapnet-three-copy", label]},
        },
    )
    # Persist submission intent BEFORE the network mutation. If interrupted after
    # acceptance, reconcile IBM jobs by tags rather than blindly submitting again.
    record = {
        "label": label,
        "state": "submitting",
        "created": now(),
        "backend": backend.name,
        "shots_per_circuit": shots,
        "max_execution_time": max_seconds,
        "budget_before": current,
        "estimated_seconds": estimate,
        "safety_factor": safety_factor,
        "calibration_job": calibration_job,
        "circuit_sha256": report["circuit_sha256"],
    }
    order_seed = int(hashlib.sha256(label.encode()).hexdigest()[:8], 16)
    order = np.random.default_rng(order_seed).permutation(len(circuits)).tolist()
    record.update(circuit_order=order, circuit_order_seed=order_seed)
    write(path, record)
    job = sampler.run([circuits[i] for i in order], shots=shots)
    record.update(job_id=job.job_id(), state="submitted")
    write(path, record)
    print(json.dumps({"job_id": job.job_id(), "backend": backend.name}), flush=True)


def fetch(folder: Path, label: str) -> None:
    path = folder / f"job_{label}.json"
    record = json.loads(path.read_text())
    if "job_id" not in record:
        raise RuntimeError("Submission interrupted: reconcile tagged IBM jobs first")
    svc = service()
    job = svc.job(record["job_id"])
    status = str(job.status())
    record.update(status=status, last_checked=now())
    print(json.dumps({"job_id": job.job_id(), "status": status}), flush=True)
    if status.upper() in ("DONE", "COMPLETED"):
        if not (folder / f"counts_{label}.json").exists():
            result = job.result(timeout=30)
            entries = json.loads((folder / "plan.json").read_text())["entries"]
            order = record.get("circuit_order", list(range(len(entries))))
            rows = []
            for pub, index in zip(result, order, strict=True):
                entry = entries[index]
                out = pub.data.out.get_bitstrings()
                syn = pub.data.syn.get_bitstrings() if entry["rounds"] else ["0"] * len(out)
                joint = Counter(f"{s}:{o}" for s, o in zip(syn, out, strict=True))
                successes = sum(
                    n
                    for key, n in joint.items()
                    for s, o in [key.split(":")]
                    if not (
                        (
                            int(o, 2)
                            >> (
                                output_qubit(int(s, 2), entry["rounds"])
                                if entry["rounds"]
                                else 0
                            )
                        )
                        & 1
                    )
                )
                rows.append(
                    {
                        **entry,
                        "shots": len(out),
                        "successes": successes,
                        "joint_counts": dict(joint),
                    }
                )
            write(folder / f"counts_{label}.json", rows)
        record.update(state="completed", metrics=job.metrics(), budget_after=budget(svc))
    elif status.upper() in ("ERROR", "CANCELLED"):
        record.update(
            state="failed",
            metrics=job.metrics(),
            error=job.error_message(),
            budget_after=budget(svc),
        )
    if record["state"] in ("completed", "failed"):
        # Prefer metered RU and conservatively include any greater snapshot delta.
        # This preserves the cap even if the rolling allowance replenishes.
        before = record["budget_before"]["usage_consumed_ru"]
        after = record["budget_after"]["usage_consumed_ru"]
        usage = record["metrics"].get("usage", {})
        metered = usage.get("value", 0) if usage.get("unit") == "resource_units" else 0
        record["charged_ru"] = max(0.0, metered, after - before)
    write(path, record)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, default=DEFAULT_FOLDER)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("plan")
    p.add_argument("--backend")
    p = sub.add_parser("submit")
    p.add_argument("--label", required=True)
    p.add_argument("--shots", type=int, default=1024)
    p.add_argument("--max-seconds", type=int, required=True)
    p.add_argument("--execute", action="store_true")
    p = sub.add_parser("fetch")
    p.add_argument("--label", required=True)
    args = parser.parse_args()
    if args.command == "plan":
        plan(args.folder, args.backend)
    elif args.command == "submit":
        submit(args.folder, args.label, args.shots, args.max_seconds, args.execute)
    else:
        fetch(args.folder, args.label)


if __name__ == "__main__":
    main()
