import json
import shutil

import pytest

from qec_research.analyze import operating_point, sensitivity
from qec_research.campaign import load, verify_manifest
from qec_research.hardware import DEFAULT_FOLDER, ROOT


@pytest.fixture
def one_job(tmp_path):
    for name in ("plan.json", "circuits.qpy", "job_pilot.json", "counts_pilot.json"):
        shutil.copyfile(DEFAULT_FOLDER / name, tmp_path / name)
    return tmp_path


def test_archived_data_and_provenance():
    _, jobs, rows, batches = load(DEFAULT_FOLDER)
    assert len(jobs) == 3
    assert len(rows) == 104
    assert len(batches) == 3
    assert sum(r["shots"] for r in rows.values()) == 931840
    assert verify_manifest(ROOT) > 0


def test_rejects_wrong_result_order(one_job):
    path = one_job / "counts_pilot.json"
    data = json.loads(path.read_text())
    data[0], data[1] = data[1], data[0]
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="publication order"):
        load(one_job)


def test_rejects_incorrect_shot_total(one_job):
    path = one_job / "counts_pilot.json"
    data = json.loads(path.read_text())
    bits = next(iter(data[0]["joint_counts"]))
    data[0]["joint_counts"][bits] += 1
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="sum to the shot count"):
        load(one_job)


def test_rejects_a_modified_native_circuit_archive(one_job):
    with (one_job / "circuits.qpy").open("ab") as handle:
        handle.write(b"modified")
    with pytest.raises(ValueError, match="SHA-256"):
        load(one_job)


def test_main_findings_survive_separate_baselines_and_repeats():
    _, _, rows, batches = load(DEFAULT_FOLDER)
    checks = sensitivity(rows)
    for layout in (0, 1):
        z = next(
            p
            for p in checks
            if (p["layout"], p["basis"], p["rounds"], p["input_error_p"])
            == (layout, "z", 3, 0.25)
        )
        assert z["simultaneous_gain_lower_bound"] > 0
    x = next(
        p
        for p in checks
        if (p["layout"], p["basis"], p["rounds"], p["input_error_p"]) == (1, "x", 3, 0.25)
    )
    assert x["simultaneous_gain_upper_bound"] < 0
    for batch in batches.values():
        assert operating_point(batch, 1, "z", 3, 0.25)["gain"] > 0
        assert operating_point(batch, 1, "x", 3, 0.25)["gain"] < 0
