import os
import re
import json
import hashlib
import tempfile
import warnings
from pathlib import Path
from functools import cached_property
from dataclasses import dataclass, field, replace as dc_replace
from .run_context_mixin import RunContextMixin


class RunContextError(ValueError):
    """Raised when a component requested from the run context is absent from
    it (e.g. the solver while no solver is chosen yet). Carries ``component``
    so callers can tailor the message.
    """

    def __init__(self, component, message):
        super().__init__(message)
        self.component = component


def _sanitize_path_component(name):
    """Replace filesystem-unsafe characters in a component name.

    Solver/dataset/objective names may contain parameter values with
    characters such as '/' that would split a path segment unexpectedly.
    Replace every run of such characters with '_'.
    """
    return re.sub(r'[/\\:*?"<>|]+', '_', name)


@dataclass
class RunContext:
    """Context for one benchmark run (dataset × objective × solver × rep).

    Holds the components of the run and everything needed to compute
    reproducible seeds, locate the per-run artifact directory, and carry
    runtime flags. It is attached to its components only while benchopt calls
    their methods, with ``with run_context:``.

    Config fields (set once in ``_run_benchmark``):
        run_output_base, checkpoint_base, checkpoint_mode, pdb,
        parallel_config, base_seed

    Per-run fields (filled by ``for_run`` for each dataset × objective ×
    solver × rep):
        dataset, objective, solver, repetition

    ``run_parallel_config`` is derived from them on first use.
    """
    # Config fields — set once per benchmark invocation
    run_output_base: Path | None = None
    # Folder of the checkpoints, None to use a temporary one for each run.
    checkpoint_base: Path | None = None
    # 'resume' to reuse the checkpoints, 'rescore' to also evaluate them
    # again, 'refresh' to remove them first, and 'off' to use a temporary
    # folder for each run.
    checkpoint_mode: str = 'resume'
    pdb: bool = False
    # Parallel config of the benchmark, as given by `--parallel-config`.
    parallel_config: dict | None = field(default=None, repr=False)
    base_seed: int | str = ""
    # Per-run fields — cloned/updated for each (dataset, obj, solver, rep).
    # A field left as None means the corresponding component is not available
    # in this context (e.g. objective/solver/repetition during prepare) and
    # requesting its seed raises a clear error in get_seed.
    # A component can be a placeholder name, e.g. to test a dataset alone.
    dataset: RunContextMixin | str | None = field(default=None, repr=False)
    objective: RunContextMixin | str | None = field(default=None, repr=False)
    solver: RunContextMixin | str | None = field(default=None, repr=False)
    repetition: int | None = None
    # Checkpoint to restart the solver from, None for a fresh start.
    checkpoint: object = field(default=None, repr=False)
    # Contexts of the components before entering this one, to restore them.
    _previous: list = field(default_factory=list, repr=False, compare=False)

    def get_seed(self, class_name, use_objective=False, use_dataset=False,
                 use_solver=False, use_repetition=False):
        """Compute a deterministic integer seed for a given component."""
        use_flags = {
            "base_seed": (True, str(self.base_seed)),
            "objective": (use_objective, self._name('objective')),
            "dataset": (use_dataset, self._name('dataset')),
            "solver": (use_solver, self._name('solver')),
            "repetition": (use_repetition, self._name('repetition')),
            "class": (True, class_name.lower()),
        }
        for component, (use, value) in use_flags.items():
            if use and value is None:
                raise RunContextError(
                    component,
                    f"get_seed(use_{component}=True) was called but no "
                    f"{component} is defined in the current run context. This "
                    "happens for instance during `benchopt prepare`, where "
                    "only the dataset is available. Make sure the seed only "
                    "depends on components defined where get_seed() is called."
                )
        hash_list = [v if use else "*" for use, v in use_flags.values()]
        digest = hashlib.sha256("_".join(hash_list).encode()).hexdigest()
        return int(digest, 16) % (2**32 - 1)

    def get_run_output_path(self):
        """Return the per-run artifact directory, creating it on first call."""
        if self.run_output_base is None:
            raise RuntimeError(
                "get_run_output_path() is only available when running via "
                "'benchopt run' (not 'benchopt test' or --no-cache)."
            )
        path = (
            self.run_output_base
            / _sanitize_path_component(self._name('dataset'))
            / _sanitize_path_component(self._name('objective'))
            / _sanitize_path_component(self._name('solver'))
            / f"rep_{self.repetition}"
        )
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def _training_components(self):
        """Components that define the training of the run.

        A component with ``eval_parameters = "all"`` only changes how the
        trained solver is evaluated, e.g. a dataset that is only used to score
        a pretrained model.
        """
        return [
            name for name in ('dataset', 'objective', 'solver')
            if self.get_component(name).eval_parameters != "all"
        ]

    @property
    def _checkpoint_params(self):
        """What defines the training of the run, as a JSON string.

        It holds the seed, the repetition and the components without their
        ``eval_parameters``. A component with ``eval_parameters = "all"`` is
        left out, its name included. Their code is left out, so that fixing a
        solver does not lose its checkpoints.
        """
        params = dict(
            seed=self.base_seed, repetition=self.get_component('repetition')
        )
        for name in self._training_components:
            component = self.get_component(name)
            params[name] = dict(name=component.name, parameters={
                k: v for k, v in component._parameters.items()
                if k not in component.eval_parameters
            })
        return json.dumps(params, sort_keys=True, default=str, indent=1)

    @property
    def checkpoint_path(self):
        """Checkpoint directory of the run, which may not exist yet.

        It is named with a hash of what defines the training of the run.
        """
        base = self.checkpoint_base
        if base is None or self.checkpoint_mode == 'off':
            base = Path(self._tmp_checkpoint_base.name)
        params = self._checkpoint_params.encode()
        return base / hashlib.sha256(params).hexdigest()[:16]

    def get_checkpoint_path(self):
        """Return the checkpoint directory of the run, creating it if needed.

        What defines the training is stored in ``benchopt_params.json``, to
        find the directory of a run. The hashes of the files of the dataset
        and of the solver are stored in ``benchopt_code.json``, to warn when
        a checkpoint is reused with another code. A component with
        ``eval_parameters = "all"`` is not checked, as the runs of several
        such components can share the checkpoints.
        """
        path = self.checkpoint_path
        path.mkdir(parents=True, exist_ok=True)
        params_file = path / "benchopt_params.json"
        if not params_file.exists():
            # Written once, with a rename so that it is never half written.
            tmp_file = params_file.with_suffix(f".tmp{os.getpid()}")
            tmp_file.write_text(self._checkpoint_params)
            os.replace(tmp_file, params_file)
        code = {
            name: type(self.get_component(name))._file_hash
            for name in ('dataset', 'solver')
            if name in self._training_components
        }
        code_file = path / "benchopt_code.json"
        stored = {}
        if code_file.exists():
            stored = json.loads(code_file.read_text())
        changed = [name for name in stored if stored[name] != code[name]]
        if changed:
            warnings.warn(
                f"The code of the {' and '.join(changed)} changed since the "
                f"checkpoints of {self.solver} were stored in {path}. They "
                "are reused. Use `--checkpoint refresh` to train again.",
                UserWarning
            )
        if stored != code:
            tmp_file = code_file.with_suffix(f".tmp{os.getpid()}")
            tmp_file.write_text(json.dumps(code))
            os.replace(tmp_file, code_file)
        return path

    @cached_property
    def _tmp_checkpoint_base(self):
        """Temporary folder for the checkpoints, removed with the context."""
        return tempfile.TemporaryDirectory(prefix="benchopt_checkpoints_")

    @property
    def run_id(self):
        """Short hash of the seed, the components and the repetition."""
        names = [str(self.base_seed)] + [
            str(self.get_component(name))
            for name in ('dataset', 'objective', 'solver', 'repetition')
        ]
        return hashlib.sha256("_".join(names).encode()).hexdigest()[:16]

    def for_run(self, objective, dataset, solver, repetition):
        """Clone the context with the per-run fields.

        Enter the returned context (``with ctx:``) to attach it to the
        components while calling their methods.
        """
        return dc_replace(
            self, objective=objective, dataset=dataset, solver=solver,
            repetition=repetition, _previous=[],
        )

    def _name(self, name):
        """Return the name of a component or the repetition, None if unset."""
        value = getattr(self, name)
        return None if value is None else str(value)

    def get_component(self, name):
        """Return the run attribute ``name``, e.g. a component or the run id.

        Raise if a component or the repetition is absent from the context.
        """
        value = getattr(self, name)
        optional = ('parallel_config', 'run_parallel_config', 'checkpoint')
        if value is None and name not in optional:
            raise RunContextError(
                name,
                f"No {name} is defined in the current run context. The "
                f"{name} is not chosen yet, e.g. in the `skip` or "
                "`get_data` of a component before it, or during "
                "`benchopt prepare`."
            )
        return value

    @cached_property
    def run_parallel_config(self):
        """Parallel config of the workers that run this run.

        With ``submitit``, the SLURM config of the jobs merged with the
        ``slurm_params`` of the solver, if it is chosen. None for a local run.

        It sets how the run is dispatched. It is computed once, on first use,
        so a collected run, which is not dispatched, does not need the backend
        installed. It is computed in the run context, as a ``slurm_params``
        property can use the components of the run.
        """
        config = self.parallel_config or {}
        if config.get('backend', 'loky') == 'loky':
            config = None
        elif config['backend'] == 'submitit':
            from ..parallel_backends.slurm_executor import (
                get_run_slurm_config
            )
            config = dict(backend='submitit', **get_run_slurm_config(self))
        return config

    @cached_property
    def _stopping_criterion(self):
        """Stopping criterion of the run, with its sampling strategy set.

        The solver's settings, including ``get_next``, take precedence over
        the objective's ones, which apply to the whole benchmark. A solver
        whose strategy is 'run_once' runs once, whatever the objective's
        criterion.
        """
        from ..stopping_criterion import SingleRunCriterion
        from ..stopping_criterion import SufficientProgressCriterion
        solver = self.get_component('solver')
        objective = self.get_component('objective')
        strategy = solver.sampling_strategy
        criterion = getattr(solver, 'stopping_criterion', None)
        if criterion is None:
            strategy = strategy or objective.sampling_strategy
            criterion = (
                SingleRunCriterion() if strategy == 'run_once' else
                getattr(objective, 'stopping_criterion', None)
                or SufficientProgressCriterion()
            )
        criterion = criterion._with_strategy(
            strategy, default=objective.sampling_strategy or 'iteration'
        )
        get_next = getattr(solver, 'get_next', None)
        get_next = get_next or getattr(objective, 'get_next', None)
        if get_next is not None:
            assert callable(get_next), "`get_next` must be callable."
            criterion.get_next_stop_val = get_next
        return criterion

    @property
    def _sampling_strategy(self):
        """Sampling strategy of the run."""
        return self._stopping_criterion.strategy

    def __enter__(self):
        components = [
            c for c in (self.dataset, self.objective, self.solver)
            if isinstance(c, RunContextMixin)
        ]
        self._previous.append([(c, c._run_context) for c in components])
        for c in components:
            c._run_context = self
        return self

    def __exit__(self, *exc):
        for c, previous in self._previous.pop():
            c._run_context = previous


# Components used by the last run in this process, from the dataset to the
# solver. Each one keeps its state (data, fitted state) while the next runs
# share it, and is released once a run does not.
_IN_USE = []


def use_components(*components):
    """Release the state of the last run's components not shared by this run.

    Called when a run starts in this process, or when the front node sends it
    to another process. The state of a component depends on the ones before
    it: the objective data on the dataset, the solver state on both. When the
    same solver runs on a new dataset, it is reset but keeps the attributes
    listed in its `keep_state`. Called without components, it releases them
    all.
    """
    global _IN_USE
    for i, previous in enumerate(_IN_USE):
        current = components[i] if i < len(components) else None
        if previous is None:
            continue
        if previous is not current:
            previous._release_state()
        elif any(a is not b for a, b in zip(_IN_USE[:i], components)):
            previous._release_state(soft=True)
    _IN_USE = list(components)
