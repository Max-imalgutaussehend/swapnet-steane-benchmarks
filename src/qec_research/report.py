"""Regenerate operating-point tables from the archived measurements."""

import json

from .hardware import DEFAULT_FOLDER


def main() -> None:
    summary = json.loads((DEFAULT_FOLDER / "summary.json").read_text())
    checks = json.loads((DEFAULT_FOLDER / "sensitivity.json").read_text())["points"]
    lines = [
        "# Operating points",
        "",
        f"{summary['total_shots']:,} shots across {len(summary['completed_jobs'])} completed jobs.",
        (
            "Intervals cover shot noise under a normal approximation. Gain is relative "
            "to the best observed reference qubit. Bonferroni correction covers 72 fixed "
            "comparisons across both input-noise settings. Calibration drift is excluded."
        ),
        "",
        "| Input error | Target | Layout | Rounds | Output overlap | Best-reference gain | Simultaneous 95% interval |",
        "|---:|---|---:|---:|---:|---:|---:|",
    ]
    for row in checks:
        target = "0" if row["basis"] == "z" else "+"
        lines.append(
            f"| {100 * row['input_error_p']:.0f}% | {target} | {row['layout']} | "
            f"{row['rounds']} | {100 * row['fidelity']:.2f}% | "
            f"{100 * row['gain_vs_best_reference']:+.2f} pp | "
            f"[{100 * row['simultaneous_gain_lower_bound']:+.2f}, "
            f"{100 * row['simultaneous_gain_upper_bound']:+.2f}] pp |"
        )
    lines += [
        "",
        f"Campaign charge, including the rejected attempt: {summary['charged_ru']:.6f} RU.",
        "",
    ]
    path = DEFAULT_FOLDER / "operating_points.md"
    path.write_text("\n".join(lines))
    print(path)


if __name__ == "__main__":
    main()
