from math import comb

import numpy as np
import pytest
from qiskit.quantum_info import Statevector
from qiskit_aer import AerSimulator

from qec_research.faults import trace
from qec_research.steane import (
    CHECKS,
    STABILIZER_MASKS,
    capacity_probabilities,
    encoding_zero,
    logical_weight_enumerator,
    prepare_logical,
    recover,
    recovery_experiment,
    syndrome,
)


def test_stabilizer_algebra_and_distance():
    assert all((a & b).bit_count() % 2 == 0 for a in CHECKS for b in CHECKS)
    assert len(STABILIZER_MASKS) == 8
    minimum = 7
    for x in range(128):
        for z in range(128):
            if syndrome(x, z) == (0, 0) and not (
                x in STABILIZER_MASKS and z in STABILIZER_MASKS
            ):
                minimum = min(minimum, (x | z).bit_count())
    assert minimum == 3
    assert (0b1111111).bit_count() % 2 == 1  # Logical X and Z anticommute.


def test_encoded_zero_has_the_expected_eight_codewords():
    probs = Statevector.from_instruction(encoding_zero()).probabilities()
    expected = np.array([1 / 8 if i in STABILIZER_MASKS else 0 for i in range(128)])
    assert probs == pytest.approx(expected)


def test_logical_target_phases_independently_of_the_inverse_verifier():
    zero = Statevector.from_instruction(encoding_zero()).data
    one = zero[::-1]  # Logical X flips all seven bits.
    for basis, expected in (
        ("z", zero),
        ("x", (zero + one) / np.sqrt(2)),
        ("y", (zero + 1j * one) / np.sqrt(2)),
    ):
        actual = Statevector.from_instruction(prepare_logical(basis)).data
        assert abs(np.vdot(expected, actual)) == pytest.approx(1)


def test_all_single_paulis_are_corrected_including_phase_errors():
    for q in range(7):
        for x, z in ((1 << q, 0), (0, 1 << q), (1 << q, 1 << q)):
            assert recover(x, z) == (0, 0)
    entries = [(b, q, p) for b in ("z", "x", "y") for q in range(7) for p in ("X", "Y", "Z")]
    entries += [(b, None, "I") for b in ("z", "x", "y")]
    circuits = [recovery_experiment(*entry) for entry in entries]
    sim = AerSimulator(method="stabilizer", max_parallel_threads=2)
    result = sim.run(circuits, shots=16, seed_simulator=47).result()
    for i, entry in enumerate(entries):
        assert all(bits.split()[0] == "0000000" for bits in result.get_counts(i)), entry
    # Negative control: syndrome extraction alone must not undo the injected error.
    negative = sim.run(recovery_experiment("z", 0, "X", correction=False), shots=16).result()
    assert all(bits.split()[0] != "0000000" for bits in negative.get_counts())


def test_exact_capacity_enumerator_is_a_probability_channel():
    counts = logical_weight_enumerator()
    assert counts.sum() == 4**7
    assert counts.sum(axis=1).tolist() == [comb(7, w) * 3**w for w in range(8)]
    assert counts[0].tolist() == [1, 0, 0, 0]
    assert counts[1].tolist() == [21, 0, 0, 0]
    for p in (0, 0.001, 0.01, 0.1, 0.5, 1):
        probs = capacity_probabilities(p, counts)
        assert probs.sum() == pytest.approx(1)
        assert all(probs >= 0)
    assert 1 - capacity_probabilities(0.001, counts)[0] < 0.001


def test_one_ancilla_fault_can_escape_the_current_syndrome_round():
    example = trace()
    assert example["target_overlap_without_fault"] == 1
    assert example["target_overlap_with_fault"] == 0
    assert example["subsequent_perfect_recovery_syndrome"] == [2, 0]
    assert example["subsequent_recovery_x_support"] == [1, 4, 6]
    assert example["residual_logical_pauli"] == "X"
