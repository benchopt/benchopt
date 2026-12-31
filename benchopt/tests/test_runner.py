import json
import pytest
import warnings
import re
import inspect
from pathlib import Path

from benchopt.cli.main import run
from benchopt.results import read_results
from benchopt.utils.temp_benchmark import temp_benchmark
from benchopt.tests.utils import CaptureCmdOutput


@pytest.mark.parametrize('n_jobs', [1, 2, 4])
def test_skip_api(n_jobs):

    objective = """from benchopt.utils.temp_benchmark import TempObjective

        class Objective(TempObjective):
            name = "Objective-skip"
            parameters = dict(should_skip=[True, False])

            def skip(self):
                if self.should_skip:
                    return "Objective#SKIP"
    """

    solver = """from benchopt.utils.temp_benchmark import TempSolver

    class Solver(TempSolver):
        name = "test-solver"
        sampling_strategy = 'run_once'
        parameters = dict(should_skip=[True, False])
        def run(self, n_iter): print("Solver#RUN")

        def skip(self):
            if self.should_skip:
                return "Solver#SKIP"

    """

    with temp_benchmark(objective=objective, solvers=[solver]) as benchmark:
        with CaptureCmdOutput() as out:
            run([*(
                f'{benchmark.benchmark_dir} -s test-solver -d test-dataset '
                f'-j {n_jobs} --no-plot'
            ).split()], standalone_mode=False)

            # Make sure joblib's executor is shutdown, as otherwise the output
            # might be incomplete.
            from joblib.externals.loky import get_reusable_executor
            get_reusable_executor().shutdown(wait=True)

    out.check_output(r"Objective-skip\[should_skip=True\] skip", repetition=1)
    out.check_output("Reason: Objective#SKIP", repetition=1)

    out.check_output(r"test-solver\[should_skip=True\]: skip", repetition=1)
    out.check_output("Reason: Solver#SKIP", repetition=1)

    out.check_output(r"test-solver\[should_skip=False\]: done", repetition=1)
    out.check_output("Solver#RUN", repetition=1)


# Under windows, the function needs to be pickleable
# for parallel jobs to work with joblib
@pytest.mark.parametrize('n_jobs', [1, 2])
def test_benchopt_run_script(n_jobs, no_debug_log):
    from benchopt import run_benchmark

    with temp_benchmark() as benchmark:
        with CaptureCmdOutput() as out:
            run_benchmark(
                str(benchmark.benchmark_dir),
                solver_names=["test-solver"],
                dataset_names=["simulated"],
                max_runs=2, n_repetitions=1, n_jobs=n_jobs, plot_result=False
            )

    out.check_output('simulated', repetition=1)
    out.check_output('test-objective', repetition=1)
    out.check_output('test-solver:', repetition=4)
    out.check_output('template_solver:', repetition=0)

    # Make sure the results were saved in a result file
    assert len(out.result_files) == 1, out.raw_output


def test_prefix_with_same_parameters():
    from benchopt import run_benchmark

    solver1 = """from benchopt.utils.temp_benchmark import TempSolver

        class Solver(TempSolver):
            name = "solver1"
            sampling_strategy = 'iteration'
            parameters = dict(seed=[3, 27])
    """

    # Different name and extra parameter
    solver2 = (
        solver1.replace("solver1", "solver2")
        .replace('seed=[3, 27]', 'seed=[2, 28], type=["s"]')
    )

    dataset1 = """from benchopt.utils.temp_benchmark import TempDataset

        class Dataset(TempDataset):
            name = "dataset1"
            parameters = dict(seed=[3, 27])
    """

    # Different name and extra parameter
    dataset2 = (
        dataset1.replace("dataset1", "dataset2")
        .replace('seed=[3, 27]', 'seed=[2, 28], type=["d"]')
    )

    objective = """from benchopt.utils.temp_benchmark import TempObjective

        class Objective(TempObjective):
            name = "test_obj"
            parameters = dict(test_p=[4])
    """

    with temp_benchmark(solvers=[solver1, solver2],
                        datasets=[dataset1, dataset2],
                        objective=objective
                        ) as benchmark:
        run_benchmark(
            str(benchmark.benchmark_dir),
            solver_names=["solver1", "solver2"],
            dataset_names=["dataset1", "dataset2"],
            max_runs=1, n_repetitions=1, n_jobs=1, plot_result=False
        )

        df = read_results(benchmark.get_result_files()[0])

        assert "p_solver_seed" in df.columns
        assert "p_solver_type" in df.columns
        assert "p_dataset_seed" in df.columns
        assert "p_dataset_type" in df.columns
        assert "p_obj_test_p" in df.columns

        assert df.query("p_solver_seed.isna()").shape[0] == 0
        no_type = df.query("p_solver_type.isna()")['solver_name'].unique()
        assert all('solver1' in s for s in no_type)

        assert df.query("p_dataset_seed.isna()").shape[0] == 0
        no_type = df.query("p_dataset_type.isna()")['dataset_name'].unique()
        assert all('dataset1' in s for s in no_type)

        assert df.query("p_obj_test_p.isna()").shape[0] == 0

        # No mixing
        assert "d" not in df['p_solver_type'].unique()
        assert "s" in df['p_solver_type'].unique()
        assert "s" not in df['p_dataset_type'].unique()
        assert "d" in df['p_dataset_type'].unique()


def test_warmup_error(no_debug_log):
    # Non-regression test for benchopt/benchopt#808
    from benchopt import run_benchmark

    solver = """from benchopt.utils.temp_benchmark import TempSolver

        class Solver(TempSolver):
            name = "solver1"
            sampling_strategy = 'iteration'
            def warm_up(self): raise RuntimeError("Warmup error")
    """

    with temp_benchmark(solvers=solver) as benchmark:
        with CaptureCmdOutput() as out, pytest.raises(RuntimeError):
            run_benchmark(
                str(benchmark.benchmark_dir),
                solver_names=["solver1"],
                dataset_names=["test-dataset"],
                max_runs=1, n_repetitions=1, n_jobs=1, plot_result=False
            )
        out.check_output("RuntimeError: Warmup error", repetition=1)
        out.check_output("UnboundLocalError", repetition=0)
        out.check_output("No output produced.", repetition=1)


