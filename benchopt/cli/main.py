import shlex
import subprocess
import yaml
import click
import warnings
from pathlib import Path

from benchopt.benchmark import Benchmark
from benchopt.config import get_setting
from benchopt.cli.completion import complete_solvers
from benchopt.cli.completion import complete_datasets
from benchopt.cli.completion import complete_benchmarks
from benchopt.cli.completion import complete_conda_envs
from benchopt.cli.completion import complete_config_files
from benchopt.utils.misc import get_benchopt_requirement
from benchopt.utils.conda_env_cmd import list_conda_envs
from benchopt.utils.conda_env_cmd import create_conda_env
from benchopt.utils.shell_cmd import IS_CMD
from benchopt.utils.shell_cmd import _run_shell_in_conda_env
from benchopt.utils.conda_env_cmd import get_env_info
from benchopt.utils.profiling import print_stats
from benchopt.parallel_backends import check_parallel_config


main = click.Group(
    name='Main commands',
    help="Main commands that are used in ``benchopt``."
)


def _get_run_args(cli_kwargs, config_file_kwargs):
    ctx = click.get_current_context()
    for k, v in config_file_kwargs.items():
        # click maps options names to variable names by removing '--' and
        # replacing '-' by '_'. We use the same mapping to convert options from
        # config_file, so that variable names match
        var_name = k.replace('-', '_')

        if var_name not in cli_kwargs:
            raise ValueError(
                f"Invalid config file option {k}. "
                "See list of valid options with `benchopt run -h`.")

        # parse if value is on a single line
        if (not isinstance(v, list) and
                var_name in ["objective", "dataset", "solver"]):
            v = [v]

        # only override CLI variables if they have their default value
        if (ctx.get_parameter_source(var_name) is not None and
                ctx.get_parameter_source(var_name).name == 'DEFAULT'):
            cli_kwargs[var_name] = v

    return_names = [
        "benchmark",
        "solver",
        "force_solver",
        "dataset",
        "objective",
        "max_runs",
        "n_repetitions",
        "timeout",
        "no_timeout",
        "collect",
        "plot",
        "display",
        "html",
        "n_jobs",
        "parallel_config",
        "group_by",
        "pdb",
        "profile",
        "env_name",
        "no_cache",
        "output",
        "seed",
        "checkpoint",
        "no_eval",
    ]
    return [cli_kwargs[name] for name in return_names]


@main.command(
    help="Run a benchmark with benchopt.",
    epilog="To (re-)install the required solvers and datasets "
    "in a benchmark-dedicated conda environment or in your own "
    "conda environment, see the command `benchopt install`."
)
@click.argument('benchmark', default=Path.cwd(), type=click.Path(exists=True),
                shell_complete=complete_benchmarks)
@click.option('--objective', '-o',
              metavar='<objective_filter>', multiple=True, type=str,
              help="Select the objective based on its parameters, with the "
              "syntax `objective[parameter=value]`. This can be used to only "
              "include one set of parameters. ")
@click.option('--solver', '-s',
              metavar="<solver_name>", multiple=True, type=str,
              help="Include <solver_name> in the benchmark. By default, all "
              "solvers are included. When `-s` is used, only listed solvers"
              " are included. Note that <solver_name> can include parameters,"
              " with the syntax `solver[parameter=value]`. A path to a `.py` "
              "file loads the Solver directly from that file, even outside "
              "the benchmark's `solvers/` folder. "
              "To include multiple solvers, use multiple `-s` options.",
              shell_complete=complete_solvers)
@click.option('--force-solver', '-f',
              metavar="<solver_name>", multiple=True, type=str,
              help="Force the re-run for <solver_name>. This "
              "avoids caching effect when adding a solver. "
              "To select multiple solvers, use multiple `-f` options.",
              shell_complete=complete_solvers)
@click.option('--dataset', '-d',
              metavar="<dataset_name>", multiple=True, type=str,
              help="Run the benchmark on <dataset_name>. By default, all "
              "datasets are included. When `-d` is used, only listed datasets"
              " are included. Note that <dataset_name> can include parameters,"
              " with the syntax `dataset[parameter=value]`. A path to a `.py` "
              "file loads the Dataset directly from that file, even outside "
              "the benchmark's `datasets/` folder. "
              "To include multiple datasets, use multiple `-d` options.",
              shell_complete=complete_datasets)
