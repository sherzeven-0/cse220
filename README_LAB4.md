# CSE220 Lab4: final prefetcher

This submission tunes Scarab's existing stridepc prefetcher. It uses one
DCACHE-trained, DCACHE-targeted instance with the same settings for every input.
The source code is based on Scarab commit
`b1b0434949f75ada23795f35bfc30355e8727295`.

## Configuration

The repository root contains `lab4exp.json`, a scarab-infra simulation descriptor.
It selects Golden Cove and all 20 SPEC2017 rate_int_v2 input names and their 59
selected SimPoints. Both `baseline` and `final` run, giving 118 simulations.
Baseline disables the data-prefetch framework and its configured instances.

Final settings: 256 table entries, degree 2, internal window cap 8, initial lead
16 learned strides, and training threshold 4. Direct DCACHE fill and scheduling
are enabled. No MLC- or LLC-trained instance is configured. See the JSON for all
explicit command-line parameters. `scarab_head` instructs this scarab-infra
version to build the committed HEAD of `scarab_path`; commit the final sources
before running. Start through `sci --sim`: this infra version resolves the
`scarab_head` alias there and builds its commit as needed. Its standalone
`--build-scarab` entry can instead treat that alias as a literal cache filename.
No `SCI_ALLOW_SCARAB_CURRENT` override is needed.

## Prerequisites and local paths

Use the course scarab-infra environment, its build dependencies/Docker setup,
workload metadata, and the same authorized memtraces. Traces and container
images are external inputs and are not stored in this repository. Initialize
the repository's declared submodules/dependencies as required by the course
build setup.

Before running, edit these environment-specific fields in a copy of
`lab4exp.json`: `root_dir`, `application_dir`, `scarab_path`, and `traces_dir`.
`scarab_path` must point to this submitted checkout. Keep the architecture,
simulation selection and prefetcher parameters unchanged. The descriptor uses
the trace warmup from course metadata (`warmup: null`), as the reported runs did.
Those runs used 50M full warmup and approximately 10M measured instructions.
Verify that your trace metadata selects the same intervals. Actual native
instruction counters, rather than an assumed exact instruction count, enter
the reported IPC calculation.

## Build and simulate

After setting paths, copy the descriptor into scarab-infra's `json` directory.
For the original directory layout:

```bash
cp /home/zxie/cs220/scarab/lab4exp.json /home/zxie/cs220/scarab-infra/json/lab4exp.json
cd /home/zxie/cs220/scarab-infra
SCI_KEEP_DOCKER_IMAGES=1 ./sci --sim lab4exp
./sci --status lab4exp
```

The experiment writes under `<root_dir>/simulations/lab4exp`. It must complete
all 118 runs. The passive observer writes request-event CSVs for quality
measurement in each enabled run directory. These logs can be large. Their
state never feeds prediction, training, replacement or memory scheduling.
The older address/signature profiling is disabled by default.

## Generate the two reported tables

Python 3 and its standard library are sufficient. From this repository root,
using the adjusted descriptor and experiment directory:

```bash
python3 lab4_reproduce/summarize.py \
  --descriptor /home/zxie/cs220/scarab-infra/json/lab4exp.json \
  --results-root /home/zxie/simulations/lab4exp \
  --output /home/zxie/simulations/lab4exp/reproduced_tables
```

This writes `DCACHE_Results.csv`, `MLC_Results.csv`, and a per-run audit. It reads
native `core.stat.0.out` and `memory.stat.0.out` counters rather than derived IPC
in `collected_stats.csv`. The accompanying `simpoint_weights.json` preserves
the normalized selected-SimPoint weights used for the submitted results.

Within each input, IPC divides weighted measured instructions by weighted
cycles. Coverage measures net correct-path demand-miss reduction, including
stores and MLC instruction fetches. Accuracy measures useful requests among
newly allocated prefetch requests during measurement. Timeliness measures
timely requests among useful requests. All quality credits retain the
original target and include speculative demand uses. Warmup-origin allocations
are excluded. Unused requests at the interval boundary remain unused within
that interval. See `lab4_reproduce/METHODS.txt` for the full definitions.

Final allocates no MLC-target requests, so MLC accuracy and timeliness are N/A.
MLC demand misses and coverage still enter the results. Zero denominators
remain N/A. Negative coverage is retained.

## Reference results and storage

An independent local clone of commit `f762d80` compiled through `sci --sim`
and completed both baseline and final on mcf_r/85716. All eleven recorded source
hashes, six native counters per configuration, and prefetch quality counts
matched the frozen reported run exactly. Baseline IPC was 0.756077106 and final
IPC was 1.008030989, giving 1.333238343x speedup for that SimPoint. Final DCACHE
quality counts were 98,560 allocations, 79,161 timely uses, and 18,182 late uses.
This smoke test verifies the submitted source and build/run path; it is not a
claim that all 118 runs were repeated from the fresh clone.

The final evaluation obtained a 3.236574% geometric mean IPC improvement over
the 20 inputs. Weighted full-input speedups were approximately 1.458474 for
gcc_r_3 and 1.246642 for mcf_r. Each input uses the same final parameters.

Conservative metadata accounting totals 211,964 bytes (about 207 KiB), including
the predictor, framework queues, cache prefetch markers/IDs and a control-state
allowance. Offline diagnostic storage is excluded because it cannot influence
the simulated hardware. `lab4_reproduce/source_sha256.json` records the source
hashes used for the reported runs.