class TestCache:
    """Test the cache of the benchmark."""

    solver = """from benchopt.utils.temp_benchmark import TempSolver

    class Solver(TempSolver):
        name = "test-solver"
        sampling_strategy = 'run_once'
        def run(self, _): print("#RUN_SOLVER")
    """

    dataset = """from benchopt.utils.temp_benchmark import TempDataset

    class Dataset(TempDataset):
        name = "test-dataset"
    """

    @pytest.mark.parametrize('n_reps', [1, 4])
    def test_cache(self, no_debug_log, n_reps):
        with temp_benchmark(
                solvers=self.solver, datasets=self.dataset
        ) as bench:
            with CaptureCmdOutput() as out:
                for it in range(3):
                    run(f"{bench.benchmark_dir} --no-plot -r {n_reps}".split(),
                        standalone_mode=False)

        # Check that the run are only call once per repetition, but not cached
        # when using multiple repetitions
        out.check_output("#RUN_SOLVER", repetition=n_reps)

    def test_cached_runs_not_dispatched(self, no_debug_log, monkeypatch):
        # A cached run must be detected on the frontal node (the main process)
        # and not dispatched to a worker.
        import os
        from benchopt.benchmark import Benchmark

        main_pid = os.getpid()
        orig_cache = Benchmark.cache

        def cache_reporting_pid(self, func, *args, **kwargs):
            cached = orig_cache(self, func, *args, **kwargs)
            check = cached.check_call_in_cache

            def check_call_in_cache(**kw):
                print(f"#CHECK_PID:{os.getpid()}")
                return check(**kw)

            cached.check_call_in_cache = check_call_in_cache
            return cached

        monkeypatch.setattr(Benchmark, "cache", cache_reporting_pid)

        solver = """from benchopt.utils.temp_benchmark import TempSolver
        import os

        class Solver(TempSolver):
            name = "test-solver"
            sampling_strategy = 'run_once'
            def run(self, _): print(f"#RUN_PID:{os.getpid()}")
        """

        with temp_benchmark(solvers=solver, datasets=self.dataset) as bench:
            cmd = f"{bench.benchmark_dir} --no-plot -r 2 -j 2"
            with CaptureCmdOutput() as out_first:
                run(cmd.split(), standalone_mode=False)
            with CaptureCmdOutput() as out_second:
                run(cmd.split(), standalone_mode=False)
            with CaptureCmdOutput() as out_forced:
                run(f"{cmd} -f test-solver".split(), standalone_mode=False)

        # First run: nothing cached, so the solver runs in dispatched worker
        # processes, not in the main one.
        run_pids = {int(p) for p in out_first.check_output(r"#RUN_PID:(\d+)")}
        assert run_pids and main_pid not in run_pids, run_pids

        # The cache check always runs on the frontal (main) process.
        check_pids = {
            int(p) for p in out_second.check_output(r"#CHECK_PID:(\d+)")
        }
        assert check_pids == {main_pid}, check_pids

        # Second run: everything is cached, so the solver is not run (nothing
        # is dispatched) and the status is displayed as cached.
        out_second.check_output(r"#RUN_PID", repetition=0)
        out_second.check_output(r"done \(cached\)", repetition=1)

        # --force-solver must bypass the skip even when cached: the solver is
        # dispatched to a worker (not the main process) and re-run, and its
        # status is no longer reported as cached.
        forced_pids = {
            int(p) for p in out_forced.check_output(r"#RUN_PID:(\d+)")
        }
        assert forced_pids and main_pid not in forced_pids, forced_pids
        out_forced.check_output(r"done \(cached\)", repetition=0)

    @pytest.mark.parametrize('n_reps', [1, 4])
    def test_no_cache(self, no_debug_log, n_reps):
        with temp_benchmark(
                solvers=self.solver, datasets=self.dataset
        ) as bench:
            with CaptureCmdOutput() as out:
                for it in range(3):
                    run(f"{bench.benchmark_dir} --no-plot -r {n_reps} "
                        "--no-cache".split(), standalone_mode=False)

        # Check that the run is not cached when using --no-cache
        out.check_output("#RUN_SOLVER", repetition=n_reps * 3)

    def test_no_error_caching(self, no_debug_log):

        solver_fail = """from benchopt.utils.temp_benchmark import TempSolver

        class Solver(TempSolver):
            name = "failing-solver"
            def run(self, _): raise ValueError('Failing solver.')
        """

        with temp_benchmark(solvers=[self.solver, solver_fail],
                            datasets=self.dataset) as bench:
            with CaptureCmdOutput() as out:
                for it in range(3):
                    run(f"{bench.benchmark_dir} --no-plot -r 1 -n 1".split(),
                        standalone_mode=False)

        # error message should be displayed twice
        out.check_output("ValueError: Failing solver.", repetition=3)

    @pytest.mark.parametrize('n_reps', [1, 4])
    def test_cache_order(self, no_debug_log, n_reps):
        with temp_benchmark(
                datasets=self.dataset,
                solvers=[
                    self.solver,
                    self.solver.replace("test-solver", "test-solver2")
                    .replace("#RUN_SOLVER", "#RUN_2SOLVER")
                ]
        ) as bench:
            with CaptureCmdOutput() as out:
                run([str(bench.benchmark_dir),
                     *"-s test-solver -s test-solver2 "
                     f'--no-plot -r {n_reps}'.split()],
                    standalone_mode=False)
                run([str(bench.benchmark_dir),
                     *"-s test-solver2 -s test-solver "
                    f'--no-plot -r {n_reps}'.split()],
                    standalone_mode=False)

        # Check that the run are only call once per repetition, but not cached
        # when using multiple repetitions
        out.check_output("#RUN_SOLVER", repetition=n_reps)
        out.check_output("#RUN_2SOLVER", repetition=n_reps)

    def test_caching_with_max_runs(self, no_debug_log):

        solver = """from benchopt.utils.temp_benchmark import TempSolver

        class Solver(TempSolver):
            sampling_strategy = 'iteration'
            def run(self, n_iter): print(f"#RUN:{n_iter}")
        """

        with temp_benchmark(solvers=solver, datasets=self.dataset) as bench:
            with CaptureCmdOutput() as out:
                for it in range(3):
                    run(f"{bench.benchmark_dir} --no-plot -n {it}".split(),
                        standalone_mode=False)

        # error message should be displayed twice
        for it in range(3):
            out.check_output(f"#RUN:{it}", repetition=1)

    @pytest.mark.parametrize('n_reps', [1, 4])
    def test_cache_invalid(self, no_debug_log, n_reps):
        with temp_benchmark(
                datasets=self.dataset, solvers=self.solver,
        ) as bench:
            with CaptureCmdOutput() as out:
                run(f"{bench.benchmark_dir} --no-plot -r {n_reps}".split(),
                    standalone_mode=False)
                # Modify the solver, to make the cache invalid
                solver_file = bench.benchmark_dir / 'solvers' / 'solver_0.py'
                modified_solver = inspect.cleandoc(self.solver.replace(
                    "#RUN_SOLVER", "#RUN_SOLVER_MODIFIED"
                ))
                assert solver_file.exists()
                solver_file.write_text(inspect.cleandoc(modified_solver))

                run(f"{bench.benchmark_dir} --no-plot -r {n_reps} -j2".split(),
                    standalone_mode=False)

        # Check that the 2nd run is not cached and the cache is invalidated.
        out.check_output("#RUN_SOLVER_MODIFIED", repetition=n_reps)