@click.option("--max-runs", "-n",
              metavar="<int>", default=100, show_default=True, type=int,
              help='Maximal number of runs for each solver. This corresponds '
              'to the number of points in the time/accuracy curve.')
@click.option('--n-repetitions', '-r',
              metavar='<int>', default=None, show_default=True, type=int,
              help='Number of repetitions that are averaged to estimate the '
              'runtime.')
@click.option('--timeout',
              default=None, show_default=True, type=str,
              help='Stop a solver when run for more than <timeout> seconds. '
              'The syntax 10h or 10m can be used to denote 10 hours or '
              'minutes respectively. Not compatible with the --no-timeout '
              'option.')
@click.option('--no-timeout',
              is_flag=True,
              help='If set, prevent solvers from stopping after running for '
              'a long time. Not compatible with the --timeout option.')
@click.option('--collect',
              is_flag=True,
              help='If set, this run will only collect results which are '
              'already available in the cache. This flag allows to collect '
              'results while all the solvers are not finished yet.')
@click.option('--config', 'config_file', default=None,
              shell_complete=complete_config_files,
              help="YAML configuration file containing benchmark options.")
@click.option('--plot/--no-plot', default=True,
              help="Whether or not to create plots from the results. "
              "Default is True.")
@click.option('--display/--no-display', default=True,
              help="Whether or not to display the plot on the screen. "
              "Default is True.")
@click.option('--html/--no-html', default=True,
              help="If set to True (default), render the results as an HTML "
              "page, otherwise create matplotlib figures, saved as PNG.")
@click.option("--n-jobs", "-j",
              metavar="<int>", default=None, show_default=True, type=int,
              help="Maximal number of workers to run the benchmark in "
              "parallel.")
@click.option("--parallel-config",
              metavar="<parallel_config.yml>", default=None,
              help="Run in parallel with the specified backend configuration. "
              "The YAML file provided to this argument is used to setup the"
              "parallel run. See :ref:`parallel_run` for a detailed "
              "description.")
@click.option("--group-by", metavar="<axes>", default=None, type=str,
              help="Comma-separated axes to hold constant per batch of runs "
              "(outermost first), grouping runs into fewer execution units to "
              "cut per-run overhead, e.g. `--group-by dataset,objective`. "
              "Valid axes: dataset, objective, solver, repetition. Overrides "
              "`group_by` from --parallel-config. See :ref:`run_grouping`.")
@click.option("--pdb",
              is_flag=True,
              help="Launch a debugger if there is an error. This will launch "
              "ipdb if it is installed and default to pdb otherwise.")
@click.option('--profile',
              is_flag=True,
              help="Will do line profiling on all functions with @profile "
                   "decorator. Requires the line-profiler package. "
                   "The profile decorator needs to be imported "
                   "with: from benchopt.utils import profile")
@click.option('--local', '-l', 'env_name',
              flag_value='False', default=True,
              help="Run the benchmark in the local conda environment.")
@click.option('--env', '-e', 'env_name',
              flag_value='True',
              help="Run the benchmark in a dedicated conda environment "
              "for the benchmark. The environment is named "
              "benchopt_<BENCHMARK>.")
@click.option('--env-name', 'env_name',
              metavar="<env_name>", type=str, default='False',
              shell_complete=complete_conda_envs,
              help="Run the benchmark in the conda environment "
              "named <env_name>. To install the required solvers and "
              "datasets, see the command `benchopt install`.")
@click.option('--no-cache',
              is_flag=True,
              help='If set, disable the cache on disk for the run. Note that '
              'this makes the run less tolerant to errors, use with caution.')
@click.option("--output", default="None", type=str,
              help="Name or path for the result output. "
              "A bare name is stored at "
              "<BENCHMARK>/outputs/<name>.parquet; "
              "if another result file has the same name, a number is appended "
              "to distinguish them "
              "(ex: <BENCHMARK>/outputs/<name>_1.parquet). "
              "A value containing a path separator (e.g. "
              "`out/results.parquet` or an absolute path) is treated as an "
              "explicit path and written exactly there, leaving the benchmark "
              "folder untouched. "
              "If not provided, the output will be saved as "
              "<BENCHMARK>/outputs/benchopt_run_<timestamp>.parquet."
              )
