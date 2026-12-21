# Adding a dataset

Start from the template: [`assets/dataset.py`](./assets/dataset.py).

A dataset lives in `datasets/<name>.py` as `class Dataset(BaseDataset)` and
must produce data the benchmark's `Objective` can consume. After each change,
run `benchopt test . --skip-install` for the design checks and a quick
`benchopt run . -d <name> -s <solver> -n 5` smoke test.

## Data flow

`get_data()` must return a dict; benchopt calls `Objective.set_data(**data)` with it.
Keep the payload **generic** — expose optional callables (e.g. `moments_fn`) the
objective uses when present, rather than baking solver-specific assumptions into the data.

## Parameters

`parameters` is a class variable (dict of name → list of values); benchopt runs
the cartesian product — each combination is a distinct dataset instance — and
exposes each selected value as `self.<name>`. Override from the CLI with
`-d "<name>[param=value]"`.

## Tags

Set the optional class-level `tags` list to group related datasets:

```python
tags = ["easy", "small"]
```

Keep `tags` a literal list of strings (without whitespace, commas, or brackets)
so benchopt can read it statically via AST even when requirements are not
installed. Select tagged datasets with `-d tag:small` or boolean expressions
like `-d "tag:easy and not tag:large"`. Dataset tags are also recorded in
the `dataset_tags` result column.

## Requirements and imports (install detection)

benchopt decides a dataset is installed by **importing the module and catching
`ImportError`**, so:

- **Import third-party deps at module top level** — never function-locally and
  never in a `try`/`except` fallback; let `ImportError` propagate. A silent
  fallback makes benchopt mark the dataset *installed*, then fail cryptically at
  run time. This applies to imported `benchmark_utils` helpers too.
- Set `requirements` to exactly what the dataset needs (`["pip::pkg"]`,
  `["chan::pkg"]`) as a **literal list of strings** — benchopt reads it
  statically via `ast`, so a computed value is not parsable.
- `requirements` and `parameters` are merged with those of the base classes, so
  a shared base in `benchmark_utils` declares the common ones and each dataset
  lists only its own. `"__inherit__": False` in `parameters` drops the inherited
  parameters.
- Avoid `safe_import_context` except for class-body attributes that reference an
  imported name at definition time.
- Ship a zero-dependency `Simulated` dataset in its own file
  (`datasets/simulated.py`) so there is always a no-install smoke test —
  important when the real dataset has heavy deps (e.g. torch), since sharing a
  file would pull them in even for the smoke test.

## Class customization

### Locating data files: get_data_path()

Use `get_data_path()` (from `benchopt.config`) instead of hardcoding paths
relative to `__file__`. It returns `<benchmark>/data/` by default and respects
`data_home` / `data_paths` overrides in `benchopt.cfg`, so users can point at an
existing data store without touching the code:

```python
from benchopt.config import get_data_path

def get_data(self):
    path = get_data_path() / f"{self.dataset_name}.pkl"
    ...
```

With a named key (`get_data_path("my_dataset")`), the path can be individually
overridden in `benchopt.cfg`:
```ini
[benchmark]
data_paths = {"my_dataset": "/scratch/datasets/my_dataset"}
```

### Controlling randomness

For **stochastic** data generation, seed from `self.get_seed(use_repetition=True)`
(call it in `get_data`) so `--n-repetitions N` yields N genuinely different draws;
a bare `self.get_seed()` returns the same seed every repetition. Add
`use_dataset=True` to also vary the seed across datasets, so different datasets
don't share the same draw.

This includes a train/test split made in `get_data`. Do not declare a `seed` or
`random_state` parameter: a fixed parameter gives every repetition the same
draw, and seeds belong to `get_seed` and `benchopt run --seed`.

### Optional methods

`skip(self) -> str | None`: return a reason string to skip incompatible
parameter combinations, or `None`/no return to run; any other value raises.
It is checked before launching any run, when no objective or solver is chosen
yet.

`prepare()` — expensive one-time setup (downloads, extraction, heavy
preprocessing), cached by joblib and triggered only by `benchopt prepare .`
(`benchopt run` does **not** call it); `get_data()` then just loads the prepared
artefacts. Ideally each `Dataset` instance downloads only the files it needs:

```python
from benchopt.config import get_data_path

def prepare(self) -> None:
    dest = get_data_path() / f"{self.dataset_name}.pkl"
    if dest.exists():
        return                          # idempotent
    dest.parent.mkdir(parents=True, exist_ok=True)
    _download(self.dataset_name, dest)  # fetch only this file
```

- `prepare()` must be **idempotent**; list params that don't affect its output in
  `prepare_cache_ignore` (or set it to `"all"` to run at most once per class).
- Since bare `benchopt run` skips `prepare()`, share an idempotent
  `_ensure_prepared()` guard between `prepare()` and `get_data()` if you want the
  dataset to self-heal on first use without an explicit prepare step.

## Testing

`test_config` is the main hook: a flat dict of **single** parameter values (not
lists) that `benchopt test` uses to instantiate the dataset in a tiny, fast
config, e.g. `test_config = {"n_samples": 10, "n_features": 5}`. See
[debug.md](./debug.md) for what the suite checks.

`test_parameters` is a legacy fallback, Dataset-only: a grid of variants (same
shape as `parameters`) used only by `test_solver_run`. benchopt tries each
combination in turn and the test passes as long as one is compatible with the
solver. Prefer `test_config` for a single fast case; reach for `test_parameters`
only when solvers need different dataset variants to pass.

## Validate

- `benchopt test . -k <Dataset>` to exercise the test config (fast design
  checks; add `--skip-install` if your env can't build isolated envs).
- `benchopt run . -d <name> -s <solver> -n 5` as a smoke test — pick a fast
  solver, as a real run can be slow.
- `flake8 .` or `ruff check .` on the changed file.

## Doc links

- Class config (parameters, requirements, prepare, hooks): https://benchopt.github.io/stable/user_guide/class_customization.html
- Controlling randomness: https://benchopt.github.io/stable/user_guide/controlling_randomness.html
- API reference: https://benchopt.github.io/stable/user_guide/API_ref.html