class TestSeed:
    """Test the seeding."""

    def get_objective(
        self, name="test-objective", use_objective=True,
        use_dataset=True, use_solver=True
    ):
        seed_args = (
            f"{use_objective},{use_dataset},{use_solver},use_repetition=True"
        )
        return (
            f"""from benchopt.utils.temp_benchmark import TempObjective

            class Objective(TempObjective):
                name = "{name}"

                def evaluate_result(self, beta):
                    print(
                        '#SEED-obj=',
                        self.get_seed({seed_args})
                    )
                    return dict(value=1)
            """
        )

    def get_dataset(
        self, name="test-dataset", use_objective=True,
        use_dataset=True, use_solver=True, use_repetition=True
    ):
        seed_args = (
            f"{use_objective},{use_dataset},{use_solver},{use_repetition}"
        )
        return (
            f"""from benchopt import BaseDataset

            class Dataset(BaseDataset):
                name = "{name}"
                def get_data(self):
                    print(
                        '#SEED-data=',
                        self.get_seed({seed_args})
                    )
                    return dict(X=0, y=1)
            """
        )

    def get_solver(
        self, name="test-solver", use_objective=True,
        use_dataset=True, use_solver=True
    ):
        seed_args = (
            f"{use_objective},{use_dataset},{use_solver},use_repetition=True"
        )
        return (
            f"""from benchopt.utils.temp_benchmark import TempSolver

            class Solver(TempSolver):
                name = "{name}"
                sampling_strategy = 'run_once'
                def run(self, _):
                    print('#SEED-sol=',
                        self.get_seed({seed_args})
                    )
                    return
            """
        )

    @pytest.mark.parametrize('use_objective', [True, False])
    @pytest.mark.parametrize('use_dataset', [True, False])
    @pytest.mark.parametrize('use_solver', [True, False])
    @pytest.mark.parametrize('objective_name', ["objective1", "objective2"])
    @pytest.mark.parametrize('dataset_name', ["dataset1", "dataset2"])
    @pytest.mark.parametrize('solver_name', ["solver1", "solver2"])
    def test_ignore(
        self, no_debug_log, use_objective, use_dataset, use_solver,
        objective_name, dataset_name, solver_name
    ):
        seeds = []

        for o_name, d_name, s_name in [
            ("objective1", "dataset1", "solver1"),
            (objective_name, dataset_name, solver_name)
        ]:
            # Only check for solver as all classes use the same mixin
            with temp_benchmark(
                objective=self.get_objective(
                    name=o_name,
                ),
                solvers=self.get_solver(
                    name=s_name,
                    use_objective=use_objective,
                    use_dataset=use_dataset,
                    use_solver=use_solver
                ),
                datasets=self.get_dataset(name=d_name)
            ) as bench:
                with CaptureCmdOutput() as out:
                    cmd_str = f"{bench.benchmark_dir} --no-cache "
                    cmd_str += "--no-plot"
                    run(cmd_str.split(), standalone_mode=False)

            seeds += out.check_output(r"(?m)^#SEED-sol=.*", repetition=1)

        assert len(seeds) == 2

        if (
            (objective_name == "objective1" or not use_objective) and
            (dataset_name == "dataset1" or not use_dataset) and
            (solver_name == "solver1" or not use_solver)
        ):
            assert seeds[0] == seeds[1]
        else:
            assert seeds[0] != seeds[1]

    def test_objective_simple(self, no_debug_log):
        with temp_benchmark(
            objective=self.get_objective(),
            solvers=self.get_solver(),
            datasets=self.get_dataset()
        ) as bench:
            with CaptureCmdOutput() as out:
                cmd_str = f"{bench.benchmark_dir} --no-cache "
                cmd_str += "--no-plot"
                for it in range(2):
                    run(cmd_str.split(),
                        standalone_mode=False)

                # Check that get_seed() works with parallel runs.
                run((cmd_str + " -j 2").split(), standalone_mode=False)

        seeds = out.check_output(r"(?m)^#SEED-obj=.*", repetition=3)
        assert len(set(seeds)) == 1, "Seeds should be equal"

    def test_solver_simple(self, no_debug_log):
        with temp_benchmark(
            objective=self.get_objective(),
            solvers=self.get_solver(),
            datasets=self.get_dataset()
        ) as bench:
            with CaptureCmdOutput() as out:
                cmd_str = f"{bench.benchmark_dir} --no-cache "
                cmd_str += "--no-plot"
                for it in range(2):
                    run(cmd_str.split(),
                        standalone_mode=False)

                # Check that get_seed() works with parallel runs.
                run((cmd_str + " -j 2").split(), standalone_mode=False)

        seeds = out.check_output(r"(?m)^#SEED-sol=.*", repetition=3)
        assert len(set(seeds)) == 1, "Seeds should be equal"

    def test_dataset_simple(self, no_debug_log):
        with temp_benchmark(
            objective=self.get_objective(),
            solvers=self.get_solver(),
            datasets=self.get_dataset()
        ) as bench:
            with CaptureCmdOutput() as out:
                cmd_str = f"{bench.benchmark_dir} --no-cache "
                cmd_str += "--no-plot"
                for it in range(2):
                    run(cmd_str.split(),
                        standalone_mode=False)

                # Check that get_seed() works with parallel runs.
                run((cmd_str + " -j 2").split(), standalone_mode=False)

        # get_data() runs once per call: the objective does not set `cv`, so
        # the data is not loaded during dispatch.
        seeds = out.check_output(r"(?m)^#SEED-data=.*", repetition=3)
        assert len(set(seeds)) == 1, "Seeds are not equal"

    def test_seed_different(self, no_debug_log):
        with temp_benchmark(
            objective=self.get_objective(),
            solvers=self.get_solver(),
            datasets=self.get_dataset()
        ) as bench:
            with CaptureCmdOutput() as out:
                cmd_str = f"{bench.benchmark_dir} --no-cache --no-plot "
                for it in range(2):
                    run((cmd_str+f"--seed {it}").split(),
                        standalone_mode=False)

        seeds = out.check_output(r"(?m)^#SEED-sol=.*", repetition=2)
        assert seeds[0] != seeds[1]

    def test_seed_repetition(self, no_debug_log):
        with temp_benchmark(
            objective=self.get_objective(),
            solvers=self.get_solver(),
            datasets=self.get_dataset()
        ) as bench:
            with CaptureCmdOutput() as out:
                cmd_str = f"{bench.benchmark_dir} --no-cache "
                cmd_str += "--no-plot -r 2"
                for it in range(2):
                    run(cmd_str.split(),
                        standalone_mode=False)

        seeds = out.check_output(r"(?m)^#SEED-sol=.*", repetition=4)
        assert seeds[0] == seeds[2], "Seeds are not equal"
        assert seeds[1] == seeds[3], "Seeds are not equal"
        assert seeds[0] != seeds[1], (
            "Seeds for different repetitions should not be equal"
        )

    def test_cache(self, no_debug_log):
        with temp_benchmark(
            objective=self.get_objective(),
            solvers=self.get_solver(),
            datasets=self.get_dataset()
        ) as bench:
            with CaptureCmdOutput() as out:
                for _ in range(2):
                    cmd_str = f"{bench.benchmark_dir} --seed 0 --no-plot -r 3"
                    run(cmd_str.split(), standalone_mode=False)

        # Check that the runs are cached when seed is the same
        out.check_output("#SEED-sol=", repetition=3)

        with temp_benchmark(
            objective=self.get_objective(),
            solvers=self.get_solver(),
            datasets=self.get_dataset()
        ) as bench:
            with CaptureCmdOutput() as out:
                for seed in range(2):
                    cmd_str = (
                        f"{bench.benchmark_dir} --seed {seed} --no-plot -r 3"
                    )
                    run(cmd_str.split(), standalone_mode=False)

        # Runs should not be cached when seed is different
        out.check_output("#SEED-sol=", repetition=6)

    def test_cache_dataset(self, no_debug_log):
        with temp_benchmark(
            objective=self.get_objective(),
            solvers=self.get_solver(),
            datasets=self.get_dataset(use_repetition=False)
        ) as bench:
            with CaptureCmdOutput() as out:
                cmd_str = f"{bench.benchmark_dir} --no-plot -r 3"
                run(cmd_str.split(), standalone_mode=False)

        # Dataset should be loaded only once when seed is independant of rep
        out.check_output("#SEED-data=", repetition=1)

        with temp_benchmark(
            objective=self.get_objective(),
            solvers=self.get_solver(),
            datasets=self.get_dataset(use_repetition=True)
        ) as bench:
            with CaptureCmdOutput() as out:
                cmd_str = f"{bench.benchmark_dir} --no-plot -r 3"
                run(cmd_str.split(), standalone_mode=False)

        # Dataset should be computed for each repetition when seed
        # is different for each repetition
        out.check_output("#SEED-data=", repetition=3)

    @pytest.mark.parametrize('n_jobs', [1, 2])
    def test_no_get_seed_no_extra_reload(self, no_debug_log, n_jobs):
        # Regression: a dataset whose get_data never calls get_seed must not
        # be reloaded on every run-context update (_used_seed stays None, so
        # the None != _compute_used_seed() guard must not fire).
        dataset = """from benchopt import BaseDataset

            class Dataset(BaseDataset):
                name = "test-dataset"
                def get_data(self):
                    print('#DATA-LOAD')
                    return dict(X=0, y=1)
        """
        with temp_benchmark(
            objective=self.get_objective(),
            solvers=self.get_solver(),
            datasets=dataset,
        ) as bench:
            with CaptureCmdOutput() as out:
                run(
                    f"{bench.benchmark_dir} --no-plot -r 3 -j {n_jobs}"
                    .split(), standalone_mode=False,
                )

        # With n_jobs=1, the dataset is loaded once regardless the number
        # of repetitions.
        # With n_jobs>1, the dataset is loaded once per repetition. The main
        # process does not load it as n_repetitions is given.
        n_match = 1 if n_jobs == 1 else 3
        out.check_output("#DATA-LOAD", repetition=n_match)

    def test_init_without_super(self, no_debug_log):
        # Components whose __init__ skips super().__init__() can be seeded.
        init = 'def __init__(self):\n                    pass\n'
        objective, solver, dataset = [
            getter().replace('name = "', init + '                name = "')
            for getter in [
                self.get_objective, self.get_solver, self.get_dataset
            ]
        ]
        with temp_benchmark(
            objective=objective, solvers=solver, datasets=dataset
        ) as bench:
            with CaptureCmdOutput() as out:
                run(
                    f"{bench.benchmark_dir} --no-plot -r 2".split(),
                    standalone_mode=False,
                )

        for tag in ["obj", "sol", "data"]:
            out.check_output(f"#SEED-{tag}=", repetition=2)


