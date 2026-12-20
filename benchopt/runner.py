import os
import time
import warnings
from collections import deque
from datetime import datetime
from pathlib import Path

from .base import BaseObjective
from .callback import _Callback
from .benchmark import Benchmark
from .utils.sys_info import get_sys_info
from .utils.sys_info import get_benchmark_info
from .utils.pdb_helpers import exception_handler
from .utils.run_context import use_components
from .utils.terminal_output import TerminalOutput
from .parallel_backends import parallel_run
from .parallel_backends import check_parallel_config
from .results import read_results, save_results
from ._generate_runs import generate_run_kwargs


FAILURE_STATUS = ['diverged', 'error', 'interrupted']
SUCCESS_STATUS = ['done', 'max_runs', 'timeout']
RESOLUTION_CACHE_IGNORE = ['provenance']


# Columns identifying a run and the version of its code in a result file.
REFERENCE_KEY = [
    'dataset_name', 'objective_name', 'solver_name', 'idx_rep',
    'file_hash_dataset', 'file_hash_objective', 'file_hash_solver',
    'benchmark-utils-hash',
]


class FailedRun(RuntimeError):
    """Exception raised when a solver run fails."""
    def __init__(self, status):
        super().__init__()
        self.status = status


##################################
# Time one run of a solver
##################################


def run_one_resolution(dataset, objective, solver, base_seed, repetition,
                       provenance, stop_val):
    """Run one resolution of the solver.

    Parameters
    ----------
    dataset : instance of BaseDataset
        The dataset of the objective. Only used by the cache key, with
        ``base_seed`` and ``repetition``, to tell runs apart.
    objective : instance of BaseObjective
        The objective to minimize.
    solver : instance of BaseSolver
        The solver to use.
    base_seed : int
        The seed of the benchmark.
    repetition : int
        Index of the repetition being run.
    provenance : dict
        Version of the code, stored in the rows so cached points keep it.
    stop_val : int | float
        Corresponds to stopping criterion, such as
        tol or max_iter for the solver. It depends
        on the sampling_strategy for the solver.

    Returns
    -------
    cost : list of dict
        Details on the run and the objective values obtained. The solver
        result is left in ``solver._last_result``, out of the cache as it can
        be large, e.g. the coefficients of a model.
    """
    # check if the module caught a failed import
    if not solver.is_installed():
        raise ImportError(
            f"Failure during import in {solver.__module__}."
        )

    solver.pre_run_hook(stop_val)
    t_start = time.perf_counter()
    solver.run(stop_val)
    delta_t = time.perf_counter() - t_start
    result = solver.get_result()
    objective_list = objective(result)
    solver._last_result = result

    # Add system info in results
    info = get_sys_info()

    return [
        dict(stop_val=stop_val, time=delta_t, **objective_dict, **info,
             **provenance)
        for objective_dict in objective_list
    ]


