"""Exact Steane code-capacity curve; no faulty syndrome circuits or thresholds."""

import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from .hardware import ROOT, write
from .steane import capacity_probabilities, logical_weight_enumerator


def main(folder: Path = ROOT / "results" / "steane_capacity") -> None:
    folder.mkdir(parents=True, exist_ok=True)
    counts = logical_weight_enumerator()
    write(folder / "pauli_weight_enumerator.json", counts.tolist())
    rows = []
    for p in np.geomspace(1e-4, 0.2, 101):
        identity, x, z, y = capacity_probabilities(p, counts)
        rows.append(
            {
                "physical_pauli_error_probability": p,
                "logical_pauli_error_probability": 1 - identity,
                "logical_x": x,
                "logical_z": z,
                "logical_y": y,
            }
        )
    with (folder / "curve.csv").open("w") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    fig, ax = plt.subplots(figsize=(6, 4))
    x = [r["physical_pauli_error_probability"] for r in rows]
    ax.loglog(x, x, color="#888", linestyle="--", label="Unencoded Pauli error p")
    ax.loglog(
        x,
        [r["logical_pauli_error_probability"] for r in rows],
        color="#126e82",
        label="Steane: ideal syndrome recovery",
    )
    ax.set_xlabel("Independent physical Pauli error probability p")
    ax.set_ylabel("Residual logical Pauli error probability")
    ax.set_title("Steane [[7,1,3]]: exact code-capacity reference")
    ax.legend(frameon=False)
    ax.spines[["right", "top"]].set_visible(False)
    fig.text(
        0.5,
        0.01,
        "Perfect encoding, syndrome extraction and recovery. No threshold claim.",
        ha="center",
        fontsize=8,
    )
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(folder / "logical_error.png", dpi=180)
    fig.savefig(folder / "logical_error.pdf")
    plt.close(fig)
    p = 0.001
    print(f"physical p={p}: logical Pauli error {1 - capacity_probabilities(p, counts)[0]:.8f}")


if __name__ == "__main__":
    main()
