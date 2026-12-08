# Running benchopt in parallel

Benchopt parallelises at the granularity of one **(dataset, objective, solver,
repetition) with unique parameters** — each such configuration is an independent
task. There are three backends: `loky` (local, default), `dask`, and `submitit`
(SLURM). Do not write your own sbatch script or job array around
`benchopt run`, e.g. one task per repetition with `-r 1`: launch it with
`--parallel-config` (see [SLURM](#slurm-submitit) below). benchopt already
submits each run (repetitions included) as its own job, writes one result file
with the right repetition indices, and its cache skips finished runs on
relaunch.

## Local: `--n-jobs`

```bash
benchopt run . -j 4      # 4 local workers via joblib/loky
```

- Default is sequential (`n_jobs=1`). `-j/--n-jobs N` runs N tasks at once.
- joblib caps C-level (BLAS) threads to avoid oversubscription, so an individual
  parallel run can be **slower** than the same run sequentially. Do **not**
  compare wall-times measured under different `-j` values against each other —
  use a sequential run for timing-sensitive comparisons.

## Grouping runs to cut overhead: `--group-by`

When each run carries heavy fixed setup (loading a large dataset, GPU init, or
scheduling a job), running every configuration separately is wasteful.
`--group-by` collapses the runs sharing one or more axes into a single batch, run
as one unit, so that setup is paid once and reused — on **any** backend
(in-process reuse for `loky`/`dask`, fewer jobs for `submitit`). It never changes
the results, only how runs are scheduled.

```bash
benchopt run . --group-by dataset,objective    # hold these constant per batch
```

- Axes: `dataset`, `objective`, `solver`, `repetition`; comma-separated,
  outermost first. Also settable as `group_by:` in the parallel config (CLI wins).
- **Order controls reuse:** consecutive runs in a process skip `get_data` and
  `set_data` when their dataset/objective did not change. `set_objective` and
  `run` are always called; the solver instance keeps its attributes, so reuse
  across runs must be coded in the solver. States are released once a run uses
  another component (at most one per component in memory). The listed axes
  come first: `--group-by solver` keeps the solver instance but reloads each
  dataset per solver. Don't rely on `self` attributes surviving across
  components; `warm_up` runs once per solver and process.
- **`keep_state` for data-independent state:** list in a solver's
  `keep_state = ("model",)` what does not depend on the data (model weights).
  It survives a new dataset/objective for the same solver instance, and is
  freed once the runs move to another solver. With the default order the
  solver changes between runs, so pair it with `--group-by solver`.
- `repetition` shares a cross-validation fold across solvers (e.g.
  `dataset,objective,repetition`; `dataset`/`objective` must precede it). The
  fold data must be solver-independent — if `set_data` calls
  `get_seed(use_solver=True)`, benchopt raises a clear error.

## Cluster: `--parallel-config <file.yml>`

A YAML file selects the backend and configures it. The only required key is
`backend`; everything else is backend-specific. `--n-jobs` still applies (it is
injected as `n_jobs` into the config).

```bash
benchopt run . --parallel-config config_parallel.yml
```

### SLURM (`submitit`)

```yaml
# config_parallel.yml
backend: submitit
slurm_time: 01:00:00          # max runtime per job
slurm_gres: gpu:1             # 1 GPU per job
slurm_additional_parameters:
  cpus-per-task: 10
  account: ACC@NAME
```

- Install with `pip install benchopt[submitit]`.
- The launching `benchopt run` waits for the jobs and collects their results, so
  run it on the login node inside tmux or screen. Solvers that need different
  environments take one launcher per environment, each started from that
  environment.
- Cluster-specific settings (account, QoS, constraint, `module load` lines) go in
  the config: `slurm_additional_parameters` for sbatch options, and `slurm_setup`
  for lines added to the job script before the run.
- If the launcher dies (lost tmux session, login node reboot), the submitted jobs
  keep running and cache their results. Re-run the same command to get the
  finished runs from the cache and resubmit only the missing ones, or append
  `--collect` to write the results of the finished runs without submitting
  anything.
- Each unique configuration is submitted as one job in a **job array**. Logs land
  in `./benchopt_run/` inside the benchmark dir.
- Every `slurm_*` key is forwarded to `submitit.AutoExecutor.update_parameters`,
  so any submitit/SLURM parameter is available.
- By default there is **no cap** on simultaneous jobs; set
  `slurm_array_parallelism: N` to limit concurrency when the scheduler requires it.
- `group_by` (see "Grouping runs" above) collapses runs into single jobs to cut
  scheduling overhead. `batch_n_jobs: N` (parallel config, `submitit` only) then runs each
  batch on N workers inside its job — request the matching CPUs (e.g.
  `slurm_cpus_per_task`) or they oversubscribe. `-1` uses all the job's CPUs. Runs with different SLURM configs
  are never grouped together.

### Dask

```yaml
backend: dask
dask_address: 127.0.0.1:8786   # attach to a running scheduler
```

- Install with `pip install benchopt[dask]`. `dask_*` keys configure the
  `Client`; with no `dask_address`, a local cluster is started with `--n-jobs`
  workers. `coiled_*` keys spin up a Coiled cloud cluster instead.

## Timeout interaction

- `--timeout SECONDS` (or `10m`/`2h`) is the **per-solver** wall-clock budget;
  `--no-timeout` removes it (the two flags are mutually exclusive).
- Under `submitit`, if you do **not** set `slurm_time`, benchopt derives the job's
  SLURM time limit as **1.5 × `--timeout`**, times the number of runs the job
  executes serially when `group_by` batches them. If a solver legitimately runs
  longer than that (slow startup, large data), set `slurm_time` explicitly or the
  scheduler will kill the job before the solver finishes.

## Per-solver and per-run SLURM overrides

The config used for a run is merged in order — **benchmark config < solver
static < run-specific** — so later layers win:

```python
class Solver(BaseSolver):
    name = "gpu-solver"
    # static per-solver override
    slurm_params = {"slurm_partition": "gpu", "slurm_gres": "gpu:1"}
    # per-run override: any `parameters` key prefixed with `slurm_` is swept
    # into the SLURM config for that run
    parameters = {"slurm_nodes": [1, 2]}
```

Runs with different SLURM parameters are dispatched as **separate job arrays**.
The config is computed for each run, in the context of the run, so a
`slurm_params` property can use `self.dataset_` and the global
`--parallel-config` as `self.parallel_config_` (but not
`self.run_parallel_config_`, which depends on it).

`skip` runs on the front node. To skip a GPU solver whose jobs get no GPU, call
`gpu_available(self)` from `benchopt.helpers.requires_gpu` in `skip`: it reads
the merged SLURM config of the run's solver (`gres`, `gpus_per_node`, ...).
`self.run_parallel_config_` gives that config for more
advanced skip config.

## Caching across nodes and machines

- Results are cached with `joblib.Memory` keyed on code + parameters, identically
  to a sequential run. On a cluster this "just works" **only with a shared
  filesystem** across the nodes — otherwise each node caches locally.
- `--collect` reads already-cached results without launching new work (useful to
  build the report while a big array is still running); it forces the local
  `loky` backend regardless of the config.
- To combine results produced on **machines without a shared filesystem**, run
  each separately and `benchopt merge` the parquet outputs (see
  [results.md](./results.md)).

## Stopping a run

- **Local (`loky`/`dask`):** pressing **Ctrl+C** on the main process is
  sufficient — joblib sends the signal to all workers and they exit cleanly.
- **SLURM (`submitit`):** Ctrl+C stops the orchestrator but the already-submitted
  SLURM jobs keep running independently. You must cancel them explicitly:
  ```bash
  scancel <jobid>          # cancel a single job or array
  scancel --user=$USER     # cancel all your pending/running jobs
  ```
  Job IDs are printed when the run starts and are also visible with `squeue -u $USER`.

## Doc links

- Distributed / cluster runs: https://benchopt.github.io/stable/user_guide/distributed_run.html
- CLI reference: https://benchopt.github.io/stable/user_guide/CLI_ref.html