def run_one_to_cvg(benchmark, dataset, objective, solver, repetition,
                   base_seed, meta, timeout, max_runs, force=False,
                   terminal=None, run_context=None):
    """Run all repetitions of the solver for a value of stopping criterion.

    Parameters
    ----------
    benchmark : benchopt.Benchmark object
        Object to represent the benchmark.
    dataset : instance of BaseDataset
        The dataset to use.
    objective : instance of BaseObjective
        The objective to minimize.
    solver : instance of BaseSolver
        The solver to use.
    repetition : int
        Index of the repetition being run.
    base_seed : int
        The seed of the benchmark, in the cache key as ``benchmark`` is not.
    meta : dict
        Names and description of the run. Ignored by the cache, and merged in
        the rows by the caller, so cached rows show the current ones.
    timeout : float
        The maximum duration in seconds of the solver run.
    max_runs : int
        The maximum number of solver runs to perform to estimate the
        convergence curve.
    force : bool
        If force is set to True, ignore the cache and run the computations
        for the solver anyway. Else, use the cache if available.
    terminal : TerminalOutput or None
        Object to format string to display the progress of the solver.
    run_context : RunContext
        Per-run context (components, seeds, artifact path). Ignored by the
        cache; attached to the components during the run so user methods can
        call ``get_seed()``, ``self.dataset_`` and
        ``get_run_output_path()``.

    Returns
    -------
    curve : list of Cost
        The cost obtained for all repetitions.
    key : tuple of string
        The key to identify the run in the benchmark results.
    status : 'done' | 'diverged' | 'timeout' | 'max_runs'
        The status on which the solver was stopped.
    """
    # Reuse the state of the components shared with the previous run in this
    # process (e.g. within a `group_by` batch), and release the others.
    use_components(dataset, objective, solver)

    pdb = run_context.pdb

    curve = []

    run_key = (
        meta['dataset_name'],
        meta['objective_name'],
        meta['solver_name']
    )
    # Stored in the rows when computed, so cached rows keep the code version.
    provenance = {
        **run_context.code_info,
        **{f"file_hash_{c._base_class_name.lower()}": c._file_hash
           for c in (objective, solver, dataset)},
    }

    # The run context is attached to the components only during the run.
    with run_context, exception_handler(terminal, pdb=pdb) as ctx:

        # `_load_data` is a no-op if already called for this dataset
        # (e.g. for sequential runs).
        objective._load_data()
        solver._set_objective(objective)

        stopping_criterion = (
            solver.get_current('_stopping_criterion').get_runner_instance(
                max_runs=max_runs,
                timeout=timeout,
                terminal=terminal,
                run_key=run_key,
            )
        )

        # The warm-up step called for each repetition bit only run once.
        solver._warm_up()

        if solver.get_current('_sampling_strategy') == "callback":

            # If sampling_strategy is 'callback', only call once to get the
            # results up to convergence.
            callback = _Callback(
                objective, solver, stopping_criterion
            )
            solver.pre_run_hook(callback)
            callback.start()
            solver.run(callback)
            curve, ctx.status, last_result = callback.get_results()
            curve = [{**row, **provenance} for row in curve]
        else:

            # Create a Memory object to cache the computations in the
            # benchmark folder and handle cases where we force the run.
            # TODO: Skip caching if the sampling strategy is 'run_once'
            # since the call to this function is a single call to
            # run_one_resolution. This needs to be done once stopping
            # criterion does not depend on the terminal anymore.
            run_one_resolution_cached = benchmark.cache(
                run_one_resolution, force, ignore=RESOLUTION_CACHE_IGNORE
            )

            # compute initial value
            call_args = dict(
                dataset=dataset, objective=objective, solver=solver,
                base_seed=base_seed, repetition=repetition,
                provenance=provenance,
            )

            stop = False
            stop_val = stopping_criterion.init_stop_val()
            while not stop:

                # None when the point comes from the cache.
                solver._last_result = None
                last_stop_val = stop_val
                last_rows = run_one_resolution_cached(
                    stop_val=stop_val, **call_args
                )
                curve.extend(last_rows)

                # Check the stopping criterion and update rho if necessary.
                stop, ctx.status, stop_val = (
                    stopping_criterion.should_stop(stop_val, curve)
                )

            # A cached last point has no result: for the objectives that save
            # final results, run it again, in the cache and in the curve, so
            # that the last point and the final results come from one run.
            saves_final = (
                type(objective).save_final_results
                is not BaseObjective.save_final_results
            )
            if solver._last_result is None and saves_final:
                rerun = benchmark.cache(
                    run_one_resolution, force=True,
                    ignore=RESOLUTION_CACHE_IGNORE
                )
                for _ in last_rows:
                    curve.pop()
                curve.extend(rerun(stop_val=last_stop_val, **call_args))
            # The solver can be reused by the next runs: do not keep it alive.
            last_result, solver._last_result = solver._last_result, None

        # Save final results if the run did not fail.
        to_save = None
        if last_result is not None:
            to_save = objective.save_final_results(**last_result)
        if to_save is not None:
            curve[-1]["final_results"] = to_save

    # Make sure to flush so the parallel output is properly display
    print(end='', flush=True)

    # Avoid caching failed runs by raising an exception in this case,
    # and catching it in the monitoring loop.
    if ctx.status in FAILURE_STATUS:
        raise FailedRun(ctx.status)

    return curve, run_key, ctx.status, ""


