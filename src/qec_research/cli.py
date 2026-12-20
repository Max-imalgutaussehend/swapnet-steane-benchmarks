"""Offline reproduction is the default research workflow. Hardware is separate."""

import argparse
import sys

from . import analyze, faults, report, steane_analysis
from .campaign import load, verify_manifest
from .hardware import DEFAULT_FOLDER, ROOT


def audit() -> None:
    checked = verify_manifest(ROOT)
    _, jobs, rows, _ = load(DEFAULT_FOLDER)
    print(
        f"Archive verified: {checked} checksums, {len(jobs)} completed jobs, "
        f"{len(rows)} circuit variants, {sum(r['shots'] for r in rows.values()):,} shots"
    )


def main() -> None:
    if sys.argv[1:2] == ["hardware"]:
        from .hardware import main as hardware_main

        sys.argv = [sys.argv[0], *sys.argv[2:]]
        hardware_main()
        return
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("reproduce", "audit"))
    args = parser.parse_args()
    audit()
    if args.command == "reproduce":
        analyze.analyze()
        steane_analysis.main()
        faults.main()
        report.main()


if __name__ == "__main__":
    main()
