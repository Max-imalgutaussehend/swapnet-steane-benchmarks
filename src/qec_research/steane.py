"""Small, explicit [[7,1,3]] CSS-code reference.

This is ideal syndrome extraction and recovery, NOT fault-tolerant extraction:
an ancilla fault can propagate to several data qubits. Its exact Pauli-noise
curve is code capacity only; it excludes faulty encoding, recovery and readout.
It is kept separate from physical-state SWAPNET fidelity results.
"""

from __future__ import annotations

import numpy as np
from qiskit import ClassicalRegister, QuantumCircuit, QuantumRegister

# Column j has binary representation j+1; the rows generate the dual Hamming code.
CHECKS = (0b1010101, 0b1100110, 0b1111000)
STABILIZER_MASKS = frozenset(
    (CHECKS[0] if a & 1 else 0) ^ (CHECKS[1] if a & 2 else 0) ^ (CHECKS[2] if a & 4 else 0)
    for a in range(8)
)


def syndrome(x: int, z: int) -> tuple[int, int]:
    """Bit-flip and phase-flip syndromes of a binary symplectic Pauli (x|z)."""
    if not 0 <= x < 128 or not 0 <= z < 128:
        raise ValueError("A seven-qubit Pauli mask must be in 0..127")
    return tuple(
        sum(((mask & row).bit_count() % 2) << j for j, row in enumerate(CHECKS))
        for mask in (x, z)
    )


def recover(x: int, z: int) -> tuple[int, int]:
    sx, sz = syndrome(x, z)
    return x ^ (1 << (sx - 1) if sx else 0), z ^ (1 << (sz - 1) if sz else 0)


def encoding_zero() -> QuantumCircuit:
    circuit = QuantumCircuit(7, name="encode_0L")
    for pivot, targets in ((0, (2, 4, 6)), (1, (2, 5, 6)), (3, (4, 5, 6))):
        circuit.h(pivot)
        for target in targets:
            circuit.cx(pivot, target)
    return circuit


def prepare_logical(basis: str) -> QuantumCircuit:
    if basis not in ("z", "x", "y"):
        raise ValueError("Invalid target basis")
    prepare = encoding_zero()
    if basis in ("x", "y"):
        prepare.h(range(7))
    if basis == "y":
        # Transversal S† implements logical S in this convention (weights 0/4 vs 3/7).
        prepare.sdg(range(7))
    return prepare


def recovery_experiment(
    basis: str,
    qubit: int | None = None,
    pauli: str = "I",
    correction: bool = True,
    ancilla_fault: bool = False,
) -> QuantumCircuit:
    """Prepare |0L>, |+L> or |+iL>, inject a Pauli, extract, recover, verify.

    Verification unprepares the target and measures all seven data bits. All-zero
    probability equals target overlap only with an ideal verifier; noisy hardware
    decoding would add its own errors. This circuit is presently a simulator check.
    """
    if basis not in ("z", "x", "y") or pauli not in ("I", "X", "Y", "Z"):
        raise ValueError("Invalid target basis or Pauli")
    if pauli != "I" and qubit not in range(7):
        raise ValueError("Specify the data qubit for a non-identity error")
    data = QuantumRegister(7, "data")
    anc = QuantumRegister(6, "anc")
    sx = ClassicalRegister(3, "bit_syndrome")
    sz = ClassicalRegister(3, "phase_syndrome")
    out = ClassicalRegister(7, "out")
    circuit = QuantumCircuit(data, anc, sx, sz, out)
    prepare = prepare_logical(basis)
    circuit.compose(prepare, data, inplace=True)
    if pauli != "I":
        getattr(circuit, pauli.lower())(data[qubit])
    for j, row in enumerate(CHECKS):
        for q in range(7):
            if (row >> q) & 1:
                circuit.cx(data[q], anc[j])
        circuit.measure(anc[j], sx[j])
    for j, row in enumerate(CHECKS):
        circuit.h(anc[j + 3])
        interactions = 0
        for q in range(7):
            if (row >> q) & 1:
                circuit.cx(anc[j + 3], data[q])
                interactions += 1
                if ancilla_fault and j == 0 and interactions == 2:
                    # A single X on the first X-check ancilla propagates to the
                    # remaining two targets q4 and q6. Earlier Z checks miss it.
                    circuit.x(anc[j + 3])
        circuit.h(anc[j + 3])
        circuit.measure(anc[j + 3], sz[j])
    if correction:
        for value in range(1, 8):
            with circuit.if_test((sx, value)):
                circuit.x(data[value - 1])
            with circuit.if_test((sz, value)):
                circuit.z(data[value - 1])
    circuit.compose(prepare.inverse(), data, inplace=True)
    circuit.measure(data, out)
    return circuit


def logical_weight_enumerator() -> np.ndarray:
    """Count 4^7 Pauli errors by weight and residual logical Pauli after recovery.

    Column lx + 2*lz labels I/X/Z/Y, with logical X=XXXXXXX, Z=ZZZZZZZ.
    Global Pauli phases do not affect a stochastic Pauli channel.
    """
    counts = np.zeros((8, 4), dtype=int)
    for x in range(128):
        for z in range(128):
            rx, rz = recover(x, z)
            logical = (rx.bit_count() % 2) + 2 * (rz.bit_count() % 2)
            counts[(x | z).bit_count(), logical] += 1
    return counts


def capacity_probabilities(p: float, counts: np.ndarray | None = None) -> np.ndarray:
    """Residual I/X/Z/Y probabilities under independent physical depolarizing noise.

    Physical Pauli probabilities: I=1-p, each X/Y/Z=p/3. Parameter p is NOT the
    eigenstate-error parameter used by the SWAPNET benchmark.
    """
    if not 0 <= p <= 1:
        raise ValueError("Pauli error probability p must be in [0,1]")
    counts = logical_weight_enumerator() if counts is None else counts
    weights = np.array([(p / 3) ** w * (1 - p) ** (7 - w) for w in range(8)])
    return weights @ counts
