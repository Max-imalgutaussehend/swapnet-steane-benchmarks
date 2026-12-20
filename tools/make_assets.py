"""Draw the README/portfolio figures and export explorer data from the analysis."""

import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    assets = ROOT / "assets"
    assets.mkdir(exist_ok=True)
    svg = """<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="500" viewBox="0 0 1000 500" role="img" aria-labelledby="title desc">
<title id="title">Quantum state preparation under noise</title>
<desc id="desc">Three noisy copies enter a network of SWAP tests. Every measurement branch contributes to the output. A Steane code is examined separately in simulation.</desc>
<rect width="1000" height="500" rx="16" fill="#f7f8f6"/>
<g font-family="Arial, sans-serif" fill="#202b27">
<text x="52" y="50" fill="#2f7d5c" font-size="13" letter-spacing="3">QEC / QUANTUM PURITY AMPLIFICATION</text>
<text x="50" y="105" font-family="Georgia, serif" font-size="43">State preparation under noise</text>
<text x="52" y="139" fill="#53625b" font-size="19">SWAPNET on IBM Heron · Steane [[7,1,3]] reference</text>
<g stroke="#a8b8b0" stroke-width="2" fill="none">
<path d="M90 227H460M90 267H460M90 307H460M460 267H565M565 227V307"/>
<path d="M565 267H650" stroke="#2f7d5c"/><path d="M640 261L650 267L640 273" stroke="#2f7d5c"/>
</g>
<g fill="#f7f8f6" stroke="#2f7d5c" stroke-width="2">
<circle cx="110" cy="227" r="13"/><circle cx="110" cy="267" r="13"/><circle cx="110" cy="307" r="13"/>
<rect x="250" y="207" width="155" height="120" rx="10"/>
<rect x="673" y="209" width="263" height="116" rx="10"/>
</g>
<g stroke="#2f7d5c" stroke-width="2"><path d="M291 227V267M284 220L298 234M284 234L298 220M284 260L298 274M284 274L298 260"/>
<path d="M357 267V307M350 260L364 274M350 274L364 260M350 300L364 314M350 314L364 300"/></g>
<text x="76" y="188" font-size="15" fill="#53625b">3 noisy copies</text>
<text x="267" y="360" font-size="15" fill="#53625b">1–3 SWAP-test rounds</text>
<text x="699" y="248" font-size="20">Output + branch record</text>
<text x="699" y="279" font-size="15" fill="#53625b">Every termination branch counts.</text>
<path d="M52 398H948" stroke="#ccd6d0"/>
<text x="52" y="439" font-size="27">931,840</text><text x="52" y="466" font-size="14" fill="#53625b">hardware shots</text>
<text x="310" y="439" font-size="27">104</text><text x="310" y="466" font-size="14" fill="#53625b">circuit variants</text>
<text x="543" y="439" font-size="27">2</text><text x="543" y="466" font-size="14" fill="#53625b">physical layouts</text>
<text x="755" y="439" font-size="27">13 → 53</text><text x="755" y="466" font-size="14" fill="#53625b">CZ gates with added rounds</text>
</g></svg>"""
    (assets / "overview.svg").write_text(svg)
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
