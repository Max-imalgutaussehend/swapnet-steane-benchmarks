# Protocol and code conventions

## Three-copy SWAPNET

The SWAP test measures projectors

$$
P_\pm=\frac{I\pm S}{2},
$$

where `S` exchanges two registers. The independent density-matrix reference
keeps unnormalized branch states. Their traces are their probabilities, so summing
the retained-register states includes every termination outcome.

A round tests the first two of three registers. An antisymmetric outcome returns
the unpaired register. A symmetric outcome retains the tested pair and cycles
the labels before the next round, following Algorithm 2 of
[Li et al.](https://doi.org/10.1103/xk9x-3741).

For one round on identical inputs, the unconditional output is

$$
\rho'=\left(1-\frac{\operatorname{Tr}\rho^2}{2}\right)\rho+\frac{\rho^2}{2}.
$$

For eigenvalues `1-p,p`, this gives

$$
F_{\rm out}=1-p+\frac{p(1-p)(1-2p)}2.
$$

Tests compare this expression with the projector reference. They check covariance
between Z and X targets and compare all joint intermediate/final measurement
probabilities with ideal Aer samples.

A pattern with `w` orthogonal copies has weight `p^w(1-p)^(3-w)`. For independent
circuit strata, the variance of a weighted target-overlap estimate is the sum of
squared weights times each stratum's variance. Baseline statistics preserve
correlations between the three readouts from one shot.

## Steane stabilizers

The check matrix has columns equal to the binary encodings of 1 through 7:

$$
H=\begin{pmatrix}
1&0&1&0&1&0&1\\
0&1&1&0&0&1&1\\
0&0&0&1&1&1&1
\end{pmatrix}.
$$

Each row defines an X-type stabilizer and a Z-type stabilizer. Since `H Hᵀ=0`
over `GF(2)`, these generators commute. Six independent generators on seven
qubits encode one logical qubit. Logical X and Z are transversal X and Z on
all seven qubits. They anticommute because their supports overlap on an odd
number of positions.

A Pauli is represented by masks `(x|z)`, with global phase omitted. The Z checks
give `H x`, while X checks give `H z`. A nonzero three-bit syndrome identifies
one of seven columns. Recovery flips the corresponding data qubit.

The distance check enumerates Paulis commuting with every stabilizer and excludes
the stabilizer group. The smallest remaining support has weight three.

The capacity calculation assigns I probability `1-p_P` and X/Y/Z probability
`p_P/3` each. It enumerates all `4^7` Pauli patterns and classifies their residual
logical operator after ideal recovery. This `p_P` is a Pauli-error probability,
whereas the SWAPNET parameter `p` is an eigenstate-error probability. For a known
single-qubit target under this depolarizing channel, `p=2p_P/3`.

## One ancilla fault

The first X check couples one ancilla to data qubits `0,2,4,6`, in that order.
Insert X on the ancilla after the interaction with qubit 2. Through the remaining
CNOTs, the fault propagates to data qubits 4 and 6.

```text
one ancilla X
      │ remaining CNOTs
      ▼
data X₄ X₆        earlier Z syndrome already recorded as 000
      │ subsequent perfect recovery: columns 5 XOR 7 = 2
      ▼
data X₁ X₄ X₆     zero syndrome, odd X weight → logical X
```

The first extraction leaves a weight-two error. A subsequent ideal recovery turns
it into a logical X. The deterministic simulator example verifies target overlap
1 without the injected fault and 0 with it. This is a counterexample for the bare
extraction circuit. Fault-tolerant extraction protocols require additional
structure to control this propagation.
