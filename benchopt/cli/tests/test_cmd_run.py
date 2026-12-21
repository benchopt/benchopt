import re
from inspect import cleandoc
from pathlib import Path

import click
import pytest
from joblib.memory import _FUNCTION_HASHES

from benchopt.utils.temp_benchmark import temp_benchmark

from benchopt.tests.utils import CaptureCmdOutput
from benchopt.tests.utils import patch_var_env

from benchopt.cli.main import run

from benchopt.cli.tests.completion_cases import _test_shell_completion
from benchopt.cli.tests.completion_cases import (  # noqa: F401
    bench_completion_cases,
    solver_completion_cases,
    dataset_completion_cases
)


CURRENT_DIR = Path.cwd()


def _tagged_components():
    solvers = [
        """from benchopt.utils.temp_benchmark import TempSolver
        class Solver(TempSolver):
            name = "cpu-solver"
            tags = ["easy", "cpu"]
            def run(self, _): print("RUN#cpu-solver")
        """,
        """from benchopt.utils.temp_benchmark import TempSolver
        class Solver(TempSolver):
            name = "gpu-solver"
            tags = ["easy", "gpu"]
            def run(self, _): print("RUN#gpu-solver")
        """,
        """from benchopt.utils.temp_benchmark import TempSolver
        class Solver(TempSolver):
            name = "hard-solver"
            tags = ["hard", "gpu"]
            def run(self, _): print("RUN#hard-solver")
        """,
    ]
    datasets = [
        """from benchopt.utils.temp_benchmark import TempDataset
        class Dataset(TempDataset):
            name = "small-data"
            tags = ["easy", "small"]
            def get_data(self):
                print("DATA#small-data")
                return super().get_data()
        """,
        """from benchopt.utils.temp_benchmark import TempDataset
        class Dataset(TempDataset):
            name = "large-data"
            tags = ["easy", "large"]
            def get_data(self):
                print("DATA#large-data")
                return super().get_data()
        """,
        """from benchopt.utils.temp_benchmark import TempDataset
        class Dataset(TempDataset):
            name = "private-data"
            tags = ["hard", "large"]
            def get_data(self):
                print("DATA#private-data")
                return super().get_data()
        """,
    ]
    return solvers, datasets