@click.option('--seed',
              metavar="<seed>", type=int, default=None,
              help="Seed to control the stochasticity of the "
              "benchmark. If it is not provided, an arbitrary seed is "
              "selected to make the benchmark reproducible.")
@click.option('--checkpoint',
              type=click.Choice(['resume', 'rescore', 'refresh', 'off']),
              default='resume', show_default=True,
              help="How to use the checkpoints of the solvers, given to "
              "their callback or stored in `get_checkpoint_path()`. With "
              "`resume`, they are reused. With `rescore`, the ones given to "
              "the callback are also evaluated again. With `refresh`, they "
              "are removed and the runs are forced, to train from scratch. "
              "With `off`, they are stored in a temporary folder, so none is "
              "reused nor kept.")
@click.option('--no-eval',
              is_flag=True,
              help="If set, only run the first of the runs that share their "
              "checkpoints, i.e. that only differ by their `eval_parameters`. "
              "This trains each model once. Run again without this flag to "
              "get the other runs from the checkpoints.")
def run(config_file=None, **kwargs):
    if config_file is not None:
        with open(config_file, "r") as f:
            config = yaml.safe_load(f)
    else:
        config = {}

    (
        benchmark, solver_names, forced_solvers, dataset_names,
        objective_filters, max_runs, n_repetitions, timeout, no_timeout,
        collect, plot, display, html, n_jobs, parallel_config, group_by, pdb,
        do_profile, env_name, no_cache, output, seed, checkpoint, no_eval
    ) = _get_run_args(kwargs, config)

    if env_name == "False":
        print("Benchopt is running!")
    else:
        if env_name == 'True':
            print("Launching benchopt in a dedicated conda environment")
        else:
            # check provided <env_name>
            # (to avoid empty name like `--env-name ""`)
            if len(env_name) == 0:
                raise RuntimeError("Empty environment name.")
            print(f"Launching benchopt in env {env_name}")

    # If --no-timeout is set and --timeout is not, skip these blocks
    # and keep timeout = None
    if no_timeout and timeout is not None:
        raise click.BadParameter(
            'You cannot specify both --timeout and --no-timeout options.'
        )

    if collect and no_cache:
        raise click.BadParameter(
            'You cannot use --collect with --no-cache.'
        )

    if collect and forced_solvers:
        warnings.warn(
            "Forced solvers cannot be collected with --collect: there is no "
            "way to tell whether a cached result is old or new, so "
            "they are reported as 'not run yet'."
        )

    if not no_timeout:
        if timeout is None:
            timeout = get_setting('default_timeout')
        else:
            try:
                timeout = int(float(timeout))
            except ValueError:  # already under string format
                import pandas as pd
                timeout = pd.to_timedelta(timeout).total_seconds()

    # Create the Benchmark object
    benchmark = Benchmark(benchmark, no_cache=no_cache, seed=seed)

    # Check if the benchmark is compatible with the current benchopt version
    if benchmark.min_version is not None:
        from packaging.version import parse
        from benchopt import __version__

        # Avoid dev versions
        normalized_version = parse(parse(__version__).base_version)
        if normalized_version < parse(benchmark.min_version):
            raise RuntimeError(
                f"benchopt version {__version__} is too old to run this  "
                f"benchmark, version {benchmark.min_version} is required. "
                "Please update benchopt with `pip install -U benchopt` "
                "for this benchmark."
            )

    # If env_name is False, run in the current environment.
    if env_name == 'False':
        from benchopt.runner import _run_benchmark

        if do_profile:
            from benchopt.utils.profiling import use_profile
            use_profile()  # needs to be called before validate_solver_patterns

        # Get the config for parallel runs
        parallel_config = check_parallel_config(
            parallel_config, n_jobs, group_by=group_by
        )

        print("Loading objective, datasets and solvers...", end='', flush=True)
        # Check that the objective is installed or raise an error
        objective = benchmark.get_benchmark_objective()
        objective.is_installed(raise_on_not_installed=True)

        # Check that the dataset/solver patterns match actual dataset
        datasets = benchmark.check_dataset_patterns(dataset_names)
        objectives = benchmark.check_objective_filters(objective_filters)
        print(" done.")

        # pyyaml returns tuples: make sure everything is a list
        if isinstance(solver_names, dict):
            solver_names = [solver_names]
        elif isinstance(solver_names, tuple):
            solver_names = list(solver_names)
        solvers = benchmark.check_solver_patterns(
            solver_names + list(forced_solvers)
        )
        exit_code, _ = _run_benchmark(
            benchmark, solvers, forced_solvers,
            datasets=datasets, objectives=objectives,
            max_runs=max_runs, n_repetitions=n_repetitions,
            timeout=timeout, output_file=output, plot_result=plot,
            display=display, html=html, collect=collect,
            parallel_config=parallel_config, pdb=pdb, checkpoint=checkpoint,
            no_eval=no_eval,
        )

        print_stats()  # print profiling stats (does nothing if not profiling)

        if exit_code != 0:
            raise SystemExit(exit_code)
        return

    default_conda_env, all_conda_envs = list_conda_envs()

    # If env_name is True, the flag `--env` has been used. Create a conda env
    # specific to the benchmark (if not existing).
    # Else, use the <env_name> value.

    # check if any current conda environment
    if default_conda_env is None:
        raise RuntimeError(
            "No conda environment is activated. "
            "You should be in a conda environment to use "
            "'benchopt run' with options '-e/--env' or '--env-name'."
        )

    # Check the name of the environment the benchmark will be run in
    if env_name == 'True':
        env_name = f"benchopt_{benchmark.name}"
        install_cmd = f"`benchopt install -e {benchmark.benchmark_dir}`"
    else:
        install_cmd = (
            f"`benchopt install --env-name {env_name} "
            f"{benchmark.benchmark_dir}`"
        )

    # check if the environment exists
    if env_name not in all_conda_envs:
        raise RuntimeError(
            f"The default env '{env_name}' for benchmark {benchmark.name} "
            f"does not exist. Make sure to run {install_cmd} to create the "
            "benchmark and install the dependencies."
        )

    # check if environment was set up with benchopt
    env_info = get_env_info(env_name)
    if env_info['version'] is None:
        raise RuntimeError(
            f"benchopt is not installed in env '{env_name}', "
            "see the command `benchopt install` to setup the environment."
        )
    # check against running version
    from benchopt import __version__ as benchopt_version_running
    _, is_editable_running = get_benchopt_requirement()
    if (benchopt_version_running != env_info['version'] and not
            (is_editable_running and env_info['is_editable'])):
        warnings.warn(
            f"Benchopt running version ({benchopt_version_running}) "
            f"and version in env {env_name} ({env_info['version']}) differ")

    # run the command in the conda env
    solvers_option = " ".join([f'-s "{s}"' for s in solver_names])
    forced_solvers_option = " ".join([f'-f "{s}"' for s in forced_solvers])
    datasets_option = " ".join([f'-d "{d}"' for d in dataset_names])
    objective_option = " ".join([f'-o "{o}"' for o in objective_filters])
    parallel_args = ""
    if n_jobs:
        parallel_args += f"--n-jobs {n_jobs} "
    if parallel_config:
        parallel_args += rf"--parallel-config {parallel_config} "
    if group_by:
        gb = group_by if isinstance(group_by, str) else ",".join(group_by)
        parallel_args += f'--group-by "{gb}" '
    cmd = (
        rf"benchopt run --local {benchmark.benchmark_dir} "
        rf"{f'--n-repetitions {n_repetitions}' if n_repetitions else ''} "
        rf"--max-runs {max_runs} "
        rf"{f'--timeout {timeout} ' if timeout is not None else ''}"
        rf"{'--no-timeout ' if no_timeout else ''} "
        rf"{solvers_option} {forced_solvers_option} "
        rf"{datasets_option} {objective_option} "
        rf"{'--plot' if plot else '--no-plot'} "
        rf"{'--display' if display else '--no-display'} "
        rf"{'--html' if html else '--no-html'} "
        rf"{parallel_args}"
        rf"{'--pdb ' if pdb else ''}"
        rf"{'--profile ' if do_profile else ''}"
        rf"{f'--seed {seed} ' if seed is not None else ''}"
        rf"--checkpoint {checkpoint} "
        rf"{'--no-eval ' if no_eval else ''}"
        rf"--output {output}"
        .replace('\\', '\\\\')
    )
    exit_code = _run_shell_in_conda_env(
        cmd, env_name=env_name, capture_stdout=False
    )
    if exit_code != 0:
        raise SystemExit(exit_code)


