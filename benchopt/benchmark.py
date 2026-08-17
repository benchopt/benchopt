import sys
import click
import warnings
import importlib
import itertools
from pathlib import Path

try:
    # compat with joblib version < 1.6
    from joblib.externals import cloudpickle
except ImportError:
    import cloudpickle

from .config import get_setting
from .base import BaseSolver, BaseDataset, _prepare_one

from .utils.dynamic_modules import _load_class_from_module
from .utils.dynamic_modules import FailedImport
from .utils.parametrized_name_mixin import sanitize
from .utils.parametrized_name_mixin import _get_used_parameters
from .utils.parametrized_name_mixin import _check_patterns, _select_params
from .utils.parametrized_name_mixin import _extract_options, is_file_selector

from .utils.terminal_output import colorify
from .utils.terminal_output import GREEN, YELLOW

from .utils.conda_env_cmd import install_in_conda_env
from .utils.conda_env_cmd import shell_install_in_conda_env
from .utils.shell_cmd import _run_shell_in_conda_env

# Get config values
from .config import RAISE_INSTALL_ERROR
from .parallel_backends import parallel_run
from .utils.run_context import RunContext


# Global variable to access the benchmark currently running globally
_RUNNING_BENCHMARK = None

# Constant to name cache directory, SLURM output's folder and utils module
CACHE_DIR = '__cache__'
SLURM_JOB_NAME = 'benchopt_run'
PACKAGE_NAME = "benchmark_utils"


MISSING_DEPS_MSG = (
    "This is probably due to missing dependency specification. The "
    "dependencies should be specified in the `requirements` class attribute.\n"
    "Examples:\n"
    "   requirements = ['pkg'] # conda package `pkg`\n"
    "   requirements = ['chan::pkg'] # package `pkg` in conda channel `chan`\n"
    "   requirements = ['pip::pkg'] # PyPi package `pkg`"
)


def get_running_benchmark():
    """Return the benchmark currently running."""
    return _RUNNING_BENCHMARK


def _get_class_tags(cls):
    """Return validated tags declared by a benchmark component."""
    component = cls._base_class_name
    try:
        tags = cls.tags
    except (AttributeError, TypeError, ValueError) as exc:
        raise ValueError(
            f"Could not read tags for {component} {cls.name!r}. The tags "
            "attribute must be a literal list of strings."
        ) from exc

    if not isinstance(tags, list) or not all(
            isinstance(tag, str) for tag in tags):
        raise ValueError(
            f"Invalid tags for {component} {cls.name!r}: expected a literal "
            "list of strings."
        )
    return tags.copy()


def _filter_classes_by_tags(all_classes, tags, name_type):
    """Return classes matching any requested tag."""
    if tags is None:
        return set(all_classes)
    if isinstance(tags, str):
        tags = [tags]
    if not tags:
        return set(all_classes)

    class_tags = {cls: _get_class_tags(cls) for cls in all_classes}
    available_tags = {
        tag for cls_tags in class_tags.values() for tag in cls_tags
    }
    invalid_tags = [tag for tag in tags if tag not in available_tags]
    if invalid_tags:
        available = '- ' + '\n- '.join(sorted(available_tags))
        if not available_tags:
            available = '(none)'
        raise click.BadParameter(
            f"Tags {invalid_tags} did not match any {name_type}.\n"
            f"Available {name_type} tags are:\n{available}"
        )

    return {
        cls for cls in all_classes
        if any(tag in class_tags[cls] for tag in tags)
    }