def test_get_run_output_path():
    from pathlib import Path

    solver = """from benchopt.utils.temp_benchmark import TempSolver

        class Solver(TempSolver):
            name = "test-solver"
            sampling_strategy = 'run_once'

            def run(self, _):
                print(f"OUTPUT_DIR#{self.get_run_output_path()}")
    """

    with temp_benchmark(solvers=[solver]) as benchmark:
        with CaptureCmdOutput() as out:
            run([
                str(benchmark.benchmark_dir),
                "-s", "test-solver", "-d", "test-dataset", "-d", "simulated",
                "-r", "2", "--no-plot",
            ], standalone_mode=False)

        # One path printed per (dataset × repetition): 2 datasets × 2 reps
        paths = out.check_output(r"OUTPUT_DIR#(.+)", repetition=4)

        # All paths are unique
        assert len(set(paths)) == 4

        for p in paths:
            path = Path(p)
            # Path must exist and be a real directory
            assert path.is_dir(), f"{p} is not a directory"
            # Paths are scoped by solver name and repetition index
            assert "test-solver" in p
            # rep folder is the leaf segment
            assert path.name.startswith("rep_")


@pytest.mark.parametrize("unsafe_value,safe_in_path", [
    # slash in a parameter value must not create extra path segments
    ("/some/path", "_some_path"),
    # other special characters are also replaced
    ("val:1", "val_1"),
])
def test_get_run_output_path_sanitized(unsafe_value, safe_in_path):
    """Parameter values with path-unsafe characters must be sanitized."""
    from pathlib import Path

    solver = f"""from benchopt.utils.temp_benchmark import TempSolver

        class Solver(TempSolver):
            name = "test-solver"
            sampling_strategy = 'run_once'
            parameters = {{"tag": ["{unsafe_value}"]}}

            def run(self, _):
                print(f"OUTPUT_DIR#{{self.get_run_output_path()}}")
    """

    with temp_benchmark(solvers=[solver]) as benchmark:
        with CaptureCmdOutput() as out:
            run([str(benchmark.benchmark_dir), "-d", "test-dataset",
                 "--no-plot", "--no-cache"], standalone_mode=False)

        paths = out.check_output(r"OUTPUT_DIR#(.+)", repetition=1)
        path = Path(paths[0])

        # The directory must exist (no broken path from a raw '/')
        assert path.is_dir(), f"{paths[0]} is not a directory"
        # The sanitized form must appear in the path, not the raw unsafe value
        assert safe_in_path in paths[0]
        assert unsafe_value not in paths[0]


def test_get_run_output_path_raises_outside_run():
    from benchopt.utils.temp_benchmark import TempSolver

    solver = TempSolver()
    with pytest.raises(RuntimeError, match="get_run_output_path"):
        solver.get_run_output_path()


CHECKPOINT_SOLVER = """from benchopt.utils.temp_benchmark import TempSolver

    class Solver(TempSolver):
        name = "test-solver"
        sampling_strategy = 'run_once'
        parameters = {"lr": [0.1], "n_eval": [1, 2]}
        eval_parameters = ("n_eval",)

        def run(self, _):
            checkpoint = self.get_checkpoint_path() / "checkpoint"
            print(f"CKPT#{checkpoint.parent}#{checkpoint.exists()}")
            checkpoint.touch()
"""


def test_get_checkpoint_path():
    # The checkpoint directory is shared by the runs that only differ by
    # their eval parameters, and kept from one `benchopt run` to the next.
    with temp_benchmark(solvers=[CHECKPOINT_SOLVER]) as benchmark:
        cmd = [
            str(benchmark.benchmark_dir), "-d", "test-dataset",
            "-r", "2", "--no-plot",
        ]
        with CaptureCmdOutput() as out:
            run(cmd, standalone_mode=False)

        # 2 values of n_eval x 2 repetitions give 2 trainings.
        checkpoints = out.check_output(r"CKPT#(.+)#(.+)", repetition=4)
        paths = {path for path, _ in checkpoints}
        assert len(paths) == 2
        assert sorted(found for _, found in checkpoints) == [
            "False", "False", "True", "True"
        ]
        cache_dir = benchmark.get_cache_location()
        assert all(Path(p).parent == cache_dir / "checkpoints" for p in paths)

        # Each directory describes its training, without the eval parameters.
        params = [
            json.loads((Path(p) / "benchopt_params.json").read_text())
            for p in sorted(paths)
        ]
        assert sorted(p["repetition"] for p in params) == [0, 1]
        assert all(p["solver"] == dict(
            name="test-solver", parameters={"lr": 0.1}
        ) for p in params)
        assert all(p["dataset"]["name"] == "test-dataset" for p in params)

        # Forcing the solver runs it again, with its checkpoints.
        with CaptureCmdOutput() as out:
            run([*cmd, "-f", "test-solver"], standalone_mode=False)
        checkpoints = out.check_output(r"CKPT#(.+)#True", repetition=4)
        assert set(checkpoints) == paths

        # Refreshing the checkpoints removes them and forces the runs.
        with CaptureCmdOutput() as out:
            run([*cmd, "--checkpoint", "refresh"], standalone_mode=False)
        checkpoints = out.check_output(r"CKPT#(.+)#(.+)", repetition=4)
        assert {path for path, _ in checkpoints} == paths
        assert sorted(found for _, found in checkpoints) == [
            "False", "False", "True", "True"
        ]


