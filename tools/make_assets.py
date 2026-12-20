"""Export explorer data from the archived measurement analysis."""

import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    assets = ROOT / "assets"
    assets.mkdir(exist_ok=True)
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
