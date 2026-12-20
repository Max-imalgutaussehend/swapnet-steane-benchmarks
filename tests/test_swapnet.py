"""Independent checks of the protocol, bit order and adaptive branch handling."""

import numpy as np
import pytest
from qiskit import QuantumCircuit, transpile
from qiskit_aer import AerSimulator

from qec_research.hardware import validate_control_flow
from qec_research.swapnet import (
    build,
    fidelity,
    joint_reference,
    output_qubit,
    pattern_weights,
)


@pytest.mark.parametrize("rounds", [1, 2, 3])
def test_reference_trace_covariance_and_endpoints(rounds):
    for pattern in range(8):
        z = joint_reference(pattern, "z", rounds)
        x = joint_reference(pattern, "x", rounds)
        assert sum(z.values()) == pytest.approx(1)
        assert x == pytest.approx(z)
        assert all(s == 0 or s.bit_count() == 1 for s, _ in z)
    assert fidelity(0, rounds) == pytest.approx(1)
    assert fidelity(0.5, rounds) == pytest.approx(0.5)
    for p in (0.05, 0.15, 0.3):
        assert fidelity(p, rounds) > 1 - p


def test_one_round_closed_form():
    # Channel: rho_out = (1 - tr(rho^2)/2) rho + rho^2/2.
    for p in np.linspace(0, 0.5, 21):
        assert fidelity(p, 1) == pytest.approx(1 - p + p * (1 - p) * (1 - 2 * p) / 2)
        assert pattern_weights(p).sum() == pytest.approx(1)


def test_output_register():
    assert [output_qubit(0, r) for r in (1, 2, 3)] == [0, 1, 2]
    assert output_qubit(1, 3) == 2
    assert output_qubit(2, 3) == 0
    assert output_qubit(4, 3) == 1


def test_documented_hardware_control_flow_constraints():
    for rounds in (1, 2, 3):
        validate_control_flow(build(2, "z", rounds))
    unsupported = QuantumCircuit(1, 1)
    with unsupported.if_test((unsupported.clbits[0], 0)):
        unsupported.measure(0, 0)
    with pytest.raises(ValueError, match="measure inside a conditional"):
        validate_control_flow(unsupported)


def test_dynamic_circuits_match_all_joint_branch_distributions():
    entries = [(p, b, r) for b in ("z", "x") for r in (1, 2, 3) for p in range(8)]
    sim = AerSimulator(method="statevector", max_parallel_threads=2)
    circuits = transpile([build(*entry) for entry in entries], sim)
    shots = 4096
    result = sim.run(circuits, shots=shots, seed_simulator=31).result()
    for index, entry in enumerate(entries):
        expected = joint_reference(*entry)
        observed = {}
        for bits, count in result.get_counts(index).items():
            syn, out = bits.split()
            observed[(int(syn, 2), int(out, 2))] = count / shots
        assert set(observed) <= set(expected), entry
        for key, prob in expected.items():
            sigma = np.sqrt(prob * (1 - prob) / shots)
            assert abs(observed.get(key, 0) - prob) < 7 * sigma + 1 / shots, (
                entry,
                key,
            )
