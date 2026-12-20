"""Three-copy SWAPNET, Algorithm 2 of Li et al., PRX Quantum 7, 043047.

Each SWAP-test outcome is used. On an antisymmetric outcome, stop and return
the unpaired register. Otherwise retain both tested registers and cycle their
labels. This is not the protocol that simply postselects all symmetric results.

Input noise is stratified: prepare all 8 pure input bit patterns independently.
For rho = (1-p)|psi><psi| + p|psi_perp><psi_perp|, combine pattern results with
p**weight * (1-p)**(3-weight). This is exactly rho**tensor(3) by linearity;
p = lambda/2 for the qubit depolarizing channel with strength lambda.
"""

from __future__ import annotations

import numpy as np
from qiskit import ClassicalRegister, QuantumCircuit, QuantumRegister

H = np.array([[1, 1], [1, -1]], dtype=complex) / np.sqrt(2)
H3 = np.kron(np.kron(H, H), H)


def output_qubit(syndrome: int, rounds: int) -> int:
    """Physical data-register label returned by the adaptive protocol."""
    if not 1 <= rounds <= 3 or not 0 <= syndrome < 2**rounds:
        raise ValueError("Require 1 <= rounds <= 3 and a fitting syndrome")
    for t in range(rounds):
        if (syndrome >> t) & 1:
            return (t + 2) % 3
    return (rounds - 1) % 3


def build(pattern: int, basis: str, rounds: int) -> QuantumCircuit:
    """Four physical qubits; r intermediate measurements, live feedforward."""
    if pattern not in range(8) or basis not in ("z", "x") or rounds not in range(4):
        raise ValueError("Require pattern 0..7, basis z/x, rounds 0..3")
    data = QuantumRegister(3, "data")
    anc = QuantumRegister(1, "anc")
    out = ClassicalRegister(3, "out")
    circuit = QuantumCircuit(data, anc, out, name=f"{basis}_p{pattern}_r{rounds}")
    syn = ClassicalRegister(rounds, "syn") if rounds else None
    if syn is not None:
        circuit.add_register(syn)
    for q in range(3):
        if (pattern >> q) & 1:
            circuit.x(data[q])
        if basis == "x":
            circuit.h(data[q])
    circuit.barrier()

    def swap_test(t: int) -> None:
        circuit.h(anc[0])
        circuit.cswap(anc[0], data[t % 3], data[(t + 1) % 3])
        circuit.h(anc[0])

    for t in range(rounds):
        # IBM supports gate-only conditional blocks, not conditional measurement.
        # Unconditional ancilla reset/readout after early termination is ideally
        # inert on the data, but its hardware crosstalk remains an experimental cost.
        if t:
            circuit.reset(anc[0])
        if t == 0:
            swap_test(t)
        else:
            # Future classical bits are initially zero. A first 1 stops all tests.
            with circuit.if_test((syn, 0)):
                swap_test(t)
        circuit.measure(anc[0], syn[t])
    for q in range(3):
        if basis == "x":
            circuit.h(data[q])
    circuit.measure(data, out)
    circuit.metadata = {"pattern": pattern, "basis": basis, "rounds": rounds}
    return circuit


def _swap(a: int, b: int) -> np.ndarray:
    op = np.zeros((8, 8), complex)
    for i in range(8):
        j = i
        if ((i >> a) & 1) != ((i >> b) & 1):
            j ^= (1 << a) | (1 << b)
        op[j, i] = 1
    return op


def joint_reference(pattern: int, basis: str, rounds: int) -> dict[tuple[int, int], float]:
    """Independent exact density-matrix reference, no ancilla circuit simulation.

    Keys are (syndrome integer, final 3-bit measurement integer). Branch density
    matrices retain their probability as their trace, so no outcomes are discarded.
    """
    if pattern not in range(8) or basis not in ("z", "x") or rounds not in range(4):
        raise ValueError("Invalid experiment")
    state = np.eye(8, dtype=complex)[:, pattern]
    if basis == "x":
        state = H3 @ state
    rho = np.outer(state, state.conj())
    branches = []
    for t in range(rounds):
        swap = _swap(t % 3, (t + 1) % 3)
        symmetric = (np.eye(8) + swap) / 2
        antisymmetric = (np.eye(8) - swap) / 2
        branches.append((1 << t, antisymmetric @ rho @ antisymmetric))
        rho = symmetric @ rho @ symmetric
    branches.append((0, rho))
    joint = {}
    for syn, branch in branches:
        measured = H3 @ branch @ H3 if basis == "x" else branch
        for out, prob in enumerate(np.diag(measured).real):
            if prob > 1e-14:
                joint[(syn, out)] = float(prob)
    return joint


def pattern_fidelity(pattern: int, basis: str, rounds: int) -> float:
    return sum(
        prob
        for (syn, out), prob in joint_reference(pattern, basis, rounds).items()
        if not ((out >> (output_qubit(syn, rounds) if rounds else 0)) & 1)
    )


def pattern_weights(p: float) -> np.ndarray:
    if not 0 <= p <= 0.5:
        raise ValueError("p must be between 0 and 0.5")
    return np.array([p ** i.bit_count() * (1 - p) ** (3 - i.bit_count()) for i in range(8)])


def fidelity(p: float, rounds: int, basis: str = "z") -> float:
    return float(pattern_weights(p) @ [pattern_fidelity(i, basis, rounds) for i in range(8)])
