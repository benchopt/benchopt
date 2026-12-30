# Debugging a benchopt benchmark from Python

Paste [`assets/debug_snippet.py`](./assets/debug_snippet.py) into the benchmark directory as a starting point.

When something in a benchmark misbehaves, you usually do not want a full
`benchopt run`: caching, conda envs, parallel workers and the convergence loop
all sit between you and the line that breaks. The `Benchmark` object lets you
load and call the exact same classes the runner uses, in a plain interpreter,
so you can step through `get_data`, `set_data` and `evaluate_result` directly.

Run these snippets from the benchmark directory (the folder holding
`objective.py`), e.g. `python -i debug.py` or a notebook.

> **Gotcha — `--timeout` is not strictly enforced.** It is only checked at each
> evaluation, so `run_once` solvers ignore it entirely, and an iterative solver
> can overrun: the check fires just before the timeout, the solver keeps running
> more iterations, and the timeout only trips at the *next* evaluation — which
> can be arbitrarily far. Don't rely on it as a hard wall-clock cap.

## Load the benchmark

```python
from benchopt.benchmark import Benchmark

bench = Benchmark(".")                       # path to the benchmark dir
```

This discovers `objective.py`, `datasets/` and `solvers/` the same way the CLI
does, so the classes you get back behave identically to a real run.

## Inspect a dataset and its data

`get_datasets()` returns the Dataset **classes** (not instances). Instantiate
one with its parameters, then call `get_data()`:

```python
datasets = bench.get_datasets()             # list of Dataset classes
Dataset = next(d for d in datasets if d.name == "my-dataset")

dataset = Dataset.get_instance(n_samples=100)   # apply parameters
data = dataset.get_data()                        # the dict passed to the objective
print(type(data), data.keys())
```

`get_instance(**params)` is the canonical constructor (it applies the class
`parameters` grid); use it instead of calling `Dataset()` yourself. It raises
on a name that is not a parameter. Set a grouped parameter such as
`'entity, target'` member by member, `get_instance(entity=..., target=...)`, or
with its grouped name and a tuple, `get_instance(**{"entity, target": (e, t)})`. The dict
returned by `get_data()` is exactly what the runner forwards to
`Objective.set_data(**data)`, so inspecting it here tells you what every solver
will actually receive.

Use the same mechanism in **unit tests** for benchmark components — never load
component files with `importlib` by path; it is fragile and prone to name
shadowing (see the *Name shadowing* pitfall below):

```python
Dataset, = bench.check_dataset_patterns(["my-dataset"], class_only=True)
module = inspect.getmodule(Dataset)      # reach module-level helpers
dataset = Dataset.get_instance(param=1)  # instances via the parameter grid
```

## Inspect the objective and replay evaluate_result

```python
Objective = bench.get_benchmark_objective()  # the Objective class
objective = Objective.get_instance()         # add params if the objective takes any

objective.set_data(**data)                   # same data dict as above
```

If `get_data` or `set_data` calls `get_seed` or `get_split`, or uses
`self.dataset_`, call it inside a run context, as in the solver section below.

`evaluate_result(**solver_result)` takes the keys that the benchmark's
`Solver.get_result()` returns — so the argument names are benchmark-specific
(commonly `beta=`, or `model=`/`dist=` for model-training benchmarks). Pass a
result you constructed yourself to exercise the metric code in isolation:

```python
metrics = objective.evaluate_result(model=my_model, dist=None)
print(metrics)                               # dict of objective values
```

If you only want the parameters a solver would receive, call
`objective.get_objective()` — that is the dict handed to
`Solver.set_objective(**...)`. In a run context, it first sets the data of the
context's dataset.

## Debug a solver

`get_solvers()` returns the Solver **classes**. You can drive the full solver
lifecycle by hand, which is the quickest way to find out *why* a solver
diverges, is skipped, or returns a malformed result — without the convergence
loop, caching or parallel workers around it:

```python
Solver = next(s for s in bench.get_solvers() if s.name == "my-solver")
solver = Solver.get_instance(lr=1e-3)        # apply solver parameters

# The run context gives `get_seed` and `self.dataset_` their run.
from benchopt.utils.run_context import RunContext
with RunContext(dataset=dataset, objective=objective, solver=solver,
                repetition=0):
    obj_dict = objective.get_objective()     # what the runner passes to the solver

    # Optional: solvers can opt out of an objective/dataset combination.
    reason = solver.skip()                   # a reason to skip, or None
    print("runs" if reason is None else f"skipped: {reason}")

    solver.set_objective(**obj_dict)         # hand the objective to the solver
    solver.run(10)                           # run to a stopping value
    result = solver.get_result()             # dict of quantities to evaluate
```

The meaning of `run`'s argument depends on `sampling_strategy`
(`'iteration'` → integer steps, `'tolerance'` → a tolerance, `'callback'` →
the solver calls a callback itself, `'run_once'` → runs a single time). For a
fast smoke test, `solver.run_once()` runs the solver exactly once. Then feed the
output straight into the metric code from the previous section:

```python
print(objective.evaluate_result(**result))  # close the solver → objective loop
```

This is the minimal reproduction of one point on a convergence curve. If
`evaluate_result(**result)` raises or returns nonsense, the mismatch is between
the keys in `get_result()` and the arguments `evaluate_result` expects — print
both to compare.

## Worked example: an eval oracle

A common use is validating the *evaluation* path on its own: load a known model
(e.g. a saved checkpoint) and confirm the objective reports what you expect,
without training anything.

