"""Analyze all-branch, stratified SWAPNET results without postselection."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy.stats import norm

from .campaign import load
from .hardware import DEFAULT_FOLDER, ROOT, write
from .swapnet import fidelity, output_qubit, pattern_weights


def _estimate(
    row: dict, baseline: bool = False, qubit: int | None = None
) -> tuple[float, float]:
    """Mean and variance of the mean, preserving within-shot bit correlations."""
    n = row["shots"]
    values = []
    for key, count in row["joint_counts"].items():
        syn, out = [int(x, 2) for x in key.split(":")]
        if baseline:
            value = (
                (3 - out.bit_count()) / 3 if qubit is None else float(not ((out >> qubit) & 1))
            )
        else:
            value = float(not ((out >> output_qubit(syn, row["rounds"])) & 1))
        values.append((value, count))
    mean = sum(v * k for v, k in values) / n
    variance = sum(k * (v - mean) ** 2 for v, k in values) / (n * (n - 1))
    return mean, variance


def operating_point(rows: dict, layout: int, basis: str, rounds: int, p: float) -> dict:
    base = [_estimate(rows[(layout, basis, 0, i)], baseline=True) for i in (0, 7)]
    mean_base = (1 - p) * base[0][0] + p * base[1][0]
    var_base = (1 - p) ** 2 * base[0][1] + p**2 * base[1][1]
    weights = pattern_weights(p)
    estimates = np.array([_estimate(rows[(layout, basis, rounds, i)]) for i in range(8)])
    mean, var = float(weights @ estimates[:, 0]), float(weights**2 @ estimates[:, 1])
    return {
        "layout": layout,
        "basis": basis,
        "rounds": rounds,
        "input_error_p": p,
        "fidelity": mean,
        "se": np.sqrt(var),
        "baseline": mean_base,
        "baseline_se": np.sqrt(var_base),
        "gain": mean - mean_base,
        "gain_se": np.sqrt(var + var_base),
    }


def sensitivity(rows: dict) -> list[dict]:
    """All three baseline qubits at both reported operating points.

    Bonferroni intervals cover 72 fixed comparisons (24 points x 3 qubits).
    The normal approximation still excludes calibration drift and preparation bias.
    """
    z = float(norm.ppf(1 - 0.05 / (2 * 72)))
    output = []
    for layout in (0, 1):
        for basis in ("z", "x"):
            for rounds in (1, 2, 3):
                for p in (0.1, 0.25):
                    point = operating_point(rows, layout, basis, rounds, p)
                    baselines, lower, upper = [], [], []
                    for q in range(3):
                        a, av = _estimate(rows[(layout, basis, 0, 0)], baseline=True, qubit=q)
                        b, bv = _estimate(rows[(layout, basis, 0, 7)], baseline=True, qubit=q)
                        mean, var = (1 - p) * a + p * b, (1 - p) ** 2 * av + p**2 * bv
                        err = z * np.sqrt(point["se"] ** 2 + var)
                        baselines.append(mean)
                        lower.append(point["fidelity"] - mean - err)
                        upper.append(point["fidelity"] - mean + err)
                    output.append(
                        {
                            **point,
                            "baseline_by_qubit": baselines,
                            "gain_vs_best_reference": point["fidelity"] - max(baselines),
                            "simultaneous_gain_lower_bound": min(lower),
                            "simultaneous_gain_upper_bound": min(upper),
                            "normal_critical_value": z,
                        }
                    )
    return output


def analyze(folder: Path = DEFAULT_FOLDER) -> None:
    files = sorted(folder.glob("counts_*.json"))
    if not files:
        raise FileNotFoundError("No completed hardware results")
    _, jobs, merged, batches = load(folder)

    points = []
    for layout in (0, 1):
        for basis in ("z", "x"):
            base = [_estimate(merged[(layout, basis, 0, i)], baseline=True) for i in (0, 7)]
            individual = [
                [
                    _estimate(merged[(layout, basis, 0, i)], baseline=True, qubit=q)
                    for i in (0, 7)
                ]
                for q in range(3)
            ]
            for lam in np.linspace(0, 1, 101):
                p = lam / 2
                base_mean = (1 - p) * base[0][0] + p * base[1][0]
                base_var = (1 - p) ** 2 * base[0][1] + p**2 * base[1][1]
                best_reference = max((1 - p) * a[0] + p * b[0] for a, b in individual)
                weights = pattern_weights(p)
                for rounds in (1, 2, 3):
                    estimates = np.array(
                        [_estimate(merged[(layout, basis, rounds, i)]) for i in range(8)]
                    )
                    mean = float(weights @ estimates[:, 0])
                    var = float(weights**2 @ estimates[:, 1])
                    points.append(
                        {
                            "layout": layout,
                            "basis": basis,
                            "rounds": rounds,
                            "depolarization_lambda": float(lam),
                            "input_error_p": float(p),
                            "fidelity": mean,
                            "se": np.sqrt(var),
                            "baseline": base_mean,
                            "baseline_se": np.sqrt(base_var),
                            "gain": mean - base_mean,
                            "gain_se": np.sqrt(var + base_var),
                            "best_reference": best_reference,
                            "gain_vs_best_reference": mean - best_reference,
                            "ideal_fidelity": fidelity(p, rounds),
                            "ideal_baseline": 1 - p,
                        }
                    )
    with (folder / "curves.csv").open("w") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(points[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(points)
    # Preselected interior points: descriptive results with normal-approximation
    # pointwise intervals; no multiple-testing-corrected discovery claim.
    selected = [
        r
        for r in points
        if np.isclose(r["input_error_p"], 0.1) or np.isclose(r["input_error_p"], 0.25)
    ]
    all_jobs = [
        json.loads(p.read_text()) for p in sorted((ROOT / "results").rglob("job_*.json"))
    ]
    summary = {
        "results_files": [p.name for p in files],
        "completed_jobs": [j["job_id"] for j in jobs if j["state"] == "completed"],
        "charged_ru": sum(j.get("charged_ru", 0) for j in all_jobs),
        "failed_jobs": [
            {
                "job_id": j["job_id"],
                "charged_ru": j.get("charged_ru", 0),
                "error": j.get("error"),
            }
            for j in all_jobs
            if j["state"] == "failed"
        ],
        "shots_per_circuit": sorted({r["shots"] for r in merged.values()}),
        "total_shots": sum(r["shots"] for r in merged.values()),
        "interval_note": "Pointwise 1.96*SE normal approximation; shot noise only, excludes calibration drift and placement variability",
        "selected_points": selected,
    }
    write(folder / "summary.json", summary)
    checks = sensitivity(merged)
    repeatability = [
        {"job_label": label, **operating_point(rows, layout, basis, rounds, p)}
        for label, rows in batches.items()
        for layout in (0, 1)
        for basis in ("z", "x")
        for rounds in (1, 2, 3)
        for p in (0.1, 0.25)
    ]
    write(
        folder / "sensitivity.json",
        {
            "baseline_note": "Three separate unamplified reference qubits. The best observed reference is a conservative sensitivity check, not an unbiased baseline-selection estimator.",
            "interval_note": "Normal-approximation Bonferroni intervals for 72 fixed comparisons at p=0.1 and p=0.25. Shot noise only.",
            "points": checks,
        },
    )
    with (folder / "repeatability.csv").open("w") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(repeatability[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(repeatability)
    _operating_plot(folder, checks)

    plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False})
    fig, axes = plt.subplots(2, 2, figsize=(10, 7), sharex=True, sharey=True)
    colors = ["#126e82", "#e39c37", "#8656a0"]
    for layout in (0, 1):
        for bi, basis in enumerate(("z", "x")):
            ax = axes[bi, layout]
            for rounds, color in zip((1, 2, 3), colors, strict=True):
                group = [
                    r
                    for r in points
                    if (r["layout"], r["basis"], r["rounds"]) == (layout, basis, rounds)
                ]
                x = np.array([r["input_error_p"] for r in group])
                mean = np.array([r["gain"] for r in group])
                err = np.array([1.96 * r["gain_se"] for r in group])
                ax.plot(x, mean, color=color, label=f"{rounds} round(s)")
                ax.fill_between(x, mean - err, mean + err, color=color, alpha=0.15)
                ax.plot(
                    x,
                    [r["ideal_fidelity"] - r["ideal_baseline"] for r in group],
                    color=color,
                    linestyle=":",
                    alpha=0.7,
                )
            ax.axhline(0, color="#444", linewidth=0.8)
            ax.set_title(f"Target |{'0' if basis == 'z' else '+'}⟩ · layout {layout}")
            ax.set_xlabel("Input eigenstate error p (λ/2)")
            ax.set_ylabel("Fidelity gain vs unamplified reference")
    axes[0, 0].legend(frameon=False)
    fig.suptitle(
        "Three-copy SWAPNET on IBM hardware\nSolid: hardware ± pointwise 95% intervals · dotted: ideal"
    )
    fig.tight_layout()
    fig.savefig(folder / "fidelity_gain.png", dpi=180)
    fig.savefig(folder / "fidelity_gain.pdf")
    plt.close(fig)
    print(json.dumps({k: v for k, v in summary.items() if k != "selected_points"}, indent=2))
    for row in selected:
        if row["input_error_p"] == 0.25:
            print(
                f"layout {row['layout']} {row['basis']} r={row['rounds']}: "
                f"F={row['fidelity']:.4f}, baseline={row['baseline']:.4f}, "
                f"gain={row['gain']:+.4f} ± {1.96 * row['gain_se']:.4f}"
            )


def _operating_plot(folder: Path, checks: list[dict]) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(10, 4), sharey=True)
    for ax, basis, target in zip(axes, ("z", "x"), ("0", "+"), strict=True):
        for layout, color in zip((0, 1), ("#126e82", "#ba7930"), strict=True):
            points = [
                p
                for p in checks
                if p["basis"] == basis and p["layout"] == layout and p["input_error_p"] == 0.25
            ]
            x = np.arange(1, 4) + (layout - 0.5) * 0.07
            y = np.array([100 * p["gain_vs_best_reference"] for p in points])
            low = [100 * p["simultaneous_gain_lower_bound"] for p in points]
            upper = np.array([100 * p["simultaneous_gain_upper_bound"] for p in points])
            # Simultaneous coverage for all three effects also bounds their
            # minimum: min(lower_q) <= min(true_gain_q) <= min(upper_q).
            err = np.array([y - np.array(low), upper - y])
            ax.errorbar(
                x,
                y,
                yerr=err,
                marker="o",
                capsize=3,
                color=color,
                label=f"Layout {layout}",
            )
        ax.axhline(0, color="#888", linewidth=0.8)
        ax.set_xticks([1, 2, 3])
        ax.set_xlabel("SWAPNET rounds")
        ax.set_title(f"Target |{target}⟩")
        ax.spines[["right", "top"]].set_visible(False)
    axes[0].set_ylabel("Gain vs best reference qubit (percentage points)")
    axes[0].legend(frameon=False)
    fig.suptitle(
        "25% injected input error · 13 to 53 CZ gates\nSimultaneous normal-approximation intervals, shot noise only"
    )
    fig.tight_layout()
    fig.savefig(folder / "operating_point.png", dpi=180)
    fig.savefig(
        folder / "operating_point.pdf", metadata={"CreationDate": None, "ModDate": None}
    )
    plt.close(fig)


if __name__ == "__main__":
    import sys

    analyze(Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_FOLDER)