@main.command(
    help="Prepare datasets for a benchmark by running Dataset.prepare().",
    epilog="To install the required packages for a benchmark, "
    "see the command `benchopt install`."
)
@click.argument('benchmark', default=Path.cwd(), type=click.Path(exists=True),
                shell_complete=complete_benchmarks)
@click.option('--dataset', '-d', 'dataset_names',
              metavar="<dataset_name>", multiple=True, type=str,
              help="Prepare <dataset_name>. By default, all datasets are "
              "prepared. When `-d` is used, only listed datasets are "
              "prepared. Note that <dataset_name> can include parameters "
              "with the syntax `dataset[parameter=value]`. "
              "To prepare multiple datasets, use multiple `-d` options. "
              "To prepare all datasets, use -d 'all' option.",
              shell_complete=complete_datasets)
@click.option('--config', 'config_file', default=None,
              shell_complete=complete_config_files,
              help="YAML configuration file containing benchmark options. "
              "The `dataset` key is used to select which datasets to prepare.")
@click.option('--force',
              is_flag=True,
              help="If this flag is set, re-run preparation even if the "
              "result is already cached.")
@click.option('--n-jobs', '-j',
              metavar="<int>", default=None, type=int,
              help="Maximal number of workers to prepare the datasets in "
              "parallel.")