```python
from benchopt.benchmark import Benchmark

bench = Benchmark(".")

# 1. Get the data the objective evaluates against.
Dataset = next(d for d in bench.get_datasets() if d.name == "fineweb")
data = Dataset.get_instance().get_data()

# 2. Some benchmarks expose a reference/oracle model through get_data();
#    otherwise load your own checkpoint here.
oracle_model = data["model"]                 # or torch.load("ckpt.pt"), etc.

# 3. Run the real metric code on it.
objective = bench.get_benchmark_objective().get_instance()
objective.set_data(**data)
print(objective.evaluate_result(model=oracle_model, dist=None))
```

If this prints sensible metrics, the eval path is sound and any weird curve in a
full run points at the *solvers*, not the objective.

## Common pitfalls and how to pin them

### Diverging curves and NaNs

For sequential solvers that are evaluated with varying compute budget,
benchopt watches the monitored objective (`key_to_monitor`, default
`objective_value`) and **stops the run with status `diverged`** as soon as that
value is `NaN` or worsens by more than `1e5` between two steps. A curve that
ends early with `diverged` in the dashboard is this guard firing, not a benchopt bug.

Both symptoms almost always originate in your code, so reproduce them with the
replay snippets above instead of staring at the curve:

- **NaN / inf in the metric.** Run `objective.evaluate_result(**result)` on the
  solver's output (or a hand-built one) and check each returned value with
  `np.isfinite`. NaNs usually come from the metric itself (`log(0)`, divide-by-
  zero, an empty slice) — isolate it here, with no solver in the loop.
- **Solver blow-up.** Drive `solver.run(...)` step by step and print the iterate
  norm; an exploding norm points at the step size / learning rate or a missing
  normalization, not the objective.
- **Watching the wrong key.** If divergence detection seems to trigger on the
  wrong quantity, make sure `key_to_monitor` names the metric you intend (it must
  be a key returned by `evaluate_result`).

### Curve stops early but status is not `diverged`

If a run's curve ends well before the iteration/epoch budget and the status is
**not** `diverged`, the default `SufficientProgressCriterion(patience=3)` stopped
it: it exits once the monitored objective fails to improve for 3 successive
evaluations (`eps=1e-10`). That is intended for convergence benchmarks, but it
silently truncates **fixed-budget training** (e.g. a DL solver meant to run N
epochs) as soon as the loss plateaus or is merely noisy — so the run looks
"done" far short of the budget. Fix it on the solver (or benchmark-wide on the
`Objective`) by pinning an explicit `stopping_criterion` such as `NoCriterion`
or `SingleRunCriterion`. See [add-solver.md](./add-solver.md) for the fix.

### Stale-cache surprises

`benchopt run` caches each `(solver, dataset, rep)` with `joblib.Memory`, keyed on
the **function source + parameters**. Editing a solver's own `.py` invalidates its
cache automatically — but changes that don't alter that function's source do
**not**, so you can silently get old numbers after:

- editing an **imported helper module** (the solver source is unchanged),
- changing a **data file** or external resource `get_data()` reads,
- upgrading a **dependency** that changes results.

If a result looks wrong or "didn't update after my edit", bust the cache:

```bash
benchopt run . -f my-solver        # force re-run of one solver (-f repeatable)
benchopt run . --no-cache          # ignore the cache entirely for this run
```

The `Benchmark(".")` workflow in this skill bypasses the cache completely, so
re-deriving a suspicious value here and comparing it to the run is itself the
quickest way to confirm the cache was stale.

### Name shadowing: the `datasets/` directory

In a plain script, `import datasets` (or anything that triggers it) may resolve
to Hugging Face's `datasets` package instead of the benchmark's local
`datasets/` folder, or vice-versa, depending on `sys.path`. **Do not import the
benchmark's modules by hand** — always go through `Benchmark(".")`, which loads
each dataset/objective from its file path and sidesteps the name clash entirely.

## Catch design problems early with the test suite

Before (or instead of) hand-driving classes, `benchopt test .` runs benchopt's
built-in suite against your code — it exercises the same `get_data` → `set_data`
→ `run` → `evaluate_result` contracts as the snippets above and fails loudly on
the design mistakes that are painful to discover during a full run:

```bash
benchopt test .                       # full suite in a temporary env
benchopt test . -k my-solver          # pytest args pass through (scope the run)
benchopt test . --env-name myenv      # reuse/inspect a named conda env
```

Point the tests at a small, fast case: set the objective's `test_dataset_name`
and give each Dataset/Objective/Solver a `test_config` with cheap parameters. For
the full list of checks and the test-config reference, see
https://benchopt.github.io/stable/benchmark_workflow/test_benchmark.html

## Tips

- For an error *inside* a real run, `benchopt run . --pdb` drops into the
  debugger at the failing line — reach for the Benchmark object when you want to
  reproduce or probe the code outside the run loop.
- To make a run **fail fast** on the first error (abort with the traceback and
  a non-zero exit) without a debugger and without the extra logging of
  `BENCHOPT_DEBUG`, set `BENCHOPT_RAISE_ON_ERROR=true` — handy for CI or a
  competition worker where errors must surface instead of being scored as a
  failed cell.
- Everything here uses the installed benchmark code in the current environment;
  no conda env, caching or parallelism is involved, so edits to the benchmark's
  `.py` files take effect on the next `Benchmark(".")` / re-import.

## Doc links

- Benchmark structure & workflow: https://benchopt.github.io/stable/benchmark_workflow/index.html
- Objective / Dataset / Solver API: https://benchopt.github.io/stable/user_guide/API_ref.html
- Class customization & parameters: https://benchopt.github.io/stable/user_guide/class_customization.html
- Testing a benchmark (test_config): https://benchopt.github.io/stable/benchmark_workflow/test_benchmark.html
