# Hardware workflow

The published experiment is complete. Reproducing its analysis uses archived
data and needs no IBM account. These commands document measurement preparation
and retrieval.

## Account and budget

Save an IBM Open Plan account using Qiskit's credential storage. Set
`QEC_IBM_PROFILE` to its saved name. The runner checks the instance's plan and
refuses a paid instance. It preserves the global Qiskit account setting.
Credentials stay outside this repository.

The archived campaign has a cumulative 4.396453 RU cap. Its remaining balance is
too small for another full repeat. A new measurement campaign needs its own
budget configuration and destination folder.

## Plan

```bash
export QEC_IBM_PROFILE=my-open-plan-profile
uv run qec-research hardware --folder results/new_campaign plan --backend ibm_kingston
```

Planning reads calibration and usage, chooses two connected layouts and transpiles
the circuits. It rejects unsupported control flow and checks every native circuit
against the projector reference. The QPY archive and hash precede submission.

## Submit

```bash
# Cost estimate and checks only:
uv run qec-research hardware --folder results/new_campaign submit \
  --label pilot --shots 1024 --max-seconds 90

# Adding --execute submits the QPU job:
uv run qec-research hardware --folder results/new_campaign submit \
  --label pilot --shots 1024 --max-seconds 90 --execute
```

The runner checks fresh RU usage, the instance hash and QPY hash. A persisted
submission intent prevents a duplicate after interruption. Labels are unique,
and an unresolved job blocks another submission. Find an interrupted submission's
tagged job in IBM before taking further action.

The initial estimate uses serial gate durations. Repeats of identical native
circuits use measured execution time with a margin. The execution cap limits
QPU usage rather than queueing time. See IBM's
[maximum execution time](https://quantum.cloud.ibm.com/docs/en/ibm-quantum-compute/max-execution-time).

## Fetch and audit

```bash
uv run qec-research hardware --folder results/new_campaign fetch --label pilot
uv run qec-research audit
```

Fetch preserves joint ancilla/data counts and job metrics. Analysis verifies shot
totals and result order before pooling repeated measurements.

IBM's [dynamic-circuit restrictions](https://quantum.cloud.ibm.com/docs/en/ibm-quantum-compute/execute-dynamic-circuits)
exclude reset and measurement inside conditionals. The archived rejected attempt
records that failure in the first version. Final circuits condition only the
SWAP-test gates and perform reset/readout outside those blocks.