class TestRunCmd:

    @pytest.mark.parametrize('invalid_benchmark, match', [
        ('invalid_benchmark', "Path 'invalid_benchmark' does not exist."),
        ('.', "The folder '.' does not contain `objective.py`"),
        ("", rf"The folder '{CURRENT_DIR}' does not contain `objective.py`")],
        ids=['invalid_path', 'no_objective', "no_objective in default"])
    def test_invalid_benchmark(self, invalid_benchmark, match):
        with pytest.raises(click.BadParameter, match=re.escape(match)):
            if len(invalid_benchmark) > 0:
                run([invalid_benchmark], 'benchopt', standalone_mode=False)
            else:
                run([], 'benchopt', standalone_mode=False)

    def test_invalid_dataset(self):
        with temp_benchmark() as bench:
            with pytest.raises(click.BadParameter, match="invalid_dataset"):
                cmd = f"{bench.benchmark_dir} -d invalid_dataset".split()
                run(cmd, 'benchopt', standalone_mode=False)

    def test_invalid_solver(self):
        with temp_benchmark() as bench:
            with pytest.raises(click.BadParameter, match="invalid_solver"):
                cmd = f"{bench.benchmark_dir} -d invalid_solver".split()
                run(cmd, 'benchopt', standalone_mode=False)

    def test_objective_not_installed(self):

        # Make sure that when the Objective is not installed, due to a missing
        # dependency, an error is raised.
        objective = """import fake_module
        from benchopt import BaseObjective

        class Objective(BaseObjective):
            name = 'dummy'
        """
        with pytest.raises(
                ModuleNotFoundError,
                match="No module named 'fake_module'"
        ):
            with temp_benchmark(objective=objective) as benchmark:
                run(
                    [str(benchmark.benchmark_dir), '-n', '1'],
                    'benchopt', standalone_mode=False
                )

    def test_solver_not_installed(self):

        # Make sure that when the Solver is not installed, due to a missing
        # dependency, an error is raised.
        solver = """import fake_module
        from benchopt import BaseObjective

        class Solver(BaseSolver):
            name = 'dummy'
            parameters = {'a': [0]}
        """
        with temp_benchmark(solvers=solver) as benchmark:
            msg = "No module named 'fake_module'"
            with pytest.raises(ModuleNotFoundError, match=msg):
                run(
                    f"{benchmark.benchmark_dir} -n 1 -s dummy".split(),
                    'benchopt', standalone_mode=False
                )
            with pytest.raises(ModuleNotFoundError, match=msg):
                run(
                    f"{benchmark.benchmark_dir} -n 1 -s dummy[1]".split(),
                    'benchopt', standalone_mode=False
                )
            with pytest.raises(ModuleNotFoundError, match=msg):
                run(
                    f"{benchmark.benchmark_dir} -n 1 -s dummy[a=1]".split(),
                    'benchopt', standalone_mode=False
                )

    @pytest.mark.parametrize('n_jobs', [1, 2])
    def test_valid_call(self, n_jobs):

        with temp_benchmark() as bench, CaptureCmdOutput() as out:
            cmd = (
                f"{bench.benchmark_dir} -r 1 -n 1 -j {n_jobs} --no-plot "
                "-d test-dataset"
            )
            run(cmd.split(), 'benchopt', standalone_mode=False)

        out.check_output('test-dataset', repetition=1)
        out.check_output('simulated', repetition=0)
        out.check_output('test-objective', repetition=1)
        out.check_output('test-solver:', repetition=6)

        # Make sure the results were saved in a result file
        assert len(out.result_files) == 1, out

    def test_tag_selectors_and_expressions(self):
        solvers, datasets = _tagged_components()
        with temp_benchmark(solvers=solvers, datasets=datasets) as bench:
            with CaptureCmdOutput(delete_result_files=False) as out:
                run([
                    str(bench.benchmark_dir),
                    "-s", "tag:easy and not tag:cpu",
                    "-d", "tag:large and not tag:hard",
                    "-n", "1", "-r", "1", "--no-plot"
                ], "benchopt", standalone_mode=False)

            out.check_output("RUN#cpu-solver", repetition=0)
            out.check_output("RUN#gpu-solver")
            out.check_output("RUN#hard-solver", repetition=0)
            out.check_output("DATA#small-data", repetition=0)
            out.check_output("DATA#large-data")
            out.check_output("DATA#private-data", repetition=0)

            from benchopt.results import read_results
            df = read_results(out.result_files[0])
            assert df["solver_tags"].iloc[0] == ["easy", "gpu"]
            assert df["dataset_tags"].iloc[0] == ["easy", "large"]

    def test_multiple_tag_selectors_use_or(self):
        solvers, datasets = _tagged_components()
        with temp_benchmark(solvers=solvers, datasets=datasets) as bench, \
                CaptureCmdOutput() as out:
            run([
                str(bench.benchmark_dir),
                "-s", "tag:cpu", "-s", "tag:gpu",
                "-d", "tag:small", "-d", "tag:large",
                "-n", "1", "-r", "1", "--no-plot"
            ], "benchopt", standalone_mode=False)

        out.check_output("RUN#cpu-solver")
        out.check_output("RUN#gpu-solver")
        out.check_output("RUN#hard-solver")
        out.check_output("DATA#small-data")
        out.check_output("DATA#large-data")
        out.check_output("DATA#private-data")

    def test_force_solver_by_tag(self):
        solvers, datasets = _tagged_components()
        with temp_benchmark(solvers=solvers, datasets=datasets) as bench:
            args = [
                str(bench.benchmark_dir),
                "-s", "tag:easy", "-d", "tag:small",
                "-n", "1", "-r", "1", "--no-plot"
            ]
            with CaptureCmdOutput() as out:
                run(args, "benchopt", standalone_mode=False)
            out.check_output("RUN#cpu-solver")
            out.check_output("RUN#gpu-solver")

            with CaptureCmdOutput() as out:
                run(
                    [*args, "-f", "tag:cpu"], "benchopt", standalone_mode=False
                )
            out.check_output("RUN#cpu-solver")
            out.check_output("RUN#gpu-solver", repetition=0)

    def test_invalid_tag(self):
        with temp_benchmark() as bench:
            with pytest.raises(
                    click.BadParameter,
                    match="Tags .*missing.* did not match any solver"):
                run([
                    str(bench.benchmark_dir), "-s", "tag:missing"
                ], "benchopt", standalone_mode=False)

    @pytest.mark.parametrize('cv', [True, False])
    def test_n_rep_display(self, cv):
        objective = f"""
        from benchopt.utils.temp_benchmark import TempObjective

        class Splitter():
            def get_n_splits(self): return 2

        class Objective(TempObjective):
            def set_data(self, **data):
                if {cv}:
                    self.cv = Splitter()
        """
        n_rep = 2 if cv else 1

        # Check that the number of repetitions is displayed correctly
        with temp_benchmark(objective=objective) as bench, \
                CaptureCmdOutput() as out:
            run(
                f"{bench.benchmark_dir} -d test-dataset -n 1 --no-plot"
                .split(), standalone_mode=False,
            )
        out.check_output(rf'\(1 / {n_rep} reps\)')
        out.check_output(r'\(1 / None reps\)', repetition=0)

    def test_valid_call_in_env(self, test_env_name):
        with temp_benchmark() as bench, CaptureCmdOutput() as out:
            cmd = (
                f"{bench.benchmark_dir} -n 1 --no-plot "
                f"-d test-dataset --env-name {test_env_name}"
            )
            run(cmd.split(), 'benchopt', standalone_mode=False)

        out.check_output(f'conda activate "{test_env_name}"')
        # test-dataset appears twice because of the call to the subcommand
        out.check_output('test-dataset', repetition=2)
        out.check_output('simulated', repetition=0)
        out.check_output('test-objective', repetition=1)
        out.check_output('test-solver:', repetition=6)

        # Make sure the results were saved in a result file
        assert len(out.result_files) == 1, out

    def test_tag_filters_in_env(self, test_env_name):
        solvers, datasets = _tagged_components()
        with temp_benchmark(solvers=solvers, datasets=datasets) as bench, \
                CaptureCmdOutput() as out:
            run([
                str(bench.benchmark_dir), "--env-name", test_env_name,
                "-s", "tag:gpu", "-d", "tag:large",
                "-n", "1", "-r", "1",
                "--no-plot"
            ], "benchopt", standalone_mode=False)

        out.check_output("RUN#cpu-solver", repetition=0)
        out.check_output("RUN#gpu-solver")
        out.check_output("RUN#hard-solver")
        out.check_output("DATA#small-data", repetition=0)
        out.check_output("DATA#large-data")
        out.check_output("DATA#private-data")

    @pytest.mark.parametrize('timeout', ['10', '1m', '0.03h', '100s'])
    def test_timeout_in_env(self, test_env_name, timeout):
        with temp_benchmark() as bench, CaptureCmdOutput() as out:
            cmd = (
                f"{bench.benchmark_dir} -r 1 -n 1 --timeout {timeout} "
                f"--no-plot -d test-dataset --env-name {test_env_name}"
            )
            run(cmd.split(), 'benchopt', standalone_mode=False)

        out.check_output(f'conda activate "{test_env_name}"')
        # test-dataset appears twice because of the call to the subcommand
        out.check_output('test-dataset', repetition=2)
        out.check_output('simulated', repetition=0)
        out.check_output('test-objective', repetition=1)
        out.check_output('test-solver:', repetition=6)

        # Make sure the results were saved in a result file
        assert len(out.result_files) == 1, out

    def test_no_timeout(self):
        args = "--no-plot -d test-dataset".split()

        # First test: --timeout==0
        with temp_benchmark() as bench, CaptureCmdOutput() as out:
            run(
                [f"{bench.benchmark_dir}", *args, "--timeout=0"],
                "benchopt", standalone_mode=False
            )
        out.check_output("(timeout)", repetition=1)

        with patch_var_env("BENCHOPT_DEFAULT_TIMEOUT", 0):
            # Second test: no option about timeout, env_var set to 0
            with temp_benchmark() as bench, CaptureCmdOutput() as out:
                run(
                    [f"{bench.benchmark_dir}", *args],
                    "benchopt", standalone_mode=False
                )
            out.check_output("(timeout)", repetition=1)

            # Third test: --no-timeout
            with temp_benchmark() as bench, CaptureCmdOutput() as out:
                run(
                    [f"{bench.benchmark_dir}", *args, "--no-timeout"],
                    "benchopt", standalone_mode=False
                )
            out.check_output("(timeout)", repetition=0)

        # Fourth test: --timeout and --no-timeout both specified
        match = 'You cannot specify both --timeout and --no-timeout options.'

        with pytest.raises(click.BadParameter, match=re.escape(match)):
            with temp_benchmark() as bench, CaptureCmdOutput() as out:
                run(
                    [f"{bench.benchmark_dir}", *args,
                     "--timeout=0", "--no-timeout"],
                    "benchopt", standalone_mode=False
                )

    def test_pattern_all(self):

        with temp_benchmark() as bench, CaptureCmdOutput() as out:
            cmd = (
                f"{bench.benchmark_dir} -r 1 -n 1 --no-plot "
                "-d all -s all -o all"
            )
            run(cmd.split(), 'benchopt', standalone_mode=False)

        out.check_output('test-dataset', repetition=1)
        out.check_output('simulated', repetition=1)
        out.check_output('test-objective', repetition=2)
        out.check_output('test-solver:', repetition=12)

        # Make sure the results were saved in a result file
        assert len(out.result_files) == 1, out

    def test_custom_parameters(self, no_debug_log):
        dataset = """from benchopt import BaseDataset
        class Dataset(BaseDataset):
            name = "test-dataset"
            parameters = {'param1': [0, 1], 'param2': [0, 1]}
            def get_data(self):
                print(f"GET_DATA#{self.param1},{self.param2}")
                return dict(X=None, y=None)
        """

        with temp_benchmark(datasets=dataset) as bench, \
                CaptureCmdOutput() as out:
            run(
                f"{bench.benchmark_dir} -d test-dataset[param1=[2,3]] "
                "-n 1 --no-plot".split(),
                'benchopt', standalone_mode=False
            )

        out.check_output('GET_DATA#0,', repetition=0)
        out.check_output('GET_DATA#1,', repetition=0)
        out.check_output('GET_DATA#2,0', repetition=1)
        out.check_output('GET_DATA#2,1', repetition=1)
        out.check_output('GET_DATA#3,', repetition=2)

    def test_profiling(self, no_debug_log, test_env_name):
        # Run this test in a subprocess as calling the profiler in the same
        # process breaks the coverage collection.
        solver = """from benchopt.utils.temp_benchmark import TempSolver
        from benchopt.utils.profiling import profile

        class Solver(TempSolver):
            name = "test-solver"
            @profile
            def run(self, n_iter):
                import time
                print("RUN")
                time.sleep(0.1)
        """
        with temp_benchmark(solvers=solver) as bench, \
                CaptureCmdOutput() as out:
            run(
                f"{bench.benchmark_dir} -n 1 -r 1 --profile --no-plot "
                f"--env-name {test_env_name}".split(),
                'benchopt', standalone_mode=False
            )
        out.check_output('using profiling', repetition=1)
        out.check_output("File: .*solver_0.py", repetition=1)
        out.check_output(r'\s+'.join([
            "Line #", "Hits", "Time", "Per Hit", "% Time", "Line Contents"
        ]), repetition=1)
        out.check_output(r"def run\(self, n_iter\):", repetition=1)
        out.check_output(r"time.sleep\(0.1\)", repetition=1)

        # Check that profile is only activated when the option is specified
        with temp_benchmark(solvers=solver) as bench, \
                CaptureCmdOutput() as out:
            run(
                f"{bench.benchmark_dir} -n 1 -r 1 --no-plot".split(),
                'benchopt', standalone_mode=False
            )
        out.check_output('using profiling', repetition=0)

    @pytest.mark.parametrize('n_rep', [1, 2, 4])
    def test_caching(self, n_rep):
        # XXX - remove once this is fixed upstream with joblib/joblib#1289
        _FUNCTION_HASHES.clear()

        with temp_benchmark() as bench:

            # Check that the computation caching is working properly.
            run_cmd = (
                f"{bench.benchmark_dir} -d test-dataset -s test-solver "
                f"-n 1 -r {n_rep} --no-plot"
            ).split()

            # Make a first run that should be put in cache
            with CaptureCmdOutput() as out:
                run(run_cmd, 'benchopt', standalone_mode=False)

            # Check that this run was properly done. If only one is detected,
            # this indicates that the temp_benchmark does not run properly.
            out.check_output('test-solver:', repetition=5*n_rep+1)

            # Now check that the cache is hit when running the benchmark a
            # second time without force
            with CaptureCmdOutput() as out:
                run(run_cmd, 'benchopt', standalone_mode=False)

            out.check_output('test-solver:', repetition=1)

            # Check that the cache is also hit when running in parallel
            with CaptureCmdOutput() as out:
                run(run_cmd + ['-j', 2], 'benchopt', standalone_mode=False)

            out.check_output('test-solver:', repetition=1)

            # Make sure that -f option forces the re-run for the solver
            run_cmd[3] = '-f'
            with CaptureCmdOutput() as out:
                run(run_cmd, 'benchopt', standalone_mode=False)

            out.check_output('test-solver:', repetition=5*n_rep+1)

    @pytest.mark.parametrize('ext', ["default", "parquet", "csv"])
    def test_changing_output_name(self, ext, warn_override):
        ext = "" if ext == "default" else f".{ext}"
        with temp_benchmark() as bench, CaptureCmdOutput() as out:
            command = (
                f"{bench.benchmark_dir} -d test-dataset  -n 1 --no-plot "
                f"--output unique_name{ext}".split()
            )
            run(command, 'benchopt', standalone_mode=False)
            with pytest.warns(UserWarning, match="already exists"):
                run(command, 'benchopt', standalone_mode=False)

        names = [Path(result_file).stem for result_file in out.result_files]
        assert names[0] == 'unique_name' and names[1] == 'unique_name_1', out
        expected_ext = ext if ext else '.parquet'

        # Ensure the extension has the right type and can be properly loaded
        exts = [Path(result_file).suffix for result_file in out.result_files]
        assert exts[0] == expected_ext and exts[1] == expected_ext, out

    def test_output_explicit_path(self, tmp_path):
        # A value with a path separator is written verbatim, leaving the
        # benchmark folder untouched (no outputs/ dir created).
        out_path = tmp_path / "nested" / "results.parquet"
        with temp_benchmark() as bench, CaptureCmdOutput() as out:
            run([str(bench.benchmark_dir),
                 *"-d test-dataset -n 1 -r 1 --no-plot".split(),
                 "--output", str(out_path)],
                'benchopt', standalone_mode=False)

            assert out_path.exists(), out
            assert not (Path(bench.benchmark_dir) / "outputs").exists(), out
        assert out.result_files == [str(out_path)], out

    # -s/-d also accept a path to a .py file: the class is loaded directly and
    # keeps its own name (the file is "submission.py", the name is "ext-*").
    EXT_SOLVER = """from benchopt.utils.temp_benchmark import TempSolver
        class Solver(TempSolver):
            name = 'ext-solver'
            parameters = {'scale': [1, 10]}
    """
    EXT_DATASET = """from benchopt.utils.temp_benchmark import TempDataset
        class Dataset(TempDataset):
            name = 'ext-dataset'
    """

    def test_solver_from_file(self, tmp_path):
        solver_file = tmp_path / "submission.py"
        solver_file.write_text(cleandoc(self.EXT_SOLVER))
        with temp_benchmark() as bench, CaptureCmdOutput() as out:
            run([str(bench.benchmark_dir),
                 *"-d test-dataset -n 1 -r 1 --no-plot".split(),
                 "-s", str(solver_file)],
                'benchopt', standalone_mode=False)

        # Reported under its declared name (not the stem); both params run.
        out.check_output(r'ext-solver\[scale=1\]:')
        out.check_output(r'ext-solver\[scale=10\]:')

    def test_solver_from_file_with_params(self, tmp_path):
        solver_file = tmp_path / "submission.py"
        solver_file.write_text(cleandoc(self.EXT_SOLVER))
        with temp_benchmark() as bench, CaptureCmdOutput() as out:
            run([str(bench.benchmark_dir),
                 *"-d test-dataset -n 1 -r 1 --no-plot".split(),
                 "-s", f"{solver_file}[scale=10]"],
                'benchopt', standalone_mode=False)

        out.check_output(r'ext-solver\[scale=10\]:')
        out.check_output(r'ext-solver\[scale=1\]:', repetition=0)

    def test_dataset_from_file(self, tmp_path):
        dataset_file = tmp_path / "sealed_split.py"
        dataset_file.write_text(cleandoc(self.EXT_DATASET))
        with temp_benchmark() as bench, CaptureCmdOutput() as out:
            run([str(bench.benchmark_dir),
                 *"-n 1 -r 1 --no-plot".split(),
                 "-d", str(dataset_file)],
                'benchopt', standalone_mode=False)

        out.check_output("ext-dataset", repetition=1)

    def test_solver_from_file_in_special_char_dir(self, tmp_path):
        # The file class is selected by identity, so regex/glob characters in
        # the path do not affect selection.
        solver_file = tmp_path / "a+b (x)" / "submission.py"
        solver_file.parent.mkdir()
        solver_file.write_text(cleandoc(self.EXT_SOLVER))
        with temp_benchmark() as bench, CaptureCmdOutput() as out:
            run([str(bench.benchmark_dir),
                 *"-d test-dataset -n 1 -r 1 --no-plot".split(),
                 "-s", str(solver_file)],
                'benchopt', standalone_mode=False)

        out.check_output(r'ext-solver\[scale=1\]:')

    def test_solver_from_missing_file(self):
        with temp_benchmark() as bench:
            missing = str(Path(bench.benchmark_dir) / "no_such_solver.py")
            with pytest.raises(click.BadParameter, match="find file"):
                run([str(bench.benchmark_dir), "--no-plot", "-s", missing],
                    'benchopt', standalone_mode=False)

    def test_raise_on_error(self, no_debug_log):
        # BENCHOPT_RAISE_ON_ERROR re-raises the first solver error (fail-fast),
        # without enabling the debug logging that BENCHOPT_DEBUG would.
        solver = """from benchopt.utils.temp_benchmark import TempSolver
            class Solver(TempSolver):
                name = "failing-solver"
                def run(self, n_iter): raise ValueError("Intentional Error")
        """
        with temp_benchmark(solvers=[solver]) as bench:
            cmd = [str(bench.benchmark_dir),
                   *"-d test-dataset -s failing-solver -n 1 -r 1".split(),
                   "--no-plot"]

            # Without the flag: the error is caught and the empty run exits 1.
            with CaptureCmdOutput(exit=1):
                run(cmd, 'benchopt', standalone_mode=False)

            # With the flag: the error propagates so the run fails fast.
            with patch_var_env("BENCHOPT_RAISE_ON_ERROR", 1):
                with pytest.raises(ValueError, match="Intentional Error"):
                    run(cmd, 'benchopt', standalone_mode=False)

    def test_handle_class_init_error(self):
        # dataset with a wrong param name
        dataset = """from benchopt.utils.temp_benchmark import TempDataset
            class Dataset(TempDataset):
                name = 'buggy-dataset'
                parameters = {'wrong_param_name': [1]}
                def __init__(self, param=1): pass
        """
        with temp_benchmark(datasets=dataset) as bench:
            run_cmd = f"{bench.benchmark_dir} -n 1 --no-plot".split()

            error_match = r"Dataset<buggy-dataset>.*'wrong_param_name'"
            with pytest.raises(TypeError, match=error_match):
                run(run_cmd, 'benchopt', standalone_mode=False)

    def test_result_collection(self, no_debug_log):
        solver = """from benchopt.utils.temp_benchmark import TempSolver

            class Solver(TempSolver):
                name = "test-solver"
                parameters = {'param': [0]}
                def run(self, n_iter): print(f'#RUN{self.param}')
            """

        with temp_benchmark(solvers=[solver]) as bench:
            with CaptureCmdOutput() as out:
                run([str(bench.benchmark_dir),
                    *'-d test-dataset -n 1 -r 1 --no-plot'.split(),
                    *'-s test-solver'.split()],
                    'benchopt', standalone_mode=False)

            out.check_output('#RUN0', repetition=2)
            out.check_output('#RUN1', repetition=0)

            with CaptureCmdOutput() as out:
                run([
                    str(bench.benchmark_dir),
                    *'-d test-dataset -n 1 -r 1 --no-plot --collect'.split(),
                    *'-s test-solver[param=[0,1]]'.split()
                ], 'benchopt', standalone_mode=False)

            # check that no solver where run
            out.check_output('#RUN0', repetition=0)
            out.check_output('#RUN1', repetition=0)

            # check that the results where collected for the correct solvers
            assert len(out.result_files) == 1, out
            out.check_output(r'done \(not enough run\)', repetition=1)
            out.check_output('not run yet', repetition=1)

    def test_collect_no_cache_incompatible(self, no_debug_log):
        with temp_benchmark() as bench:
            with pytest.raises(click.BadParameter, match="--collect"):
                run(f"{bench.benchmark_dir} --no-plot --collect --no-cache"
                    .split(), standalone_mode=False)

    def test_collect_force_warns(self, no_debug_log):
        # Forced results can't be collected: no way to tell old from new.
        with temp_benchmark() as bench:
            with pytest.warns(UserWarning, match="cannot be collected"):
                with CaptureCmdOutput(exit=1) as out:
                    run(f"{bench.benchmark_dir} --no-plot --collect "
                        "-d test-dataset -f test-solver".split(),
                        standalone_mode=False)
        out.check_output("not run yet", repetition=1)

    def test_complete_tags(self):
        solvers, datasets = _tagged_components()
        with temp_benchmark(solvers=solvers, datasets=datasets) as bench:
            benchmark = str(bench.benchmark_dir)
            _test_shell_completion(
                run, [benchmark, "-s"], [
                    ("tag:g", ["tag:gpu"]),
                    ("tag:", ["tag:cpu", "tag:easy", "tag:gpu", "tag:hard"]),
                ]
            )
            _test_shell_completion(
                run, [benchmark, "-d"], [("tag:l", ["tag:large"])]
            )

    def test_complete_bench(self, bench_completion_cases):  # noqa: F811

        # Completion for benchmark name
        _test_shell_completion(run, [], bench_completion_cases)

    def test_complete_solvers(self, solver_completion_cases):  # noqa: F811
        benchmark_dir, solver_completion_cases = solver_completion_cases

        # Completion for solvers
        _test_shell_completion(
            run, [str(benchmark_dir), '-s'], solver_completion_cases
        )

    def test_complete_datasets(self, dataset_completion_cases):  # noqa: F811
        benchmark_dir, dataset_completion_cases = dataset_completion_cases

        # Completion for datasets
        _test_shell_completion(
            run, [str(benchmark_dir), '-d'], dataset_completion_cases
        )