@click.option('--parallel-config',
              metavar="<parallel_config.yml>", default=None,
              help="Run in parallel with the specified backend configuration. "
              "Same interface as `benchopt run --parallel-config`.")
@click.option('--env', '-e', 'env_name',
              flag_value='True', type=str, default='False',
              help="Run preparation in a dedicated conda environment "
              "for the benchmark. "
              "The environment is named 'benchopt_<BENCHMARK>'.")
@click.option('--env-name', 'env_name',
              metavar="<env_name>", type=str, default='False',
              shell_complete=complete_conda_envs,
              help="Run preparation in the conda environment "
              "named <env_name>.")
@click.option('--seed',
              metavar="<seed>", type=int, default=None,
              help="Seed to control the stochasticity of the data "
              "preparation. Use the same seed as `benchopt run` to make sure "
              "the prepared data matches the one used during the run.")
def prepare(benchmark, dataset_names, config_file=None,
            force=False, n_jobs=None, parallel_config=None, env_name='False',
            seed=None):

    if config_file is not None:
        with open(config_file, "r") as f:
            config = yaml.safe_load(f)
        if not dataset_names:
            dataset_names = config.get("dataset", tuple())

    benchmark = Benchmark(benchmark, seed=seed)

    # Resolve env name (same logic as install)
    if env_name == 'False':
        env_name = None
    elif env_name == 'True':
        env_name = f"benchopt_{benchmark.name}"
    else:
        if len(env_name) == 0:
            raise RuntimeError("Empty environment name.")

    datasets = benchmark.check_dataset_patterns(dataset_names)

    parallel_config = check_parallel_config(parallel_config, n_jobs)
    print(f"Preparing datasets for benchmark '{benchmark.name}'")
    exit_code = benchmark.prepare_all_data(
        datasets, force=force, parallel_config=parallel_config
    )
    if exit_code != 0:
        raise SystemExit(exit_code)


@main.command(
    help="Install the requirements (solvers/datasets) for a benchmark."
)
@click.argument('benchmark', default=Path.cwd(), type=click.Path(exists=True),
                shell_complete=complete_benchmarks)
@click.option('--force', '-f',
              is_flag=True,
              help="If this flag is set, the reinstallation of "
              "the benchmark requirements is forced.")
