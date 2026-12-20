<p align="center">
  <img src="assets/overview.svg" alt="Three noisy state copies pass through SWAP tests. A separate Steane-code reference checks syndrome recovery." width="960">
</p>

# QEC & Quantum Purity Amplification

[![Checks](https://github.com/Max-imalgutaussehend/qec-research/actions/workflows/checks.yml/badge.svg)](https://github.com/Max-imalgutaussehend/qec-research/actions/workflows/checks.yml)
[![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![MIT license](https://img.shields.io/badge/License-MIT-2f7d5c)](LICENSE)

Three-copy SWAPNET on IBM Heron, alongside a Steane `[[7,1,3]]` QEC reference.
The hardware study measures how much target-state overlap survives the extra
gates that purity amplification adds.

**At 25% injected input error, three rounds improve the `|0⟩` target by
6.06 percentage points and reduce the `|+⟩` target by 11.84 points on
physical layout 1.** Each target is compared with its best measured reference qubit.
The sign of each effect holds in all three hardware jobs.

| Hardware shots | Circuit variants | Physical layouts | Campaign cost |
|---:|---:|---:|---:|
| 931,840 | 104 | 2 | 4.329 RU |

[Read the study](REPORT.md) · [Interactive results](https://maxrommel.de/projects/qec/) · [Theory and derivations](docs/theory.md)

## Hardware results

![SWAPNET gain at 25 percent input error against the best unamplified reference qubit](results/swapnet_pilot/operating_point.png)

Each SWAP test uses an ancilla and classical feedforward. All termination branches
contribute to the result. One round compiles to 13 CZ gates here. Three rounds
need 44–53, depending on the layout and target basis.

Input noise is emulated by measuring all eight pure input patterns and combining
them with their known mixture weights. The full noise sweep reuses these
measurements. Targets `|0⟩` and `|+⟩` make the protocol easy to check, while direct
preparation remains the practical choice for these known states.

## Steane QEC reference

The simulator starts from the code's six stabilizers and implements syndrome
extraction with conditional Pauli recovery. It corrects every single-qubit
X, Y or Z error for three logical target states. Exact enumeration of all
16,384 Pauli patterns gives the code-capacity curve.

![Steane logical Pauli-error probability with ideal syndrome extraction and recovery](results/steane_capacity/logical_error.png)

A separate fault-injection example shows why the extraction circuit needs more
protection: one ancilla X fault spreads to two data qubits. The current syndrome
round misses it, and a subsequent ideal recovery produces a logical X.
[Trace the fault](docs/theory.md#one-ancilla-fault).

## Reproduce locally

Python 3.12 and [uv](https://docs.astral.sh/uv/) are required.
The archived analysis runs without IBM credentials or new QPU jobs.

```bash
git clone https://github.com/Max-imalgutaussehend/qec-research.git
cd qec-research
uv sync --frozen
uv run qec-research reproduce
uv run pytest -q
```

The command checks archive hashes and regenerates the figures, result tables and
fault trace. Tests also compare the complete SWAPNET branch distribution with an
independent density-matrix calculation. [Hardware workflow](docs/hardware.md).

## Scope

This is one measurement campaign on one device. The intervals describe shot
noise and exclude calibration drift. Output quality is measured as raw target
overlap in the target basis. It includes readout error.

The Steane curve assumes ideal encoding and recovery. Its logical-error metric
differs from the physical-state SWAPNET metric. This study establishes neither a
fault-tolerance threshold nor a direct QPA/QEC ranking. Fault-tolerant preparation
with MQT QECC is a possible extension.

## Files and references

| Path | Contents |
|---|---|
| [`src/qec_research/`](src/qec_research/) | SWAPNET, Steane code, hardware runner and analysis |
| [`results/`](results/) | Hardware archives and analysis output |
| [`results/manifest.json`](results/manifest.json) | Checksums for the archived measurement inputs |
| [`tests/`](tests/) | Protocol tests and measurement-integrity checks |

SWAPNET follows Algorithm 2 of Li et al., *Optimal Quantum Purity Amplification:
A Top-Down Approach to Error Suppression via Symmetry and Reversibility*,
PRX Quantum 7, 043047 (2026), [doi:10.1103/xk9x-3741](https://doi.org/10.1103/xk9x-3741).
The implementation and experiments in this repository are my own.

[MIT license](LICENSE) · [Citation](CITATION.cff) · [Max Rommel](https://maxrommel.de)
