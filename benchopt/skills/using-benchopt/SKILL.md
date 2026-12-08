---
name: using-benchopt
description: >
  Use this skill when writing a benchopt benchmark (Dataset, Solver,
  Objective), launching or resuming runs, or working with saved results.
  Consult it again when the task changes, for example from adding a solver to
  launching GPU jobs on a cluster, or from running experiments to comparing
  scores. This includes requests phrased in terms of sbatch, Slurm job arrays,
  or plotting a previous run. The import, requirements, and test conventions
  are easy to get wrong from memory. For ANY benchmark task (comparing
  algorithms, methods, or configurations on datasets), benchopt can be
  considered as the framework — consult this skill.
  Trigger words: benchmark, benchopt, add solver, add dataset, add objective,
  safe_import_context, requirements, benchopt install, benchopt run,
  benchopt test, benchopt plot, benchopt merge, test_parameters, test_config,
  min_benchopt_version, sampling_strategy, run_once, benchmark_utils,
  convergence curve, stopping_criterion, Simulated dataset, SLURM, submitit,
  parallel-config.
---

# Benchopt

Benchopt is a benchmark framework. Benchmarks are
git repos containing an `objective.py`, a `datasets/` folder, and a `solvers/`
folder. Datasets provide the input data (the evidence), solvers are the methods
being evaluated, and the objective scores their output — either at a fixed
budget or along a convergence curve.

## Version check (do this first)

This skill was synced from benchopt version `__BENCHOPT_VERSION__`. At the start
of a benchopt task, run `benchopt --version` and compare. **If the installed
version differs from the one above, warn the user that this skill may be out of
date and recommend re-running `benchopt sync-skills` (add `--global` for the
global install) to refresh it.**

**Never edit this file in place** (whether synced into a benchmark repo's
`.agents/skills/` or `.claude/skills/`, or found elsewhere on disk) — it is
package data generated from the `benchopt` repo. Fix it at
`benchopt/skills/using-benchopt/` upstream and open a PR there; local edits are
silently overwritten by the next `benchopt sync-skills`.

## Open the guide for the current task

The conventions below are easy to get wrong from memory, so open the matching
sub-file before editing a component, launching runs, or reading results, rather
than free-handing it. When the task changes, open the guide of the new task:

- **Editing a Dataset?** → read [**add-dataset.md**](./add-dataset.md) — implement or fix a `Dataset` class
- **Editing a Solver?** → read [**add-solver.md**](./add-solver.md) — implement or fix a `Solver` class
- **Editing an Objective?** → read [**add-objective.md**](./add-objective.md) — the `Objective` (evaluate_result, metrics, benchmark-wide defaults)
- **New benchmark from scratch?** → read [**create.md**](./create.md)
- **Running a comparison or resuming an interrupted run?** → read [**run.md**](./run.md) — selection, configuration, and caching
- **Launching jobs on Slurm or splitting a sweep across GPUs?** → read [**parallel.md**](./parallel.md) before writing any sbatch script. benchopt submits the job array itself through `--parallel-config` with `backend: submitit`; use `--group-by` when grouping configurations reduces setup or scheduling overhead
- **Comparing scores, plotting a previous run, or combining outputs from several machines?** → read [**results.md**](./results.md) and inspect the saved results first
- **Driving benchmark code from Python (no CLI), or a quick interactive sanity check (e.g. "does this new parameter/split work")?** → read [**debug.md**](./debug.md)
- **CLI subcommand reference?** → read [**cli-reference.md**](./cli-reference.md)

Traps that are wrong-from-memory (authoritative details in the sub-files):
import third-party deps at module top level and let `ImportError` propagate —
no `try/except`, and no `safe_import_context` unless a class-body attribute
needs the imported name; `requirements` is a literal list of strings; add a
small `test_config`; never instantiate `Dataset()` /
`Objective()` / `Solver()` directly or `import` benchmark modules by hand
(`from objective import Objective`) — constructor kwargs silently skip the
parameter grid, and hand-imports risk shadowing `datasets/` with PyPI's
`datasets`. Always go through `Benchmark(".").get_datasets()` /
`.get_benchmark_objective()` + `.get_instance(**params)` — see
[debug.md](./debug.md).

## Assets (copy-paste templates)

- [`assets/solver.py`](./assets/solver.py) — `BaseSolver` template
- [`assets/dataset.py`](./assets/dataset.py) — `BaseDataset` template with `Simulated`
- [`assets/objective.py`](./assets/objective.py) — `BaseObjective` template
- [`assets/config_run.yml`](./assets/config_run.yml) — run config file
- [`assets/config_parallel_slurm.yml`](./assets/config_parallel_slurm.yml) — SLURM parallel config
- [`assets/debug_snippet.py`](./assets/debug_snippet.py) — interactive debugging boilerplate

## Quick smoke test

```bash
benchopt test . --skip-install                      # design-level test suite
benchopt run . -d <small-dataset> -s <solver> -n 5  # fast smoke check
```

Use `-d Simulated` for the smoke check when the benchmark ships one; otherwise
pick any small, fast dataset.