def test_get_checkpoint_path_code_changed():
    # The checkpoints are kept when the code of the solver changes, with a
    # warning the first time they are reused.
    with temp_benchmark(solvers=[CHECKPOINT_SOLVER]) as benchmark:
        cmd = [str(benchmark.benchmark_dir), "-d", "test-dataset", "--no-plot"]
        with CaptureCmdOutput() as out:
            run(cmd, standalone_mode=False)
        paths = set(out.check_output(r"CKPT#(.+)#.+", repetition=2))

        solver_file, = (benchmark.benchmark_dir / "solvers").glob("*.py")
        solver_file.write_text(solver_file.read_text() + "# changed")
        with pytest.warns(UserWarning, match="The code of the solver"):
            with CaptureCmdOutput() as out:
                run(cmd, standalone_mode=False)
        assert set(out.check_output(r"CKPT#(.+)#True", repetition=2)) == paths

        with warnings.catch_warnings():
            warnings.simplefilter("error")
            with CaptureCmdOutput() as out:
                run([*cmd, "-f", "test-solver"], standalone_mode=False)
        out.check_output(r"CKPT#(.+)#True", repetition=2)


EVAL_DATASET = """from benchopt.utils.temp_benchmark import TempDataset

    class Dataset(TempDataset):
        name = "eval-dataset1"
        parameters = {"subset": ["a", "b"]}
        eval_parameters = "all"
"""


def test_get_checkpoint_path_eval_parameters_all():
    # A component with `eval_parameters = "all"` does not change the
    # checkpoint directory, its name included: the runs on all such datasets
    # share one training.
    datasets = [
        EVAL_DATASET, EVAL_DATASET.replace("eval-dataset1", "eval-dataset2")
    ]
    with temp_benchmark(
        solvers=[CHECKPOINT_SOLVER], datasets=datasets
    ) as benchmark:
        cmd = [
            str(benchmark.benchmark_dir), "-d", "eval-dataset1",
            "-d", "eval-dataset2", "-s", "test-solver[n_eval=1]", "--no-plot",
        ]
        with CaptureCmdOutput() as out:
            run([*cmd, "--no-eval"], standalone_mode=False)
        path, = out.check_output(r"CKPT#(.+)#False", repetition=1)

        # The other 3 runs reuse the checkpoint of the first one.
        with CaptureCmdOutput() as out:
            run(cmd, standalone_mode=False)
        assert set(out.check_output(r"CKPT#(.+)#True", repetition=3)) == {
            path
        }
        params = json.loads((Path(path) / "benchopt_params.json").read_text())
        assert "dataset" not in params
        assert params["solver"]["parameters"] == {"lr": 0.1}

        # The datasets are not in the code check: changing one does not warn.
        code = json.loads((Path(path) / "benchopt_code.json").read_text())
        assert set(code) == {"solver"}
        dataset_file = next(
            f for f in (benchmark.benchmark_dir / "datasets").glob("*.py")
            if "eval-dataset2" in f.read_text()
        )
        dataset_file.write_text(dataset_file.read_text() + "# changed")
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            with CaptureCmdOutput() as out:
                run([*cmd, "--no-cache"], standalone_mode=False)
        assert set(out.check_output(r"CKPT#(.+)#True", repetition=4)) == {
            path
        }


def test_no_eval():
    # `--no-eval` runs one run per training. The other runs then find its
    # checkpoint.
    with temp_benchmark(solvers=[CHECKPOINT_SOLVER]) as benchmark:
        cmd = [
            str(benchmark.benchmark_dir), "-d", "test-dataset",
            "-r", "2", "--no-plot",
        ]
        with CaptureCmdOutput() as out:
            run([*cmd, "--no-eval"], standalone_mode=False)
        out.check_output(r"CKPT#.+#False", repetition=2)
        out.check_output(r"n_eval=1", repetition=1)
        out.check_output(r"n_eval=2", repetition=0)

        with CaptureCmdOutput() as out:
            run(cmd, standalone_mode=False)
        out.check_output(r"CKPT#.+#True", repetition=2)


def test_get_checkpoint_path_off():
    with temp_benchmark(solvers=[CHECKPOINT_SOLVER]) as benchmark:
        cmd = [str(benchmark.benchmark_dir), "-d", "test-dataset", "--no-plot"]

        # The checkpoints do not depend on the cache of the results.
        for found in ["False", "True"]:
            with CaptureCmdOutput() as out:
                run([*cmd, "--no-cache"], standalone_mode=False)
            checkpoints = out.check_output(r"CKPT#.+#(.+)", repetition=2)
            assert checkpoints == [found, "True"]

        # With `off`, each run gets its own temporary directory.
        with CaptureCmdOutput() as out:
            run([*cmd, "--checkpoint", "off", "-f", "test-solver"],
                standalone_mode=False)
        checkpoints = out.check_output(r"CKPT#(.+)#False", repetition=2)
        assert len(set(checkpoints)) == 2
        for path in checkpoints:
            assert benchmark.benchmark_dir not in Path(path).parents


def test_get_checkpoint_path_raises_outside_run():
    from benchopt.utils.temp_benchmark import TempSolver

    solver = TempSolver()
    with pytest.raises(RuntimeError, match="get_checkpoint_path"):
        solver.get_checkpoint_path()


@pytest.mark.parametrize('n_jobs', [1, 2])
def test_current_run_attributes(n_jobs, no_debug_log):
    # Each method benchopt calls sees the components of its own run, also
    # on the workers, and the dataset context in `evaluate_result`.
    objective = """from benchopt.utils.temp_benchmark import TempObjective

        class Objective(TempObjective):
            name = "test-objective"
            sampling_strategy = "run_once"
            def skip(self):
                dataset = self.dataset_
                print(f"#OBJ-SKIP#{dataset}")
            def evaluate_result(self, beta):
                dataset = self.dataset_
                solver = self.solver_
                seed = dataset.get_seed()
                print(f"#EVAL#{dataset}#{solver}#{seed}")
                return dict(value=1)
    """
    solver = """from benchopt.utils.temp_benchmark import TempSolver

        class Solver(TempSolver):
            name = "test-solver"
            parameters = {"p": [0, 1]}
            def skip(self):
                objective = self.objective_
                dataset = self.dataset_
                print(f"#SOLVER-SKIP#{objective}#{dataset}#{self}")
            def set_objective(self, X, y, lmbd):
                dataset = self.dataset_
                print(f"#SET-OBJ#{dataset}#{self}")
    """
    dataset = """from benchopt.utils.temp_benchmark import TempDataset

        class Dataset(TempDataset):
            name = "test-dataset"
            parameters = {"d": [0, 1]}
    """
    with temp_benchmark(
        objective=objective, solvers=[solver], datasets=[dataset]
    ) as bench:
        with CaptureCmdOutput() as out:
            run([str(bench.benchmark_dir), "-j", str(n_jobs),
                 "--no-plot", "--no-cache"], standalone_mode=False)

            from joblib.externals.loky import get_reusable_executor
            get_reusable_executor().shutdown(wait=True)

    for d in [0, 1]:
        ds = rf"test-dataset\[d={d}\]"
        out.check_output(f"#OBJ-SKIP#{ds}\n", repetition=1)
        for p in [0, 1]:
            s = rf"test-solver\[p={p}\]"
            out.check_output(
                f"#SOLVER-SKIP#test-objective#{ds}#{s}\n", repetition=1
            )
            out.check_output(f"#SET-OBJ#{ds}#{s}\n", repetition=1)
            out.check_output(rf"#EVAL#{ds}#{s}#\d+\n", repetition=1)