class Benchmark:
    """Benchmark exposes all constituents of the benchmark folder.

    Parameters
    ----------
    benchmark_dir : str or Path-like or Benchmark object
        Folder containing the benchmark. The folder should at least
        contain an `objective.py` file defining the `Objective`
        function for the benchmark.
        If a Benchmark object act as a no-op.
    seed: int | None
        Random seed for the benchmark. If None, an arbitrary seed is chosen.
    no_cache : bool (default: False)
        If set to True, the benchmark will not use caching.
    allow_meta_from_json : bool
        If set to True, allow the object to be instanciated even when
        objective.py cannot be found. In this case, the metadata are retrieved
        from the benchmark_meta.json file. This should only be used to generate
        HTML pages with results.

    Attributes
    ----------
    mem : joblib.Memory
        Caching mechanism for the benchmark.
    """

    def __new__(cls, benchmark_dir=None, **kwargs):
        # if already a Benchmark, act as a no-op
        if isinstance(benchmark_dir, cls):
            return benchmark_dir
        return super().__new__(cls)

    def __init__(
            self, benchmark_dir,
            seed=None,
            no_cache=False,
            allow_meta_from_json=False,
    ):
        if isinstance(benchmark_dir, self.__class__):
            return

        self.benchmark_dir = Path(benchmark_dir)
        self.no_cache = no_cache

        global _RUNNING_BENCHMARK
        _RUNNING_BENCHMARK = self
        self.set_benchmark_module()

        # Load the benchmark metadat defined in `objective.py` or
        # in `benchmark_meta.json`.
        try:
            objective = self.get_benchmark_objective()
            self.pretty_name = (
                objective.name.replace("benchmark_", "")
                .replace("_benchmark", "").replace("_", " ")
            )
            self.url = objective.url
            self.min_version = objective.min_benchopt_version
        except RuntimeError:
            if not allow_meta_from_json:
                raise click.BadParameter(
                    f"The folder '{benchmark_dir}' does not contain "
                    "`objective.py`.\nMake sure you provide the path to a "
                    "valid benchmark."
                )
            meta_data = (self.benchmark_dir / "benchmark_meta.json")
            if not meta_data.exists():
                raise FileNotFoundError(
                    "Can't find objective.py or benchmark_meta.json to get "
                    "benchmark info for the html_generation."
                )

            with meta_data.open() as f:
                import json
                meta = json.load(f)
                self.pretty_name = meta["pretty_name"]
                self.url = meta.get("url", None)

        if self.url is None:
            self.name = self.benchmark_dir.resolve().name
            self.url = f"https://github.com/benchopt/{self.name}"
        else:
            self.name = Path(self.url).name
        # replace dots to avoid issues with `with_suffix``
        self.name = self.name.replace('.', '-')

        self._seed = seed

    def __repr__(self):
        return f"Benchmark(name={self.name}, url={self.url})"

    @property
    def safe_name(self):
        "Get a safe name for the benchmark, to use in file names."
        from urllib.parse import quote
        return quote(self.name.replace(" ", "_").replace("/", "_"))

    @property
    def seed(self):
        "Only set the seed if needed in the dataset"
        if self._seed is None:
            self._seed = 0
            print(f"No seed was specified. Selected global seed: {self._seed}")
        return self._seed

    def set_benchmark_module(self):
        # add PACKAGE_NAME as a module if it exists.
        # XXX: Maybe worth using function _get_module_from_file?
        module_file = self.benchmark_dir / PACKAGE_NAME / '__init__.py'
        if module_file.exists():
            spec = importlib.util.spec_from_file_location(
                PACKAGE_NAME, module_file
            )
            module = importlib.util.module_from_spec(spec)
            sys.modules[PACKAGE_NAME] = module
            spec.loader.exec_module(module)
            cloudpickle.register_pickle_by_value(module)
        elif module_file.parent.exists():
            warnings.warn(
                "Folder `benchmark_utils` exists but is missing `__init__.py`."
                " Make sure it is a proper module to allow importing from it.",
                ImportWarning
            )

    ####################################################################
    # Helpers to access and validate objective, solvers and datasets
    ####################################################################

    def get_benchmark_objective(self):
        """Load the objective function defined in the given benchmark.

        Returns
        -------
        objective_class : class
            The class defining the objective function for the benchmark.
        """
        module_filename = self.benchmark_dir / 'objective.py'
        if not module_filename.exists():
            raise RuntimeError(
                "Did not find an `objective` module in benchmark."
            )

        return _load_class_from_module(
            self.benchmark_dir, module_filename, "Objective"
        )

    def check_objective_filters(self, objective_filters):
        "Check that the patterns are valid and return selected configurations."
        return _check_patterns(
            [self.get_benchmark_objective()], objective_filters,
            name_type="objective"
        )

    def get_solvers(self):
        "List all available solver classes for the benchmark."
        return self._list_benchmark_classes(BaseSolver)

    def get_solver_names(self):
        "List all available solver names for the benchmark."
        return [s.name for s in self.get_solvers()]

    def check_solver_patterns(self, solver_patterns, class_only=False,
                              tags=None):
        "Check that the patterns are valid and return selected configurations."
        all_solvers = self.get_solvers()
        solvers = self._select_classes(
            all_solvers, solver_patterns, "Solver", 'solver'
        )
        tagged_solvers = _filter_classes_by_tags(
            all_solvers, tags, name_type='solver'
        )
        solvers = [
            (solver, parameters) for solver, parameters in solvers
            if solver in tagged_solvers
        ]
        has_tag_filters = bool(tags)
        if has_tag_filters and not solvers:
            raise click.BadParameter(
                "No solver matches both the name and tag filters."
            )
        if class_only:
            return {solver for solver, _ in solvers}
        return solvers

    def get_datasets(self):
        "List all available dataset classes for the benchmark."
        return self._list_benchmark_classes(BaseDataset)

    def get_dataset_names(self):
        "List all available dataset names for the benchmark."
        return [d.name for d in self.get_datasets()]

    def get_test_dataset(self, name=None, solver_class=None):
        """Return the benchmark test dataset, or the one linked to the solver.

        Parameters
        ----------
        name : str or None
            Explicit dataset name to for direct override.
        solver_class : Solver or None
            Solver context, used to retrieve test_dataset['name'] when
            the dataset is not given explicitly.
        """
        if name is None:
            name = self.get_test_dataset_names(solver_class=solver_class)[0]

        datasets = self.get_datasets()
        test_datasets = [
            d for d in datasets if sanitize(d.name) == sanitize(name)
        ]
        if len(test_datasets) == 0 and len(datasets) == 1:
            test_datasets = datasets

        assert len(test_datasets) == 1, (
            "All benchmarks should have one test_dataset. The default is a "
            "simulated dataset, but the name can be tweaked by setting "
            "`Objective.test_config['dataset']['name']` (or the legacy "
            "`Objective.test_dataset_name`) or per-solver via "
            "`Solver.test_config['dataset']['name']`. The dataset should "
            f"have `name='{name}' in the current benchmark. "
            f"Found possible datasets {test_datasets}."
        )
        test_class = test_datasets[0]
        if not test_class.is_installed():
            import pytest
            pytest.skip(f"Test dataset {name!r} is not installed")
        return test_class

    def get_test_dataset_names(self, solver_class=None):
        """Resolve the list of test dataset names for the given context.

        Names come from (in increasing priority):

          1. ``Objective.test_dataset_name`` (legacy default).
          2. ``Objective.test_config['dataset']['name']`` (str or list).
          3. ``Solver.test_config['dataset']['name']`` (str or list) when
             ``solver_class`` is provided.

        Returns
        -------
        list[str]
            One or more dataset names to exercise for this test context.
        """
        objective = self.get_benchmark_objective()
        names = [objective.test_dataset_name]

        for component in (objective, solver_class):
            if component is None:
                continue
            ds_cfg = (component.test_config or {}).get('dataset', {})
            name = ds_cfg.get('name')
            if name is None:
                continue
            names = [name] if isinstance(name, str) else list(name)
        if names == [None]:
            datasets = self.get_dataset_names()
            names = datasets if len(datasets) == 1 else ['simulated']
        return names

    def check_dataset_patterns(self, dataset_patterns, class_only=False,
                               tags=None):
        "Check that the patterns are valid and return selected configurations."
        all_datasets = self.get_datasets()
        datasets = self._select_classes(
            all_datasets, dataset_patterns, "Dataset", 'dataset'
        )
        tagged_datasets = _filter_classes_by_tags(
            all_datasets, tags, name_type='dataset'
        )
        datasets = [
            (dataset, parameters) for dataset, parameters in datasets
            if dataset in tagged_datasets
        ]
        has_tag_filters = bool(tags)
        if has_tag_filters and not datasets:
            raise click.BadParameter(
                "No dataset matches both the name and tag filters."
            )
        if class_only:
            return {dataset for dataset, _ in datasets}
        return datasets

    def _select_classes(self, all_classes, patterns, class_name, name_type,
                        class_only=False):
        """Resolve solver/dataset selectors into concrete classes.

        A selector pointing to a ``.py`` file (optionally with a
        ``file.py[param=value]`` bracket) loads the class directly from that
        file, even outside the benchmark's ``solvers/`` / ``datasets/``
        folders, and selects it by identity. Its own ``name`` is kept, so it
        never collides with a benchmark class of the same name. Other selectors
        match by name against the benchmark's classes as usual.
        """
        if patterns is not None and not isinstance(patterns, (list, tuple)):
            patterns = [patterns]
        patterns = list(patterns) if patterns else []
        file_patterns = [p for p in patterns if is_file_selector(p)]

        if not file_patterns:
            return _check_patterns(
                all_classes, patterns, name_type=name_type,
                class_only=class_only
            )

        matched = []
        for pattern in file_patterns:
            filename, args, kwargs = _extract_options(pattern)
            path = Path(filename)
            if not path.is_file():
                raise click.BadParameter(f"Could not find file: {path}")
            cls = _load_class_from_module(self.benchmark_dir, path, class_name)
            matched.append(
                (cls, ([], {})) if isinstance(cls, FailedImport)
                else (cls, (args, kwargs))
            )
        selected = _select_params(matched, name_type, class_only)

        name_patterns = [p for p in patterns if not is_file_selector(p)]
        if name_patterns:
            named = _check_patterns(
                all_classes, name_patterns, name_type=name_type,
                class_only=class_only
            )
            selected = (selected | named) if class_only else selected + named
        return selected

    def _get_plots_classes(self):
        "List all available custom plot classes for the benchmark"
        from .plotting.base import BasePlot
        from .plotting.default_plots import (
            ObjectiveCurvePlot,
            BarChart,
            BoxPlot,
            TablePlot
        )
        default_plots = [
            ObjectiveCurvePlot,
            BarChart,
            BoxPlot,
            TablePlot
        ]
        custom_plots = self._list_benchmark_classes(BasePlot)
        return default_plots + custom_plots

    def get_plots(self):
        return [
            plot.get_instance()
            for plot in self._get_plots_classes()
        ]

    def get_plot_names(self):
        "List all custom plot names available"
        return [
            plot._get_name() for plot in self._get_plots_classes()
        ]

    def check_plots(self):
        "Check if the available custom plots have valid definitions"
        for plot in self.get_plots():
            plot._check()

    def get_plot_data(self, df, kinds, skip_failed=False):
        """Get the data to plot for the benchmark.

        With ``skip_failed``, a plot that fails to load, check or compute is
        left out of the data with a warning, instead of raising.
        """
        from .plotting.short_labels import shorten_names

        # Short names for the whole report, full ones in `*_full_name`.
        df = shorten_names(df)

        all_data = {}
        all_options = {}
        for plot_cls in self._get_plots_classes():
            plot_name = plot_cls._get_name()
            try:
                plot = plot_cls.get_instance()
                plot._check()
                if plot_name in kinds:
                    all_data[plot_name], all_options[plot_name] = (
                        plot._get_all_plots(df)
                    )
            except Exception as e:
                if not skip_failed:
                    raise
                warnings.warn(f"Skipping plot '{plot_name}' of {self.name}: "
                              f"{type(e).__name__}: {e}")
        return all_data, all_options

    def _list_benchmark_classes(self, base_class):
        """Load all classes with the same name from a benchmark's subpackage.

        Parameters
        ----------
        base_class : class
            Base class for the classes to load.

        Returns
        -------
        classes : List of class
            A list with all the classes with base_class in the given subpkg of
            the benchmark.
        """

        classes = []
        # List all available module in benchmark.subpkg
        class_name = base_class.__name__.replace('Base', '')
        package = self.benchmark_dir / f'{class_name.lower()}s'
        submodule_files = package.glob('[!.]*.py')
        for module_filename in submodule_files:
            if module_filename.name.startswith("template_"):
                # skip template solvers and datasets
                continue
            # Get the class
            cls = _load_class_from_module(
                self.benchmark_dir, module_filename, class_name,
            )
            if (not issubclass(cls, base_class) and
                    cls.__name__ != "FailedImport"):
                warnings.warn(colorify(
                    f"class {cls.__name__} in {module_filename} is not a "
                    f"subclass from base class benchopt."
                    f"{base_class.__name__}", YELLOW
                ))
            classes.append(cls)

        classes.sort(key=lambda c: c.name.lower())
        return classes

    #####################################################
    # Access to output files for the benchmark
    #####################################################

    def get_output_folder(self):
        """Get the folder to store the output of the benchmark.

        If it does not exists, create it.
        """
        output_dir = self.benchmark_dir / "outputs"
        output_dir.mkdir(exist_ok=True)
        return output_dir

    def get_slurm_folder(self):
        """Get the folder to store the output of the slurm executor."""
        slurm_dir = self.benchmark_dir / SLURM_JOB_NAME
        return slurm_dir

    def get_result_files(self, filenames=None):
        """Get result files from the benchmark.

        Parameters
        ----------
        filenames : list[str] | str | None
            Select a specific file from the benchmark. If None, this will
            select the most recent result file in the benchmark output folder.
            If 'all', will select all files in the output folder.

        Returns
        -------
        result_files : list[Path]
            List of result files matching the given names.
        """
        # List all result files
        output_folder = self.get_output_folder()
        all_result_files = list(
            output_folder.glob("*.parquet")
        ) + list(output_folder.glob("*.csv"))
        all_result_files = sorted(
            all_result_files, key=lambda t: t.stat().st_mtime
        )
        if len(all_result_files) == 0:
            raise RuntimeError(
                "Could not find any Parquet nor "
                f"CSV result files in {output_folder}."
            )
        if filenames == "all":
            return all_result_files
        if filenames is None:
            return all_result_files[-1:]

        # Now select specific files based on the given name.
        if isinstance(filenames, str):
            filenames = [filenames]

        result_files = []
        for filename in filenames:
            filename = Path(filename)
            result_filename = filename.with_suffix('.parquet')

            if not result_filename.exists():
                result_filename = filename.with_suffix('.csv')

            if not result_filename.exists():
                if Path(filename).exists():
                    result_filename = Path(filename)
                else:
                    all_result_files = '\n- '.join([
                        str(s) for s in all_result_files
                    ])
                    raise FileNotFoundError(
                        f"Could not find result file {filename}. Available "
                        f"result files are:\n- {all_result_files}"
                    )
            else:
                result_files.append(result_filename)

        return result_files

    #####################################################
    # Caching mechanism
    #####################################################

    @property
    def mem(self):
        from joblib import Memory
        if not hasattr(self, '_mem'):
            self._mem = Memory(location=self.get_cache_location(), verbose=0)
        return self._mem

    def get_cache_location(self):
        "Get the location for the cache of the benchmark."
        if self.no_cache:
            return None
        benchopt_cache_dir = get_setting("cache")
        if benchopt_cache_dir is None:
            return self.benchmark_dir / CACHE_DIR

        return Path(benchopt_cache_dir) / self.name

    def cache(self, func, force=False, ignore=None):
        """Create a cached function for the given function.

        A special behavior is enforced for the 'force' kwargs. If it is present
        and True, the function will always be recomputed. The returned function
        exposes `check_call_in_cache` to test for a cache hit without running.
        """
        if self.no_cache:
            # Wrap `func` to expose a cache lookup without mutating the
            # shared module-level `func`.
            def _func_no_cache(**kwargs):
                return func(**kwargs)

            _func_no_cache.check_call_in_cache = lambda **kwargs: False
            return _func_no_cache

        # Create a cached version of `func` and handle cases where we force
        # the run.
        func_cached = self.mem.cache(func, ignore=ignore)
        if force:
            def _func_cached(**kwargs):
                return func_cached.call(**kwargs)[0]
        else:
            def _func_cached(**kwargs):
                if kwargs.get('force', False):
                    return func_cached.call(**kwargs)[0]
                return func_cached(**kwargs)

        # Expose the cache lookup to collect and avoid unneeded dispatch.
        _func_cached.check_call_in_cache = func_cached.check_call_in_cache
        return _func_cached

    #####################################################
    # Configuration and settings for the benchmark
    #####################################################

    def get_config_file(self):
        "Get the location for the config file of the benchmark."
        yml_path = self.benchmark_dir / "config.yml"
        return yml_path

    def get_setting(self, setting_name, default_config=None):
        "Retrieve the setting value from benchmark config."

        # Get the config file and read it
        config_file = self.get_config_file()
        return get_setting(
            name=setting_name, config_file=config_file,
            benchmark_name=self.name, default_config=default_config
        )

    def get_plot_config(self, default_config=None):
        params = ["plots", "hidden_plots", "plot_configs", "html_template"]
        config = {}
        for param in params:
            options = self.get_setting(param, default_config=default_config)
            if options is not None:
                config[param] = options
        return config if config else {}

    def get_test_config_file(self):
        """Get the location for the test config file for the benchmark.

        This file will be used to check if a test should be xfailed/skipped on
        specific solvers and platforms when we have installation or running
        issues. Returns None if this file does not exists.
        """
        test_config_file = self.benchmark_dir / 'test_config.py'
        if not test_config_file.exists():
            return None
        return test_config_file

    #####################################################
    # Install and run helpers
    #####################################################

    def install_all_requirements(self, include_solvers, include_datasets,
                                 minimal=False, env_name=None,
                                 force=False, quiet=False, download=False,
                                 prepare=False, gpu=False,
                                 env_need_confirm=True):
        """Install all classes that are required for the run.

        Parameters
        ----------
        include_solvers : list of BaseSolver
            patterns to select solvers to install.
        include_datasets : list of BaseDataset
            patterns to select datasets to install.
        minimal : bool (default: False)
            only install requirements for the objective function.
        env_name : str or None (default: None)
            Name of the conda env where the class should be installed. If
            None, tries to install it in the current environment.
        force : bool (default: False)
            If set to True, forces reinstallation when using conda.
        quiet : bool (default: False)
            If True, silences the output of install commands.
        download : bool (default: False)
            Deprecated. Use *prepare* instead.
        prepare : bool (default: False)
            If True, call ``Dataset.prepare()`` for all datasets after
            installing requirements.
        gpu : bool (default: False)
            If True and the requirements of a class are a dict, install
            requirements["gpu"] instead of requirements["cpu"].
        env_need_confirm : bool (default: False)
            If not False, this should be the name of the current conda env,
            and it will asks for user confirmation before installing packages.
        """
        if download:
            warnings.warn(
                "The --download flag is deprecated. Use --prepare with "
                "'benchopt install' or use 'benchopt prepare'.",
                DeprecationWarning,
                stacklevel=2,
            )
            prepare = True

        # Collect all classes matching one of the patterns
        print("Collecting packages:")
        exit_code = 0

        check_installs, missings = [], []
        objective = self.get_benchmark_objective()
        conda_reqs, shell_install_scripts, post_install_hooks, missing_deps = (
            objective.collect(env_name=env_name, force=force)
        )
        if missing_deps:
            raise AttributeError(
                "Could not find dependencies in objective.py while it is not "
                f"importable.\n\n{MISSING_DEPS_MSG}"
            )

        if len(shell_install_scripts) > 0 or len(conda_reqs) > 0:
            check_installs += [objective]
        to_install = itertools.chain(
            set(cls for cls, _ in include_datasets), include_solvers
        )

        if not minimal:
            for klass in to_install:
                reqs, scripts, hooks, missing = (
                    klass.collect(env_name=env_name, force=force, gpu=gpu)
                )
                # If a class is not importable but has no requirements,
                # it might be because the requirements are specified
                # as global ones in the Objective. We keep track of them
                # to check and raise a comprehensive error after the install
                # if it is still not importable.
                if missing is not None:
                    missings.append(missing)

                conda_reqs += reqs
                shell_install_scripts += scripts
                post_install_hooks += hooks
                if len(scripts) > 0 or len(reqs) > 0:
                    check_installs += [klass]
        print(colorify(' done', GREEN))

        # Install the collected requirements
        list_install = '\n'.join([
            f"- {klass.name}" for klass in check_installs
        ])
        if len(list_install) == 0:
            exit_code = self.check_missing(missings)
            print("No new requirements installed")
            if prepare:
                exit_code = max(
                    exit_code,
                    self.prepare_all_data(include_datasets, force=force)
                )
            return exit_code

        # ask for user confirmation to install in current conda env
        # Only ask for confirmation if we are trying to install something.
        if env_name is None and env_need_confirm:
            click.confirm(
                f"Install in the current env '{env_need_confirm}'?",
                abort=True
            )

        print(f"Installing required packages for:\n{list_install}\n...",
              end='', flush=True)
        install_in_conda_env(
            *list(set(conda_reqs)), env_name=env_name, quiet=quiet
        )
        for install_script in shell_install_scripts:
            shell_install_in_conda_env(
                install_script, env_name=env_name, quiet=quiet
            )
        for hooks in post_install_hooks:
            hooks(env_name=env_name)
        print(colorify(' done', GREEN))

        # Check install for all classes that needed extra requirements
        print('- Checking installed packages...', end='', flush=True)
        not_installed = set()
        for klass in set(check_installs + missings):
            cls_success = klass.is_installed(
                env_name=env_name, reload=True
            )
            if cls_success and klass in missings:
                # This class only depends on global requirements
                missings.remove(klass)
            elif not cls_success:
                not_installed.add(klass.name)

        exit_code = self.check_missing(missings)

        # If one failed, raise a warning to explain how to see the install
        # errors.
        if len(not_installed) == 0:
            print(colorify(' done', GREEN))
        else:
            warnings.warn(
                "Some solvers were not successfully installed, and will thus "
                "be ignored. Use 'export BENCHOPT_RAISE_INSTALL_ERROR=true' to"
                " stop at any installation failure and print the traceback.",
                UserWarning
            )
            print(colorify(f" done (missing deps: {not_installed})", YELLOW))

        if prepare:
            exit_code = max(
                exit_code,
                self.prepare_all_data(include_datasets, force=force)
            )
        return exit_code

    def create_test_env(self, env_name, recreate=False):
        from .utils.conda_env_cmd import create_conda_env
        create_conda_env(
            env_name, benchmark=self, recreate=recreate, pytest=True
        )

        # Don't import modules when parsing dependencies for another env.
        from .utils.dynamic_modules import skip_import_ctx
        with skip_import_ctx(env_name is not None):
            # Install the objective + required test datasets.
            test_dataset_names = set(self.get_test_dataset_names())
            for solver_class in self.get_solvers():
                test_dataset_names.update(
                    self.get_test_dataset_names(solver_class=solver_class)
                )
            try:
                test_datasets = self.check_dataset_patterns(
                    sorted(test_dataset_names)
                )
            except click.BadParameter as e:
                # If a test dataset name is invalid,
                # raise a comprehensible error
                raise ValueError(f"Bad test dataset names: {e.args[0]}")

        self.install_all_requirements(
            include_solvers=[],
            include_datasets=test_datasets,
            env_name=env_name,
            env_need_confirm=False,
        )

    def download_all_data(self, datasets, env_name, quiet):
        if len(datasets) == 0:
            return 0
        cmd = f"python -m benchopt check-data {self.benchmark_dir} -d "
        cmd += " -d ".join(d.name for d in datasets)
        return _run_shell_in_conda_env(
            cmd, env_name=env_name, raise_on_error=True, capture_stdout=False
        )

    def prepare_all_data(self, datasets, force=False, parallel_config=None):
        """Prepare all specified datasets using their ``prepare()`` method.

        For each dataset class, parameterizations that only differ on
        ``prepare_cache_ignore`` parameters are collapsed into a single
        preparation job. Results are cached via the benchmark cache so that
        repeated calls are no-ops unless *force* is True.

        If a dataset does not override ``prepare()``, this falls back to
        calling ``get_data()`` for backward compatibility.

        Parameters
        ----------
        datasets : list of BaseDataset subclasses
            Dataset classes to prepare.
        force : bool, default False
            If True, bypass the cache and re-run preparation unconditionally.
        parallel_config : dict or None
            Backend configuration as produced by
            ``check_parallel_config(parallel_config_file, n_jobs)``.
            If None, preparation runs sequentially.

        Returns
        -------
        exit_code : int
            0 if all preparations succeeded, 1 if any failed.
        """
        if len(datasets) == 0:
            return 0

        all_datasets = list(_list_parametrized_classes(
            *datasets, prepare=True
        ))

        # The parallel config is copied, as `parallel_run` pops its run keys.
        base_ctx = RunContext(
            parallel_config=dict(parallel_config or {}), base_seed=self.seed
        )

        # Handle not-installed datasets sequentially before parallelising
        n_total = len(all_datasets)
        to_prepare = []
        for dataset, is_install in all_datasets:
            if not is_install:
                print(f"Dataset {dataset} is not installed, "
                      "skipping preparation.")
                n_total -= 1
            else:
                # Only the dataset is chosen when preparing it.
                run_context = base_ctx.for_run(
                    objective=None, dataset=dataset, solver=None,
                    repetition=None,
                )
                to_prepare.append(dict(
                    benchmark=self,
                    dataset=dataset,
                    run_context=run_context,
                    force=force
                ))

        if not to_prepare:
            print("Summary: 0/0 datasets ready.")
            return 0

        results = parallel_run(
            self, _prepare_one,
            run_kwargs_generator=to_prepare,
            config=parallel_config,
        )

        n_failed = sum(1 for _, err, _ in results if err is not None)
        if n_failed:
            print(
                f"Summary: {n_total - n_failed}/{n_total} datasets ready, "
                f"{n_failed} failed."
            )
            return 1
        print(f"Summary: {n_total}/{n_total} datasets ready.")
        return 0

    def check_missing(self, missings):
        # Check that classes not importable, with no requirements, only depends
        # on global requirements specified in Objective.requirements.
        # Otherwise, we raise a comprehensible error.
        if len(missings) == 0:
            return 0

        # Format the list of classes missing requirements.
        cls_types = {'Solver': [], 'Dataset': []}
        for klass in missings:
            cls_type = klass._base_class_name
            try:
                # Check for invalid install_cmd
                klass.install_cmd_
                # Check for invalid requirements
                if klass.requirements is None:
                    reason = "no requirements"
                else:
                    reason = "incomplete requirements"
            except AttributeError as e:
                if "install_cmd" in str(e):
                    reason = "invalid install_cmd"
                else:
                    reason = "invalid requirements"
            cls_types[cls_type].append(f"{klass.name} ({reason})")
        cls_types = {
            k: f'{cls_type}\n' + '\n'.join([f'- {c}' for c in v])
            for k, v in cls_types.items() if len(v) > 0
        }
        missing_cls = '\n'.join(cls_types.values())

        print(
            f"Could not find dependencies for the following classes while "
            f"they are not importable:\n{missing_cls}\n\n{MISSING_DEPS_MSG}"
        )
        return 1


def _list_parametrized_classes(*classes, check_installed=True, prepare=False):
    """Generator with class instances for all selected parameters."""
    for klass, params in classes:
        if (check_installed and not klass.is_installed(
                raise_on_not_installed=RAISE_INSTALL_ERROR
        )):
            yield klass.name, False
            continue

        # Quick check to avoid doing the product when ignoring all parameters.
        ignore = (
            getattr(klass, 'prepare_cache_ignore', None) if prepare else None
        )
        if ignore == "all":
            yield klass.get_instance(), True
        else:

            for params in _get_used_parameters(klass, params, ignore=ignore):
                yield klass.get_instance(**params), True
