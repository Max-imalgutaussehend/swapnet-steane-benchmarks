"""Draw the project icon and export explorer data from the analysis."""

import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    assets = ROOT / "assets"
    assets.mkdir(exist_ok=True)
    (assets / "icon.svg").write_text(
        """<svg xmlns="http://www.w3.org/2000/svg" width="96" height="96" viewBox="0 0 96 96"><rect width="96" height="96" rx="18" fill="#ecf3ee"/><g stroke="#2f7d5c" stroke-width="3" fill="none"><path d="M18 28H78M18 48H78M18 68H78M36 28V48M60 48V68"/><path d="M30 22L42 34M30 34L42 22M30 42L42 54M30 54L42 42M54 42L66 54M54 54L66 42M54 62L66 74M54 74L66 62"/></g></svg>"""
    )
    curves = {}
    for row in csv.DictReader((ROOT / "results/swapnet_pilot/curves.csv").open()):
        key = f"{row['basis']}:{row['layout']}:{row['rounds']}"
        curves.setdefault(key, []).append(
            [
                float(row[k])
                for k in (
                    "input_error_p",
                    "fidelity",
                    "best_reference",
                    "gain_vs_best_reference",
                )
            ]
        )
    payload = {
        "columns": [
            "input_error_p",
            "target_overlap",
            "best_reference",
            "gain_vs_best_reference",
        ],
        "shots": 931840,
        "backend": "ibm_kingston",
        "curves": curves,
    }
    (assets / "explorer.json").write_text(json.dumps(payload, separators=(",", ":")) + "\n")


if __name__ == "__main__":
    main()
