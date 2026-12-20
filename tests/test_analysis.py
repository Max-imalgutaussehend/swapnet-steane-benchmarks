import pytest

from qec_research.analyze import _estimate


def test_baseline_preserves_perfectly_correlated_readouts():
    # All three bits flip together: three readouts are still only one sample.
    row = {"shots": 100, "joint_counts": {"0:000": 50, "0:111": 50}}
    mean, variance = _estimate(row, baseline=True)
    assert mean == pytest.approx(0.5)
    assert variance == pytest.approx(0.25 / 99)


def test_fidelity_uses_branch_specific_output_register():
    # At r=2: antisymmetric test 0 returns q2, test 1 returns q0, success q1.
    row = {
        "shots": 100,
        "rounds": 2,
        "joint_counts": {"01:100": 25, "10:001": 25, "00:000": 50},
    }
    assert _estimate(row)[0] == pytest.approx(0.5)
