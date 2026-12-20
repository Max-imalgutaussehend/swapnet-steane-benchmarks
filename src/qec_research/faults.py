"""One reproducible counterexample to fault tolerance in bare extraction."""

from qiskit_aer import AerSimulator

from .hardware import ROOT, write
from .steane import recover, recovery_experiment, syndrome


def trace() -> dict:
    circuits = [recovery_experiment("z"), recovery_experiment("z", ancilla_fault=True)]
    result = (
        AerSimulator(method="stabilizer", max_parallel_threads=2)
        .run(circuits, shots=1024, seed_simulator=47)
        .result()
    )
    overlaps = [
        sum(n for bits, n in result.get_counts(i).items() if bits.split()[0] == "0000000")
        / 1024
        for i in range(2)
    ]
    x = (1 << 4) | (1 << 6)
    corrected_x, corrected_z = recover(x, 0)
    return {
        "setting": "Ideal Steane extraction with one deliberately inserted ancilla X fault",
        "fault": "X on first X-check ancilla after its second CNOT",
        "propagated_data_qubits": [4, 6],
        "recorded_syndrome": "000000",
        "target_overlap_without_fault": overlaps[0],
        "target_overlap_with_fault": overlaps[1],
        "subsequent_perfect_recovery_syndrome": list(syndrome(x, 0)),
        "subsequent_recovery_x_support": [q for q in range(7) if (corrected_x >> q) & 1],
        "residual_logical_pauli": "X"
        if corrected_x.bit_count() % 2 and not corrected_z
        else "other",
        "note": "The first extraction leaves a weight-two error. A subsequent perfect minimum-weight recovery turns it into a logical X. This is a counterexample for this bare circuit, not for the Steane code or fault-tolerant extraction protocols.",
    }


def main() -> None:
    record = trace()
    write(ROOT / "results" / "steane_capacity" / "ancilla_fault.json", record)
    print(
        f"Single ancilla fault: target overlap {record['target_overlap_without_fault']} -> {record['target_overlap_with_fault']}"
    )


if __name__ == "__main__":
    main()