def test_current_run_not_chosen(no_debug_log):
    # A component not chosen yet is an error, reported as for a failing skip.
    dataset = """from benchopt.utils.temp_benchmark import TempDataset

        class Dataset(TempDataset):
            name = "test-dataset"
            def skip(self):
                self.solver_
    """
    with temp_benchmark(datasets=[dataset]) as bench:
        with CaptureCmdOutput(exit=1) as out:
            run([str(bench.benchmark_dir), "--no-plot", "--no-cache"],
                standalone_mode=False)

    out.check_output("No solver is defined in the current run context")


def test_run_context_scope():
    # The context is attached only inside `with`, and restores the previous
    # one on exit, so a component never keeps the context of another run.
    from benchopt.utils.run_context import RunContext
    from benchopt.utils.temp_benchmark import TempSolver

    solver = TempSolver.get_instance()
    ctx1 = RunContext().for_run(None, None, solver, 0)
    ctx2 = RunContext().for_run(None, None, solver, 1)
    with ctx1:
        assert solver.solver_ is solver
        assert solver.repetition_ == 0
        # The run id depends on all the components of the run.
        with pytest.raises(ValueError, match="No dataset"):
            solver.run_id_
        # A local run has no parallel config.
        assert solver.parallel_config_ is None
        assert solver.run_parallel_config_ is None
        with ctx2:
            assert solver._run_context is ctx2
            assert solver.repetition_ == 1
        assert solver._run_context is ctx1
    assert solver._run_context is None
    with pytest.raises(RuntimeError, match="No run context"):
        solver.solver_
    with ctx1, pytest.raises(ValueError, match="No dataset"):
        solver.dataset_
    with ctx1, pytest.raises(ValueError, match="name should be one of"):
        solver.get_current("data")


def test_run_id(no_debug_log):
    # The run id is stable and identifies each run in the results.
    from benchopt.utils.run_context import RunContext

    def run_id(seed=0, rep=0):
        ctx = RunContext(base_seed=seed)
        return ctx.for_run("objective", "dataset", "solver", rep).run_id

    assert run_id() == run_id()
    assert run_id() != run_id(seed=1)
    assert run_id() != run_id(rep=1)

    solver = """from benchopt.utils.temp_benchmark import TempSolver

        class Solver(TempSolver):
            name = "test-solver"
            def set_objective(self, X, y, lmbd):
                print(f"#RUN_ID#{self.run_id_}#{self.repetition_}")
    """
    with temp_benchmark(solvers=[solver]) as bench:
        with CaptureCmdOutput(delete_result_files=False) as out:
            run([str(bench.benchmark_dir), "--no-plot", "--no-cache",
                 "-d", "test-dataset", "-r", "2"], standalone_mode=False)
        df = read_results(bench.get_result_files()[0])

    run_ids = df.groupby("idx_rep")["run_id"].unique()
    assert all(len(ids) == 1 for ids in run_ids)
    assert run_ids[0][0] != run_ids[1][0]
    for rep in range(2):
        out.check_output(f"#RUN_ID#{run_ids[rep][0]}#{rep}\n", repetition=1)


def test_set_current_run_attribute():
    # Setting a run attribute warns, and does not change the run seen by
    # benchopt, which uses `get_current`.
    from benchopt.utils.run_context import RunContext
    from benchopt.utils.temp_benchmark import TempSolver

    solver = TempSolver.get_instance()
    with pytest.warns(UserWarning, match="`dataset_` is set by benchopt"):
        solver.dataset_ = "user-value"
    assert solver.dataset_ == "user-value"
    with RunContext().for_run(None, "dataset", solver, 0):
        assert solver.dataset_ == "user-value"
        assert solver.get_current("dataset") == "dataset"


def test_solver_releases_run_data(no_debug_log):
    """Solvers must not keep a run's data alive once the run is over.

    Solver instances outlive their runs, so any reference they keep
    (`_objective`, attributes set in `set_objective`) would pin the data of
    their last run, one copy per solver config, until it is released.
    """
    objective = """from benchopt.utils.temp_benchmark import TempObjective
        import gc, weakref
        import numpy as np

        REFS = []

        class Data(np.ndarray):
            pass

        class Objective(TempObjective):
            name = "test-objective"
            sampling_strategy = "run_once"
            def set_data(self, X, y):
                # A fresh array per call, like a dtype conversion would do.
                self.X = np.zeros(10).view(Data)
                gc.collect()
                alive = sum(r() is not None for r in REFS)
                print(f"#ALIVE#{alive}")
                REFS.append(weakref.ref(self.X))
            def get_objective(self):
                return dict(X=self.X, y=None, lmbd=1)
    """
    solver = """from benchopt.utils.temp_benchmark import TempSolver

    class Solver(TempSolver):
        name = "test-solver"
        sampling_strategy = 'run_once'
        parameters = dict(p=[1, 2, 3])
        def set_objective(self, X, y, lmbd):
            self.X = X
            super().set_objective(X, y, lmbd)
    """
    with temp_benchmark(objective=objective, solvers=[solver]) as bench:
        with CaptureCmdOutput() as out:
            run([str(bench.benchmark_dir), "-d", "test-dataset", "-n", "1",
                 "--no-plot", "--no-cache"], standalone_mode=False)

    # The previous run's objective can linger in single-slot references
    # (terminal state, joblib pre-dispatch), but copies must not pile up.
    out.check_output("#ALIVE#")
    out.check_output("#ALIVE#[2-9]", repetition=0)


@pytest.mark.parametrize("parallel", ["sequential", "group_by"])
def test_components_share_state_then_release(parallel, no_debug_log):
    """Consecutive runs share the components' state, released afterwards.

    Data is loaded once per dataset and set once per (dataset, objective),
    and at most one state per component kind stays alive in a process.
    """
    dataset = """from benchopt import BaseDataset

    class Dataset(BaseDataset):
        name = "test-dataset"
        parameters = {"n": [1, 2]}
        def get_data(self):
            print("#GET_DATA#")
            return dict(X=None, y=None)
    """
    objective = """from benchopt.utils.temp_benchmark import TempObjective
        import gc, weakref
        import numpy as np

        REFS = []

        class Data(np.ndarray):
            pass

        def n_alive():
            gc.collect()
            return sum(r() is not None for r in REFS)

        class Objective(TempObjective):
            name = "test-objective"
            parameters = {"p": [1, 2]}
            def set_data(self, X, y):
                print(f"#SET_DATA#ALIVE#{n_alive()}")
                self.X = np.zeros(10).view(Data)
                REFS.append(weakref.ref(self.X))
            def get_objective(self):
                return dict(X=self.X.copy().view(Data), y=None, lmbd=1)
    """
    solver = """from benchopt.utils.temp_benchmark import TempSolver
        import gc, weakref

        REFS = []

        class Solver(TempSolver):
            name = "test-solver"
            sampling_strategy = 'run_once'
            parameters = dict(q=[1, 2])
            def set_objective(self, X, y, lmbd):
                gc.collect()
                alive = sum(r() is not None for r in REFS)
                print(f"#SET_OBJECTIVE#ALIVE#{alive}")
                self.X = X
                REFS.append(weakref.ref(X))
    """
    extra = (
        [] if parallel == "sequential"
        else ["-j", "2", "--group-by", "dataset"]
    )
    with temp_benchmark(
        datasets=[dataset], objective=objective, solvers=[solver]
    ) as bench, CaptureCmdOutput() as out:
        run([str(bench.benchmark_dir), "-d", "test-dataset", "-r", "2",
             "--no-plot", "--no-cache", *extra], standalone_mode=False)

        from joblib.externals.loky import get_reusable_executor
        get_reusable_executor().shutdown(wait=True)

    out.check_output("#GET_DATA#", repetition=2)
    out.check_output("#SET_DATA#", repetition=4)
    out.check_output("#SET_OBJECTIVE#", repetition=16)
    # The previous state may linger, but states must not pile up.
    out.check_output("#ALIVE#[2-9]", repetition=0)


