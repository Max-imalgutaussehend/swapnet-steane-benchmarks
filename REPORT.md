# State preparation under noise

Max Rommel · 20 December 2026

Three-copy SWAPNET improves the raw target overlap of noisy `|0⟩` inputs on
`ibm_kingston`. For `|+⟩`, extra rounds can erase that benefit. The effect survives
comparison against the best unamplified reference qubit and appears in each of
the three hardware jobs. A separate Steane-code implementation demonstrates
ideal recovery and a single-fault failure in bare syndrome extraction.

## Hardware experiment

Three data qubits and one reusable ancilla implement Algorithm 2 of
[Li et al.](https://doi.org/10.1103/xk9x-3741) for one to three rounds.
An antisymmetric SWAP-test outcome stops further controlled gates.
Symmetric outcomes retain both tested registers and cycle their labels.
Every branch produces an output.

The target states are `|0⟩` and `|+⟩`. Each input copy has the intended state

$$
\rho=(1-p)|\psi\rangle\langle\psi|+p|\psi_\perp\rangle\langle\psi_\perp|,
$$

where `p=λ/2` for qubit depolarization strength `λ`. The eight pure input patterns
are prepared separately. Results are combined with probabilities
`p^w(1-p)^(3-w)`, where `w` is the Hamming weight. This stratified experiment
emulates the product mixture by linearity. Device errors can introduce additional
preparation correlations.

Two disjoint connected layouts were selected using calibration error rates before
the outcomes were measured. The study contains 104 native circuit variants and
8,960 shots per variant across three jobs, giving 931,840 shots. The first job
follows the planned order. Later jobs shuffle that order with saved seeds and
permutations.

IBM restricts conditional blocks to gates. Ancilla resets and readouts therefore
run unconditionally, including after early termination. Their effect on the data
is part of the hardware cost. The retained register is selected from the classical
record after terminal readout. Subsequent coherent use is outside this experiment.

## Results at 25% injected input error

The ideal input overlap is 75%. This table uses the **best of the three measured
unamplified data qubits** as the reference. Overlaps include readout error.
Intervals use a normal approximation with Bonferroni correction over 72 fixed
comparisons across both reported noise settings, including each reference qubit.

![Gain against the best measured reference](results/swapnet_pilot/operating_point.png)

| Target | Layout | Rounds | Output overlap | Gain vs best reference |
|---|---:|---:|---:|---:|
| `0` | 0 | 3 | 80.52% | +5.34 pp |
| `0` | 1 | 3 | 81.46% | +6.06 pp |
| `+` | 0 | 3 | 74.37% | −0.77 pp |
| `+` | 1 | 3 | 63.36% | −11.84 pp |

All round counts and both operating points are in the regenerated
[result table](results/swapnet_pilot/operating_points.md).
[repeatability.csv](results/swapnet_pilot/repeatability.csv) contains separate job estimates.

One round requires 13 CZ gates after compilation. Two rounds require 30–36 and
three require 44–53 on the longest execution path. Extra rounds add intermediate measurements and ancilla resets.
Classical feedforward also takes time. This study does not isolate those error
sources, so it cannot assign the basis dependence to one mechanism.

The original averaged-reference view is retained for the full input-noise sweep.
Dotted curves show the ideal protocol. Solid curves use hardware counts. Their
bands are pointwise 95% shot-noise intervals, without correction for scanning
the full curves.

![Full noise sweep against the averaged unamplified reference](results/swapnet_pilot/fidelity_gain.png)

## Steane QEC reference

The local `[[7,1,3]]` CSS-code implementation uses binary symplectic Pauli syndromes
and conditional recovery. Preparing encoded `|0L⟩` takes nine CNOTs. Tests check
the distance by enumerating the Pauli normalizer and correct all 21 single-qubit
Pauli errors for `|0L⟩`, `|+L⟩` and `|+iL⟩`. Target phases are checked independently
of the inverse verification circuit.

Enumeration of all 16,384 Pauli patterns gives an exact code-capacity curve.
For physical Pauli-error probability 0.001, with X/Y/Z each occurring with
probability 0.001/3, the residual logical Pauli-error probability is 0.00001628.
Encoding, syndrome extraction and recovery are ideal in this calculation.

![Exact Steane code-capacity curve](results/steane_capacity/logical_error.png)

Bare extraction is not fault tolerant. One X fault on the first X-check ancilla,
after its second CNOT, propagates to data qubits 4 and 6. The earlier Z checks
have already been measured, so the recorded syndrome misses the error. A later
ideal minimum-weight recovery adds X on qubit 1. The residual X on qubits
1, 4 and 6 acts as a logical X. The simulator verifies this
[fault trace](results/steane_capacity/ancilla_fault.json).

## Interpretation and limits

Direct preparation remains the practical choice for the two known targets.
Raw target overlap does not determine general output purity. This experiment
does not perform tomography or demonstrate reuse in a later algorithm.

The layouts share one device and one measurement campaign. Statistical intervals
exclude drift, calibration uncertainty and variability across devices. The best
observed reference is a conservative sensitivity check. Its gain interval is
obtained from simultaneous intervals for the three separate comparisons.

The Steane reference uses a logical Pauli-error metric under ideal recovery.
SWAPNET uses a physical-state overlap under hardware noise. These experiments
have different noise parameters and do not establish a QPA/QEC ranking or a
fault-tolerance threshold. A comparison would need a common preparation task,
explicit resource budgets and faulty syndrome extraction.

## Provenance and reproduction

Completed jobs: `dcjs6om3bgfs73dpif5g`, `dcjs80sf4m3s73cfbcag` and
`dcjsakcf4m3s73cfbf5g`. Total usage was 4.328951 RU, including 0.035001 RU
for a rejected submission containing measurement inside a conditional block.
That attempt is retained with its error record.

Each native circuit was compared with an independent projector calculation
using 4,096 ideal Aer samples, including physical-to-classical bit mapping.
The archive retains QPY circuits and joint counts together with calibration,
job metrics and circuit-order permutations. Account instance identifiers have
been replaced by hashes. Measurement counts and QPY bytes are unchanged.
[manifest.json](results/manifest.json) records input-file checksums.

```bash
uv sync --frozen
uv run qec-research reproduce
uv run pytest -q
```

The analysis uses saved data. Hardware submission is a separate, explicit command
described in [the hardware workflow](docs/hardware.md).