@click.option('--minimal', is_flag=True,
              help="If this flag is set, only install requirements for the "
              "benchmark's objective.")
@click.option('--solver', '-s', 'solver_names',
              metavar="<solver_name>", multiple=True, type=str,
              help="Include <solver_name> in the installation. "
              "By default, all solvers are included except "
              "when -d flag is used. If -d flag is used, then "
              "no solver is included by default. "
              "When `-s` is used, only listed estimators are included. "
              "To include multiple solvers, use multiple `-s` options."
              "To include all solvers, use -s 'all' option.",
              shell_complete=complete_solvers)
@click.option('--dataset', '-d', 'dataset_names',
              metavar="<dataset_name>", multiple=True, type=str,
              help="Install the dataset <dataset_name>. By default, all "
              "datasets are included, except when -s flag is used. "
              "If -s flag is used, then no dataset is included. "
              "When `-d` is used, only listed datasets "
              "are included. Note that <dataset_name> can include parameters "
              "with the syntax `dataset[parameter=value]`. "
              "To include multiple datasets, use multiple `-d` options."
              "To include all datasets, use -d 'all' option.",
              shell_complete=complete_datasets)
@click.option('--config', 'config_file', default=None,
              shell_complete=complete_config_files,
              help="YAML configuration file containing benchmark options, "
              "whose solvers and datasets will be installed.")
@click.option('--download', is_flag=True,
              help="Deprecated. Use --prepare instead.",
              hidden=True)
@click.option('--prepare', is_flag=True,
              help="If this flag is set, call `Dataset.prepare()` for all "
              "datasets after installation to ensure data are ready.")
@click.option('--env', '-e', 'env_name',
              flag_value='True', type=str, default='False',
              help="Install all requirements in a dedicated "
              "conda environment for the benchmark. "
              "The environment is named 'benchopt_<BENCHMARK>' and all "
              "solver dependencies and datasets are installed in it.")
@click.option('--env-name', 'env_name',
              metavar="<env_name>", type=str, default='False',
              shell_complete=complete_conda_envs,
              help="Install the benchmark requirements in the "
              "conda environment named <env_name>. If it does not exist, "
              "it will be created by this command.")
@click.option('--recreate', is_flag=True,
              help="If this flag is set, start with a fresh conda "
              "environment. It can only be used combined with options "
              "`-e/--env` or `--env-name`.")
@click.option('--quiet', '-q', 'quiet', is_flag=True, default=False,
              show_default=True,
              help="If this flag is set, conda's output is silenced.")
@click.option('--yes', '-y', 'confirm', is_flag=True,
              help="If this flag is set, no confirmation will be asked "
              "to the user to install requirements in the current environment."
              " Useless with options `-e/--env` or `--env-name`.")
@click.option('--gpu', is_flag=True, default=False,
              help="Use this flag to install requirements['gpu'] for solvers "
                   "and datasets that have different requirements for GPU and "
                   "CPU.")