@pytest.mark.parametrize("n_jobs, n_solvers, group_by, n_loads", [
    (1, 1, None, 1), (1, 2, None, 4), (1, 2, "solver", 2), (2, 2, "solver", 2)
])
def test_keep_state_until_solver_changes(n_jobs, n_solvers, group_by, n_loads,
                                         no_debug_log):
    """`keep_state` survives a new dataset, not a new solver instance.

    One solver loads its model once for both datasets. Two solvers alternate
    on each dataset, so each run loads it again unless the runs are grouped
    by solver, and old models are freed.
    """
    dataset = """from benchopt import BaseDataset

    class Dataset(BaseDataset):
        name = "test-dataset"
        parameters = {"n": [1, 2]}
        def get_data(self):
            return dict(X=None, y=None)
    """
    solver = f"""from benchopt.utils.temp_benchmark import TempSolver
        import gc, weakref

        REFS = []

        class Model:
            pass

        class Solver(TempSolver):
            name = "test-solver"
            sampling_strategy = 'run_once'
            parameters = dict(q=list(range({n_solvers})))
            keep_state = ("model",)
            def __init__(self, q):
                self.q = q
                self.model = None
            def set_objective(self, X, y, lmbd):
                if self.model is None:
                    gc.collect()
                    alive = sum(r() is not None for r in REFS)
                    print(f"#LOAD#ALIVE#{{alive}}")
                    self.model = Model()
                    REFS.append(weakref.ref(self.model))
    """
    with temp_benchmark(
        datasets=[dataset], solvers=[solver]
    ) as bench, CaptureCmdOutput() as out:
        extra = [] if group_by is None else ["--group-by", group_by]
        run([str(bench.benchmark_dir), "-d", "test-dataset", "--no-plot",
             "--no-cache", "-j", str(n_jobs), *extra], standalone_mode=False)

        from joblib.externals.loky import get_reusable_executor
        get_reusable_executor().shutdown(wait=True)

    out.check_output("#LOAD#", repetition=n_loads)
    # The previous model may linger, but models must not pile up.
    out.check_output("#LOAD#ALIVE#[2-9]", repetition=0)


def test_repetition_reloads_seeded_data(no_debug_log):
    """A repetition reloads the data when the dataset seed depends on it."""
    dataset = """from benchopt import BaseDataset

    class Dataset(BaseDataset):
        name = "test-dataset"
        def get_data(self):
            seed = self.get_seed(use_repetition=True)
            return dict(X=seed, y=None)
    """
    objective = """from benchopt.utils.temp_benchmark import TempObjective

        class Objective(TempObjective):
            name = "test-objective"
            def set_data(self, X, y):
                self.X = X
            def get_objective(self):
                return dict(X=self.X, y=None, lmbd=1)
    """
    solver = """from benchopt.utils.temp_benchmark import TempSolver

        class Solver(TempSolver):
            name = "test-solver"
            sampling_strategy = 'run_once'
            def set_objective(self, X, y, lmbd):
                print(f"#SET_OBJECTIVE#{X}")
    """
    with temp_benchmark(
        datasets=[dataset], objective=objective, solvers=[solver]
    ) as bench, CaptureCmdOutput() as out:
        run([str(bench.benchmark_dir), "-d", "test-dataset", "-r", "3",
             "--no-plot", "--no-cache"], standalone_mode=False)

    seeds = set(re.findall(r"#SET_OBJECTIVE#(\d+)", out.output))
    assert len(seeds) == 3, out.output


CALLBACK_OBJECTIVE = """from benchopt import BaseObjective

    class Objective(BaseObjective):
        name = "test-objective"
        parameters = {"scale": [1]}
        eval_parameters = ("scale",)
        CHECKPOINT_SETTINGS
        def set_data(self, X, y): pass
        def get_one_result(self): return dict(beta=0)
        def evaluate_result(self, beta):
            print(f"EVAL#{beta}")
            return dict(value=beta * self.scale)
        def get_objective(self): return dict(X=None, y=None, lmbd=None)
"""

# The solver counts up to 8 and is evaluated at 0, 2, 4 and 8. The checkpoint
# is given as a function, or as a value with `x=0`.
CALLBACK_SOLVER = """import os
    from benchopt import BaseSolver
    from benchopt.stopping_criterion import NoCriterion

    class Solver(BaseSolver):
        name = "test-solver"
        sampling_strategy = 'callback'
        stopping_criterion = NoCriterion()

        @staticmethod
        def get_next(it):
            return max(2, 2 * it)

        def set_objective(self, X, y, lmbd): pass

        def run(self, callback):
            self.x = 0
            if self.checkpoint_ is not None:
                self.x = self.checkpoint_["x"]
            print(f"START#{self.x}")
            while callback(checkpoint=lambda: dict(x=self.x)) and self.x < 8:
                if self.x == 5 and os.environ.get("BENCHOPT_TEST_FAIL"):
                    raise ValueError("interrupted")
                self.x += 1

        def get_result(self): return dict(beta=self.x)
"""


def _run_callback_checkpoint(benchmark, *args, n_eval=None, starts=None):
    """Run the benchmark and check the evaluations, starts and curve."""
    with CaptureCmdOutput(delete_result_files=False) as out:
        run([
            str(benchmark.benchmark_dir), "-d", "test-dataset", "--no-plot",
            *args
        ], standalone_mode=False)
    if n_eval is not None:
        out.check_output(r"EVAL#", repetition=n_eval)
    if starts is not None:
        assert out.check_output(r"START#(\d+)") == starts
    df = read_results(out.result_files[-1])
    return out, df


@pytest.mark.parametrize("mode", ["resume", "rescore"])
def test_callback_checkpoint_resume(mode, monkeypatch):
    objective = CALLBACK_OBJECTIVE.replace("CHECKPOINT_SETTINGS", "")
    with temp_benchmark(
            objective=objective, solvers=[CALLBACK_SOLVER]
    ) as benchmark:
        # The run fails after the points 0, 2 and 4.
        monkeypatch.setenv("BENCHOPT_TEST_FAIL", "1")
        with pytest.raises(ValueError, match="interrupted"):
            _run_callback_checkpoint(benchmark)
        monkeypatch.delenv("BENCHOPT_TEST_FAIL")

        # The next run restarts from 4. The last point is always evaluated
        # again, and the others are only with `rescore`.
        n_scored = 3 if mode == "rescore" else 1
        out, df = _run_callback_checkpoint(
            benchmark, "--checkpoint", mode, n_eval=n_scored + 1,
            starts=["0", "2", "4", "4"][-n_scored - 1:],
        )
        out.check_output(
            f"restored at iteration 4, with {n_scored} of 3 points"
        )
        assert df['stop_val'].tolist() == [0, 2, 4, 8]
        assert df['objective_value'].tolist() == [0, 2, 4, 8]
        assert df['time'].is_monotonic_increasing