def _load_reference_results(benchmark):
    """Return the rows of the ``reference_results`` file, indexed by run.

    Only the rows recording the hashes of the files of their run are indexed,
    so that results computed with another version of the code are not reused.
    """
    path = benchmark.get_setting('reference_results')
    if not path:
        return {}
    # An absolute path is kept as is.
    path = benchmark.benchmark_dir / path
    df = read_results(path)
    missing = [c for c in REFERENCE_KEY if c not in df.columns]
    if missing:
        warnings.warn(
            f"The reference results {path} do not have the columns {missing}"
            ", so none of its results can be reused. Regenerate it with this "
            "version of benchopt."
        )
        return {}

    other = set(df.get("system-processor", [])) - {
        get_sys_info()["system-processor"]
    }
    if other:
        warnings.warn(
            f"The reference results {path} were computed on other processors "
            f"({', '.join(map(str, other))}): their timings may not be "
            "comparable with the runs of this machine."
        )
    import pandas as pd
    reference = {}
    for row in df.to_dict('records'):
        # Missing values are None, e.g. without a `benchmark_utils` folder.
        key = tuple(None if pd.isna(row[c]) else row[c] for c in REFERENCE_KEY)
        reference.setdefault(key, []).append(row)
    return reference


def _run_benchmark(benchmark, solvers=None, forced_solvers=None,
                   datasets=None, objectives=None, max_runs=10,
                   n_repetitions=1, timeout=100,
                   plot_result=True, display=True, html=True, collect=False,
                   output_file="None", parallel_config=None,
                   show_progress=True, pdb=False):
    """Run full benchmark.

    Parameters
    ----------
    benchmark : benchopt.Benchmark object
        Object to represent the benchmark.
    solvers : list | None
        List of solvers to include in the benchmark. If None
        all solvers available are run.
    forced_solvers : list | None
        List of solvers to include in the benchmark and for
        which one forces recomputation.
    datasets : list | None
        List of datasets to include. If None all available
        datasets are used.
    objectives : list | None
        Filters to select specific objective parameters. If None,
        all objective parameters are tested
    max_runs : int
        The maximum number of solver runs to perform to estimate
        the convergence curve.
    n_repetitions : int
        The number of repetitions to run. Defaults to 1.
    timeout : float
        The maximum duration in seconds of the solver run.
    parallel_config : dict | None
        If not None, launch the job in parallel. The provided config serves to
        set up parallelism using ``joblib.parallel_backend`` or ``submitit``.
        See :ref:`parallel_run` for detailed description.
    plot_result : bool
        If set to True (default), generate the result plot and save them in
        the benchmark directory.
    display : bool
        If set to True (default), open the result plots at the end of the run,
        otherwise, simply save them.
    html : bool
        If set to True (default), display the result plot in HTML, otherwise
        in matplotlib figures, default is True.
    collect : bool
        If set to True, only collect the results that have been put in cache,
        and ignore the results that are not computed yet, default is False.
    show_progress : bool
        If show_progress is set to True, display the progress of the benchmark.
    pdb : bool
        If pdb is set to True, open a debugger on error.
    output_file : str
        Name or path for the result output. A bare name is stored at
        <BENCHMARK>/outputs/<name>.parquet. A value containing a path separator
        is treated as an explicit path and written exactly there, leaving the
        benchmark folder untouched.

    Returns
    -------
    exit_code : int
        Exit code of the benchmark run. 0 if everything went fine,
        1 otherwise.
    output_file : Path
        Path to the output file where the results have been saved.
    """
    exit_code = 0
    terminal = TerminalOutput(n_repetitions, show_progress)

    # Resolve the output path before runs start so that run_output_base is
    # stable across all workers. A value containing a path separator is an
    # explicit path, written exactly as given; a bare name lands in
    # <BENCHMARK>/outputs/. Only touch the benchmark outputs folder when it is
    # actually used, to keep the benchmark directory read-only for explicit
    # output paths.
    if output_file == "None":
        timestamp = datetime.now().strftime('%Y-%m-%d_%Hh%Mm%S')
        output_path = (
            benchmark.get_output_folder()
            / f'benchopt_run_{timestamp}.parquet'
        )
    elif os.sep in output_file or (os.altsep and os.altsep in output_file):
        output_path = Path(output_file)
        output_path.parent.mkdir(parents=True, exist_ok=True)
    else:
        output_path = benchmark.get_output_folder() / output_file
    from .utils.run_context import RunContext
    code_info = get_benchmark_info(benchmark.benchmark_dir)
    base_run_context = RunContext(
        pdb=pdb,
        run_output_base=output_path.parent / output_path.stem,
        # Copied, as `parallel_run` pops the run keys from `parallel_config`.
        parallel_config=dict(parallel_config or {}),
        base_seed=benchmark.seed,
        code_info=code_info,
    )

    run_one_to_cvg_cached = benchmark.cache(
        run_one_to_cvg,
        ignore=['benchmark', 'meta', 'force', 'terminal', 'run_context'],
    )

    def run_one_to_cvg_final(**kwargs):
        try:
            curve, *res = run_one_to_cvg_cached(**kwargs)
            return [{**kwargs['meta'], **row} for row in curve], *res
        except FailedRun as e:
            # If the run fails, return an empty result with the failure status
            # This is done to avoid caching failed runs.
            key = (
                kwargs['meta']['dataset_name'],
                kwargs['meta']['objective_name'],
                kwargs['meta']['solver_name']
            )
            return ([], key, e.status, "")

    # Forward the cache lookup so the parallel dispatch can skip cached runs.
    run_one_to_cvg_final.check_call_in_cache = (
        run_one_to_cvg_cached.check_call_in_cache
    )

    # Read before `parallel_run` pops it from `parallel_config`, so the
    # generator orders runs to match how they'll be grouped for dispatch.
    group_by = (parallel_config or {}).get('group_by')

    total_cvg_kwargs_generator = generate_run_kwargs(
        benchmark, solvers=solvers, forced_solvers=forced_solvers,
        datasets=datasets, objectives=objectives,
        n_repetitions=n_repetitions, max_runs=max_runs, timeout=timeout,
        collect=collect, terminal=terminal, run_context=base_run_context,
        group_by=group_by,
    )

    # Runs found in the reference results are not run, unless they are forced
    # or in the local cache.
    reference = _load_reference_results(benchmark)
    from_reference = deque()

    def _skip_reference_runs(run_kwargs_generator):
        for kwargs in run_kwargs_generator:
            meta = kwargs['meta']
            rows = reference.get((
                meta['dataset_name'], meta['objective_name'],
                meta['solver_name'], meta['idx_rep'],
                *(kwargs[c]._file_hash
                  for c in ['dataset', 'objective', 'solver']),
                code_info['benchmark-utils-hash'],
            ))
            if (rows is None or kwargs['force']
                    or run_one_to_cvg_cached.check_call_in_cache(**kwargs)):
                yield kwargs
                continue
            key = (
                meta['dataset_name'], meta['objective_name'],
                meta['solver_name'],
            )
            from_reference.append((rows, key, 'done', "", 'reference'))

    if reference:
        total_cvg_kwargs_generator = _skip_reference_runs(
            total_cvg_kwargs_generator
        )

    run_statistics = []
    # Runs with cached rows computed with another `benchmark_utils`.
    n_stale = 0

    results_generator = parallel_run(
        benchmark, run_one_to_cvg_final, total_cvg_kwargs_generator,
        config=parallel_config, collect=collect
    )

    def _with_reference_runs(results):
        for item in results:
            while from_reference:
                yield from_reference.popleft()
            yield item
        while from_reference:
            yield from_reference.popleft()

    try:
        for result, key, status, reason, cached in _with_reference_runs(
                results_generator):
            run_statistics.extend(result)
            n_stale += any(
                row.get("benchmark-utils-hash")
                != code_info["benchmark-utils-hash"] for row in result
            )
            terminal.set(dataset=key[0], objective=key[1], solver=key[2])
            terminal.show_status(status=status, reason=reason, cached=cached)
            if status == 'interrupted':
                raise SystemExit(1)
    except KeyboardInterrupt:
        print(end='', flush=True)
        terminal.show_status('interrupted')
        raise
    finally:
        use_components()

    if n_stale:
        print(
            f"{n_stale} runs reused results computed before benchmark_utils "
            "changed. Use -f <solver> to recompute them."
        )

    import pandas as pd
    df = pd.DataFrame(run_statistics)
    if df.empty:
        terminal.savefile_status()
        return 1, None

    # Save output in parquet file at the resolved output path.
    output_file = save_results(df, output_path)

    if plot_result:
        try:
            from benchopt.plotting import plot_benchmark
            plot_benchmark(output_file, benchmark, html=html, display=display)
        except Exception as e:
            print(f"Failed to plot the benchmark results: {e}")
            exit_code = 1

    return exit_code, output_file