def install(
        benchmark, minimal, solver_names, dataset_names, config_file=None,
        force=False, recreate=False, env_name='False', confirm=False,
        quiet=False, download=False, prepare=False, gpu=False):

    if config_file is not None:
        with open(config_file, "r") as f:
            config = yaml.safe_load(f)
        if not dataset_names:
            dataset_names = config.get("dataset", tuple())
        if not solver_names:
            solver_names = config.get("solver", tuple())
            forced_solvers = config.get("force-solver", tuple())
            solver_names = list(solver_names) + list(forced_solvers)

    # Instantiate the benchmark
    benchmark = Benchmark(benchmark)

    # Get a list of all conda envs
    default_conda_env, conda_envs = list_conda_envs()
    env_need_confirm = False

    # check if any current conda environment
    if default_conda_env is None:
        raise RuntimeError(
            "No conda environment is activated. "
            "You should be in a conda environment to use "
            "'benchopt install'."
        )

    print(f"Installing '{benchmark.name}' requirements")
    # If env_name is False (default), installation in the current environment.
    if env_name == 'False':
        env_name = None
        # incompatible with the 'recreate' flag to avoid messing with the
        # user environment
        if recreate:
            msg = "Cannot recreate conda env without using options " + \
                "'-e/--env' or '--env-name'."
            raise RuntimeError(msg)
        if not confirm:
            env_need_confirm = default_conda_env

    else:
        # If env_name is True, the flag `--env` has been used. Create a conda
        # env specific to the benchmark. Else, use the <env_name> value.
        if env_name == 'True':
            env_name = f"benchopt_{benchmark.name}"
        else:
            # check provided <env_name>
            # (to avoid empty name like `--env-name ""`)
            if len(env_name) == 0:
                raise RuntimeError("Empty environment name.")
            # avoid recreating 'base' conda env`
            if env_name == 'base' and recreate:
                raise RuntimeError(
                    "Impossible to recreate 'base' conda environment."
                )

    # Don't import modules when parsing dependencies for another env.
    from ..utils.dynamic_modules import skip_import_ctx
    with skip_import_ctx(env_name is not None):
        if env_name is not None:
            # create environment if necessary
            create_conda_env(
                env_name, benchmark=benchmark, recreate=recreate, quiet=quiet
            )

        # List solver and datasets classes to install
        if len(dataset_names) == 0 and len(solver_names) > 0:
            datasets = []
        else:
            datasets = benchmark.check_dataset_patterns(dataset_names)
        if len(solver_names) == 0 and len(dataset_names) > 0:
            solvers = []
        else:
            solvers = benchmark.check_solver_patterns(
                solver_names, class_only=True
            )

        # install requirements
        print("# Install", flush=True)
        exit_code = benchmark.install_all_requirements(
            include_solvers=solvers, include_datasets=datasets,
            minimal=minimal, env_name=env_name, force=force, quiet=quiet,
            download=download, prepare=prepare, gpu=gpu,
            env_need_confirm=env_need_confirm
        )
    if exit_code != 0:
        raise SystemExit(exit_code)


@main.command(
    help="Test a benchmark for benchopt. The benchmark must feature a "
    "simulated dataset to test for all solvers. For more info about the "
    "benchmark tests configuration and requirements, see :ref:`test_config`.",
    epilog="Other arguments are passed to pytest, e.g. `-k EXPR`, `-x`, and "
    "the benchopt options `--skip-install` (skip the solvers' install tests) "
    "and `--skip-env` (skip the tests that create a conda env).",
    context_settings=dict(ignore_unknown_options=True)
)
@click.argument('benchmark', default=Path.cwd(), type=click.Path(exists=True),
                shell_complete=complete_benchmarks)
@click.option('--env-name', type=str, default=None, metavar='NAME',
              shell_complete=complete_conda_envs,
              help='Environment to run the tests in. If it is not provided, '
              'the tests run in the current environment, and the install '
              'tests create a temporary one.')
@click.option('--recreate', is_flag=True,
              help="If this flag is set, start with a fresh conda "
              "environment. It can only be used combined with option "
              "`--env-name`.")
@click.argument('pytest_args', nargs=-1, type=click.UNPROCESSED)
def test(benchmark, env_name, recreate, pytest_args):

    benchmark = Benchmark(benchmark)

    from benchopt.tests import __file__ as _bench_test_module
    _bench_test_module = Path(_bench_test_module).parent

    # Quoted, as the command goes through a shell script: `-k "not a"`.
    join = subprocess.list2cmdline if IS_CMD else shlex.join
    pytest_args = join((
        "-p", "benchopt.tests.fixtures", "--rootdir", str(_bench_test_module),
        *pytest_args
    ))

    env_option = ''
    if env_name is not None:
        benchmark.create_test_env(env_name, recreate=recreate)
        env_option = f'--test-env {env_name}'

    _bench_test_file = _bench_test_module / "test_benchmarks.py"

    cmd = (
        f'python -m pytest {pytest_args} {_bench_test_file} '
        f'--benchmark {benchmark.benchmark_dir} {env_option} '
        # Make sure to not modify sys.path to add test file from current env
        # in sub conda env as there might be different python versions.
        '--import-mode importlib'
    )

    exit_code = _run_shell_in_conda_env(
        cmd, env_name=env_name, capture_stdout=False
    )
    if exit_code != 0:
        raise SystemExit(exit_code)