def test_callback_checkpoint_eval_parameters():
    objective = CALLBACK_OBJECTIVE.replace("CHECKPOINT_SETTINGS", "")
    with temp_benchmark(
            objective=objective, solvers=[CALLBACK_SOLVER]
    ) as benchmark:
        _, df = _run_callback_checkpoint(benchmark, n_eval=4, starts=["0"])

        # Changing an eval parameter evaluates the checkpoints of the first
        # run, without training: each start is followed by an evaluation.
        _, df_scale = _run_callback_checkpoint(
            benchmark, "-o", "test-objective[scale=2]", n_eval=4,
            starts=["0", "2", "4", "8", "8"],
        )
        assert df_scale['stop_val'].tolist() == [0, 2, 4, 8]
        assert df_scale['objective_value'].tolist() == [0, 4, 8, 16]
        assert df_scale['time'].tolist() == df['time'].tolist()

        # Its curve is then stored: only the last point is evaluated again.
        _run_callback_checkpoint(
            benchmark, "-o", "test-objective[scale=2]", "-f", "test-solver",
            n_eval=1, starts=["8", "8"],
        )


def test_callback_checkpoint_objective_changed():
    objective = CALLBACK_OBJECTIVE.replace("CHECKPOINT_SETTINGS", "")
    with temp_benchmark(
            objective=objective, solvers=[CALLBACK_SOLVER]
    ) as benchmark:
        _run_callback_checkpoint(benchmark, n_eval=4, starts=["0"])

        # With a new objective, the stored evaluations are kept with a
        # warning, unless they are computed again with `rescore`.
        objective_file = benchmark.benchmark_dir / "objective.py"
        objective_file.write_text(objective_file.read_text() + "# changed")
        with pytest.warns(UserWarning, match="The objective changed"):
            _run_callback_checkpoint(benchmark, n_eval=1, starts=["8", "8"])

        objective_file.write_text(objective_file.read_text() + "# again")
        _run_callback_checkpoint(
            benchmark, "--checkpoint", "rescore", n_eval=4,
            starts=["0", "2", "4", "8", "8"],
        )


def test_callback_checkpoint_keep():
    objective = CALLBACK_OBJECTIVE.replace(
        "CHECKPOINT_SETTINGS", "checkpoint_keep = 2"
    )
    with temp_benchmark(
            objective=objective, solvers=[CALLBACK_SOLVER]
    ) as benchmark:
        _run_callback_checkpoint(benchmark, n_eval=4, starts=["0"])
        checkpoints = benchmark.get_cache_location() / "checkpoints"
        points = sorted(f.name for f in checkpoints.glob("*/callback/point*"))
        assert points == ["point_4.pkl", "point_8.pkl"]
        # The last checkpoint is a link to the last point.
        folder, = checkpoints.glob("*/callback")
        assert (folder / "last.pkl").samefile(folder / "point_8.pkl")

        # The stored curve gives the points without a checkpoint.
        out, df = _run_callback_checkpoint(
            benchmark, "-f", "test-solver", n_eval=1, starts=["8", "8"],
        )
        assert df['stop_val'].tolist() == [0, 2, 4, 8]

        # They cannot be evaluated again, and are dropped.
        out, df = _run_callback_checkpoint(
            benchmark, "-f", "test-solver", "--checkpoint", "rescore",
            n_eval=2, starts=["4", "8", "8"],
        )
        out.check_output("with 2 of 4 points")
        assert df['stop_val'].tolist() == [4, 8]


def test_callback_checkpoint_last(monkeypatch):
    # Between two evaluations, the last checkpoint is stored to restart.
    objective = CALLBACK_OBJECTIVE.replace(
        "CHECKPOINT_SETTINGS", "checkpoint_interval = 0"
    )
    with temp_benchmark(
            objective=objective, solvers=[CALLBACK_SOLVER]
    ) as benchmark:
        monkeypatch.setenv("BENCHOPT_TEST_FAIL", "1")
        with pytest.raises(ValueError, match="interrupted"):
            _run_callback_checkpoint(benchmark)
        monkeypatch.delenv("BENCHOPT_TEST_FAIL")

        out, df = _run_callback_checkpoint(
            benchmark, n_eval=2, starts=["4", "5"]
        )
        out.check_output("restored at iteration 5, with 1 of 3 points")
        assert df['stop_val'].tolist() == [0, 2, 4, 8]
        assert df['objective_value'].tolist() == [0, 2, 4, 8]


def test_callback_checkpoint_off():
    objective = CALLBACK_OBJECTIVE.replace("CHECKPOINT_SETTINGS", "")
    with temp_benchmark(
            objective=objective, solvers=[CALLBACK_SOLVER]
    ) as benchmark:
        for _ in range(2):
            _run_callback_checkpoint(
                benchmark, "-f", "test-solver", "--checkpoint", "off",
                n_eval=4, starts=["0"],
            )
        assert not (benchmark.get_cache_location() / "checkpoints").exists()


@pytest.mark.parametrize("ignore_checkpoint", [False, True])
def test_benchmark_test_solver_checkpoint(ignore_checkpoint, tmp_path):
    # `benchopt test` checks that a solver restarts from its checkpoints, and
    # fails for a solver that ignores them.
    from benchopt.tests.test_benchmarks import test_solver_checkpoint

    objective = CALLBACK_OBJECTIVE.replace("CHECKPOINT_SETTINGS", "")
    solver = CALLBACK_SOLVER
    if ignore_checkpoint:
        solver = solver.replace("self.checkpoint_ is not None", "False")
    with temp_benchmark(objective=objective, solvers=[solver]) as benchmark:
        solver_class = benchmark.get_solvers()[0]
        args = (benchmark, solver_class, "test-dataset", None, tmp_path)
        if not ignore_checkpoint:
            test_solver_checkpoint(*args)
            return
        with pytest.raises(AssertionError, match="Scores differ"):
            test_solver_checkpoint(*args)


def test_benchmark_test_eval_parameters():
    # `benchopt test` checks that `eval_parameters` are parameters.
    from benchopt.tests.test_benchmarks import test_eval_parameters

    objective = CALLBACK_OBJECTIVE.replace("CHECKPOINT_SETTINGS", "").replace(
        'eval_parameters = ("scale",)', 'eval_parameters = ("scal",)'
    )
    with temp_benchmark(objective=objective) as benchmark:
        with pytest.raises(AssertionError, match="scal"):
            test_eval_parameters(benchmark)

    # "all" is accepted, any other string is not.
    for value, error in [('"all"', None), ('"scale"', 'tuple')]:
        objective = CALLBACK_OBJECTIVE.replace(
            "CHECKPOINT_SETTINGS", ""
        ).replace('eval_parameters = ("scale",)', f'eval_parameters = {value}')
        with temp_benchmark(objective=objective) as benchmark:
            if error is None:
                test_eval_parameters(benchmark)
            else:
                with pytest.raises(AssertionError, match=error):
                    test_eval_parameters(benchmark)