def run_benchmark(benchmark_path, solver_names=None, forced_solvers=(),
                  dataset_names=None, objective_filters=None, max_runs=10,
                  n_repetitions=1, timeout=None,
                  n_jobs=None, parallel_config=None,
                  plot_result=True, display=True, html=True,  collect=False,
                  show_progress=True, pdb=False, no_cache=False,
                  output_file="None"):
    """Run full benchmark.

    Parameters
    ----------
    benchmark : benchopt.Benchmark object
        Object to represent the benchmark.
    solver_names : list | None
        List of solver names to include in the benchmark. If None
        all solvers available are run.
    forced_solvers : list | None
        List of solvers to include in the benchmark and for
        which one forces recomputation.
    dataset_names : list | None
        List of dataset names to include. If None all available
        datasets are used.
    objective_filters : list | None
        Filters to select specific objective parameters. If None,
        all objective parameters are tested
    max_runs : int
        The maximum number of solver runs to perform to estimate
        the convergence curve.
    n_repetitions : int
        The number of repetitions to run. Defaults to 1.
    timeout : float
        The maximum duration in seconds of the solver run.
    n_jobs : int
        Maximal number of workers to use to run the benchmark in parallel.
    parallel_config : dict | None
        If not None, launch the job in parallel. The provided config serves to
        set up parallelism using ``joblib.parallel_backend`` or ``submitit``.
        See :ref:`parallel_run` for detailed description.
    plot_result : bool
        If set to True (default), generate the result plot and save them in
        the benchmark directory.
    display : bool
        If set to True (default), open the result plots at the end of the run,
        otherwise, simply save them.
    html : bool
        If set to True (default), display the result plot in HTML, otherwise
        in matplotlib figures, default is True.
    collect : bool
        If set to True, only collect the results that have been put in cache,
        and ignore the results that are not computed yet, default is False.
    show_progress : bool
        If show_progress is set to True, display the progress of the benchmark.
    pdb : bool
        If pdb is set to True, open a debugger on error.
    no_cache : bool
        If set to True, this deactivates the caching mechanism integrated in
        benchopt. Note that this makes the run less tolerant to errors, use it
        with caution.
    output_file : str
        Filename for the parquet output. If given, the results will
        be stored at <BENCHMARK>/outputs/<filename>.parquet.

    Returns
    -------
    exit_code : int
        Exit code of the benchmark run. 0 if everything went fine,
        1 otherwise.
    output_file : Path
        Path to the output file where the results have been saved.
    """
    assert not (collect and no_cache), (
        "Cannot collect when using `no_cache=True`."
    )
    benchmark = Benchmark(benchmark_path, no_cache=no_cache)
    if solver_names is None:
        solver_names = []
    solvers = benchmark.check_solver_patterns(
        solver_names + list(forced_solvers)
    )
    datasets = benchmark.check_dataset_patterns(dataset_names)
    objectives = benchmark.check_objective_filters(objective_filters)

    parallel_config = check_parallel_config(parallel_config, n_jobs)

    exit_code, output_file = _run_benchmark(
        benchmark=benchmark,
        solvers=solvers,
        forced_solvers=forced_solvers,
        datasets=datasets,
        objectives=objectives,
        max_runs=max_runs,
        n_repetitions=n_repetitions,
        timeout=timeout,
        plot_result=plot_result,
        display=display,
        html=html,
        collect=collect,
        show_progress=show_progress,
        parallel_config=parallel_config,
        pdb=pdb,
        output_file=output_file
    )
    if exit_code != 0:
        raise RuntimeError("Benchmark failed, check the terminal output.")
    return output_file