class TestRunCmdConfig:

    @pytest.mark.parametrize('config, msg', [
        ("some_unknown_option: 0", "Invalid config file option"),
        ("solver: [",  "expected the node content"),
    ], ids=['invalid_option', 'invalid_syntax'])
    def test_invalid_config_file(self, config, msg):

        with temp_benchmark(config=config) as bench:
            with pytest.raises(Exception, match=msg):
                run(f'{bench.benchmark_dir} --config '
                    f'{bench.benchmark_dir / "config.yml"}'.split(),
                    'benchopt', standalone_mode=False)

    def test_config_file(self, no_debug_log):
        n_reps = 2
        config = f"""
        objective:
          - test-objective
        dataset:
          - test-dataset
        solver:
          - test-solver[param1=42]
        n-repetitions: {n_reps}
        max-runs: 0
        """

        solver = """from benchopt.utils.temp_benchmark import TempSolver

        class Solver(TempSolver):
            name = "test-solver"
            parameters = {'param1':[0]}
            strategy = "run_once"

            def run(self, _): print(f"Solver#RUN#{self.param1}")
        """

        with temp_benchmark(config=config, solvers=solver) as bench:
            with CaptureCmdOutput() as out:
                run(
                    f"{bench.benchmark_dir} --no-plot --config "
                    f"{bench.benchmark_dir / 'config.yml'}".split(),
                    'benchopt', standalone_mode=False
                )

            out.check_output('test-objective', repetition=1)
            out.check_output('test-dataset', repetition=1)
            out.check_output('simulated', repetition=0)
            out.check_output(r'test-solver\[param1=42\]:', repetition=n_reps+1)
            out.check_output(r'test-solver\[param1=0\]:', repetition=0)

            # test that CLI options take precedence
            with CaptureCmdOutput() as out:

                run(
                    f"{bench.benchmark_dir} --no-plot --config "
                    f"{bench.benchmark_dir / 'config.yml'} "
                    "-s test-solver[param1=27] -r 1".split(),
                    'benchopt', standalone_mode=False)

            out.check_output('test-objective', repetition=1)
            out.check_output('test-dataset', repetition=1)
            out.check_output('simulated', repetition=0)
            out.check_output(r'test-solver\[param1=27\]:', repetition=2)
            out.check_output(r'test-solver\[param1=42\]:', repetition=0)
            out.check_output(r'test-solver\[param1=0\]:', repetition=0)

    def test_tag_filters_from_config(self):
        config = """
        solver:
          - tag:gpu
        dataset:
          - tag:large
        n-repetitions: 1
        max-runs: 1
        plot: false
        """
        solvers, datasets = _tagged_components()
        with temp_benchmark(
                config=config, solvers=solvers, datasets=datasets) as bench:
            args = [
                str(bench.benchmark_dir), "--config",
                str(bench.benchmark_dir / "config.yml")
            ]
            with CaptureCmdOutput() as out:
                run(args, "benchopt", standalone_mode=False)

            out.check_output("RUN#cpu-solver", repetition=0)
            out.check_output("RUN#gpu-solver")
            out.check_output("RUN#hard-solver")
            out.check_output("DATA#small-data", repetition=0)
            out.check_output("DATA#large-data")
            out.check_output("DATA#private-data")

            with CaptureCmdOutput() as out:
                run([
                    *args, "-s", "tag:cpu", "--no-cache"
                ], "benchopt", standalone_mode=False)

            out.check_output("RUN#cpu-solver")
            out.check_output("RUN#gpu-solver", repetition=0)
            out.check_output("RUN#hard-solver", repetition=0)

    def test_tag_expressions_from_config(self):
        config = """
        solver:
          - tag:easy and not tag:gpu
          - tag:hard
        dataset: [tag:small, tag:large]
        n-repetitions: 1
        max-runs: 1
        plot: false
        """
        solvers, datasets = _tagged_components()
        with temp_benchmark(
                config=config, solvers=solvers, datasets=datasets) as bench, \
                CaptureCmdOutput() as out:
            run([
                str(bench.benchmark_dir), "--config",
                str(bench.benchmark_dir / "config.yml")
            ], "benchopt", standalone_mode=False)

        out.check_output("RUN#cpu-solver")
        out.check_output("RUN#gpu-solver", repetition=0)
        out.check_output("RUN#hard-solver")
        out.check_output("DATA#small-data")
        out.check_output("DATA#large-data")
        out.check_output("DATA#private-data")

    def test_config_file_single_line(self, no_debug_log):
        n_reps = 2
        config = f"""
        objective: test-objective
        dataset: test-dataset
        solver: test-solver[param1=42]
        n-repetitions: {n_reps}
        max-runs: 0
        """

        solver = """from benchopt.utils.temp_benchmark import TempSolver

        class Solver(TempSolver):
            name = "test-solver"
            parameters = {'param1':[0]}
            strategy = "run_once"
            def run(self, _): print(f"Solver#RUN#{self.param1}")
        """

        with temp_benchmark(config=config, solvers=solver) as bench:
            with CaptureCmdOutput() as out:
                run(
                    f"{bench.benchmark_dir} --no-plot --config "
                    f"{bench.benchmark_dir / 'config.yml'}".split(),
                    'benchopt', standalone_mode=False
                )
            out.check_output(r'test-solver\[param1=42\]:', repetition=n_reps+1)
