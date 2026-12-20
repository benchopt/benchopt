import os
import sys
import stat
import warnings
from pathlib import Path
from collections.abc import Iterable

import yaml

BOOLEAN_STATES = {
    '1': True, 'yes': True, 'true': True, 'on': True,
    '0': False, 'no': False, 'false': False, 'off': False
}
CONFIG_FILE_NAME = 'benchopt.yml'

# Global config file should be only accessible to current user as it stores
# sensitive information such as the Github token.
GLOBAL_CONFIG_FILE_MODE = stat.S_IFREG | stat.S_IRUSR | stat.S_IWUSR

DEFAULT_SHELL = (
    'cmd /c' if sys.platform == 'win32' else 'bash --norc --noprofile'
)

DEFAULT_GLOBAL_CONFIG = {
    'debug': False,
    'raise_install_error': False,
    'raise_on_error': False,
    'github_token': None,
    'hf_token': None,
    'conda_cmd': 'conda',
    'shell': (
        os.environ.get('SHELL', DEFAULT_SHELL)
        if sys.platform != 'win32' else DEFAULT_SHELL
    ),
    'cache': None,
    'default_timeout': 100,
    'warn_nonunique_files': True,
}
"""
These are the config options available globally for benchopt, that can be set
in the global config file. These options change benchopt's behavior, in
particular for logging, warnings and errors. The available options are:

* ``debug``, **bool**: If set to true, enable debug logs.
* ``raise_install_error``, *boolean*: If set to true, raise error when
  install fails.
* ``raise_on_error``, *boolean*: If set to true, re-raise the first error
  raised by a solver/dataset/objective instead of catching it and continuing.
  The run aborts with the traceback and a non-zero exit code. Unlike
  ``debug``, this does not enable any extra logging, which is useful to make a
  run fail fast (e.g. in CI or a competition worker) without polluting the
  logs.
* ``github_token``, *str*: token to publish results on ``benchopt/results``
  via github.
* ``hf_token``, *str*: token to publish results on Hugging Face.
* ``conda_cmd``, *str*: can be used to give the path to ``conda`` if it is
  not directly installed on ``$PATH``. This can also be used to use ``mamba``
  to install benchmarks instead of conda. See :ref:`config_mamba`.
* ``shell``, *str*: can be used to specify the shell to use. On POSIX systems
  it defaults to the ``SHELL`` env var if it exists and
  ``'bash --norc --noprofile'`` otherwise. On Windows it defaults to
  ``'cmd /c'``. The ``SHELL`` env var is ignored as it is an less reliable
  default (running conda with it often fails).
* ``cache``, *str*: can be used to specify where the cache for the benchmarks
  should be stored. By default, the cache files are stored in the benchmark
  directory, under the folder __cache__. Setting this configuration would
  results in having the cache for benchmark `B1` stored in `${cache}/B1/`.
* ``default_timeout``, *int*: default timeout in seconds for the benchmark
  runs. Default is 100 seconds.
* ``warn_nonunique_files``, *bool*: If set to True, raise a warning when a
  results file is about to be overwritten because a file with the same name
  already exists. Mostly useful to deactivate this warning in tests.
"""

DEFAULT_BENCHMARK_CONFIG = {
    "plots": None,
    "hidden_plots": None,
    "plot_configs": {},
    "html_template": None,
    "data_home": None,
    "data_paths": {},
    "hf_repo": None,
    "reference_results": None,
}
"""
These are the config options available for each benchmark, that can be set in
the benchmark's ``config.yml`` file or in the global config file under the
benchmark's name. These options change the behavior of benchopt for one
benchmark. It can be used to configure the visualization or the data directory.
The available options are:

* ``plots``, *list*: Select the plots to display for the benchmark. Should be
  valid plot kinds. By default, all plots are shown, except the objective
  curve and the bar chart when every method is run once. The list can simply
  be one item by line, with each item indented, as:

  .. code-block:: yaml

    plots:
    - objective_curve
    - bar_chart

* ``hidden_plots``, *list*: Plot kinds to hide from the results, e.g. to drop
  some of the default plots while keeping all the others. It is ignored when
  plot kinds are explicitly selected with ``--kind`` in ``benchopt plot``.

  .. code-block:: yaml

    hidden_plots:
    - boxplot
    - table

.. _plot_configs:

* ``plot_configs``, *dict*: list of saved views that can be easily display for
  the plot. Each view corresponds to a name, with specified values to select
  one options for the plots. Common options for all plot kinds include:

    ``plot_kind``, ``style``.

  Views of ``scatter`` plots also set ``groups``, the groups of curves of
  the ``Customize plot`` panel, by priority. Each group has ``terms``, a list
  of tags, curve labels or parts of labels, or ``all``, and can set
  ``visible``, ``labelled``, ``dimmed``, ``color``, ``marker``, ``dash`` and
  ``width`` for its curves. Each value of a curve comes from the first group
  it is in that sets it. The legend hides curves with one group of their
  labels.

  The ``style`` option is a dict with the options of the ``Customize plot``
  panel of the HTML page that differ from the default style of the plot, set
  by its ``style`` metadata, among:

    ``scale`` (``linear``, ``semilog-y``, ``semilog-x``, ``loglog``, or
    ``log`` for bar charts and boxplots), ``ratio`` (width over height of the
    figure), ``font_family`` (``DejaVu Sans``, ``sans-serif``, ``serif`` or
    ``monospace``), ``title``, ``title_text``, ``title_size``, ``xlabel``,
    ``ylabel``, ``label_size``, ``tick_size``, ``grid``, ``grid_style``
    (``dot``, ``dash`` or ``solid``), ``frame``, and for scatter plots
    ``lines``, ``line_width``, ``markers``, ``marker_size``, ``max_markers``
    (at most this many markers per curve, ``0`` for all), ``quantiles``,
    for bar charts ``bar_width``, ``points``, and for boxplots ``box_width``,
    ``whiskers``, ``outliers``.

  Views of older versions of benchopt, with the ``scale``,
  ``with_quantiles``, ``hidden_curves``, ``suboptimal_curve`` or
  ``relative_curve`` options, are accepted when plotting, with a warning giving
  the updated view to put in the config file. The result files store the
  updated views.

  Other options are specific to the plot kind and defined as the options in
  the plot definition, prefixed with the plot kind. Typically, when the plot
  kind ``my-kind`` includes an option ``dataset``, the view should specify it
  ``my-view_dataset: my_dataset``.

  Values that are not specified by the view are left as is when setting the
  view in the interface. An example of views is:

  .. code-block:: yaml

    plot_configs:
      linear_objective:
          plot_kind: objective_curve
          style:
              scale: linear
      view2:
          plot_kind: boxplot
          boxplot_objective_column: objective_score_train
          style:
              scale: log
      paper:
          plot_kind: objective_curve
          style:
              font_family: serif
              line_width: 3
              markers: false

  These views can be easily created from the interactive HTML page, by hitting
  the ``Save as view`` button in the plot controls and downloading eiher the
  new HTML file to save them or the config file in the benchmark's repo,
  so that these saved views are embeded in the next plot results automatically.

* ``html_template``, *str*: Path, relative to the benchmark folder, of a Mako
  template rendering the HTML result page instead of the default one. See
  :ref:`custom_html_page`. ``benchopt plot --html-template`` takes precedence.

``benchopt plot`` stores the options ``plots``, ``hidden_plots``,
``plot_configs`` and ``html_template`` in the metadata of the result file, so
that the result website renders the published results with them.

* ``data_home``, *str*: Allows users to define a home path where the function
  ``get_data_path()`` search data files defined in ``data_paths``.
  If no paths are provided, the default path used is ``your_benchmark/data``

* ``data_paths``, *dict*: Allows users to store some data files in custom
  locations. If you are writing your own benchmark, you can use this
  options to allow users to use custom location for data files.
  Otherwise, please refer to the benchmark's documentation you
  use to know if you can use this option and which paths you must define.

  For example, if the benchmark asks you to define a data path,
  you can proceed as follows in the benchmark's ``config.yaml`` file:

  .. code-block:: yaml

    data_home: path/to/data/home

    data_paths:
        my_data: path/to/my/file.npz

  In your benchmark's datasets, you can use the ``get_data_path()``
  to retrieve the paths:

  .. code-block:: python

    from benchopt.config import get_data_path

    path = get_data_path('my_data')

    # The "path" variable now contains "path/to/data/home/path/to/my/file.npz"

  If no paths are provided, the default path used is ``{data_home}/my_data``.
  Note that the ``data_home`` can be set to a custom path, or default to
  ``your_benchmark/data``.

* ``hf_repo``, *str*: Hugging Face dataset repo id, e.g.
  'my-org/benchopt-results', used to publish results files on Hugging Face
  using ``benchopt publish --hub huggingface``. If not specified, users can
  still publish on HF using the ``--repo`` option but this allows to set a
  default repo for the benchmark.

* ``reference_results``, *str*: Path to a result file (``.parquet`` or
  ``.csv``), relative to the benchmark folder or absolute, whose results are
  reused by ``benchopt run`` instead of running the same runs again. This
  allows sharing the results of the existing solvers, so that only the new
  ones need to run. A run is reused when its dataset, objective, solver and
  repetition match, and when the files defining them and the
  ``benchmark_utils`` folder are unchanged, as checked with the
  ``file_hash_{dataset,objective,solver}`` and ``benchmark-utils-hash`` columns
  of the result file. Runs in the local cache, or forced with ``-f``, are not
  taken from this file. A warning is raised if the results were computed on
  another processor, as their timings may not be comparable. Set the
  environment variable ``BENCHOPT_REFERENCE_RESULTS=""`` to ignore the file.
"""


def get_global_config_file():
    "Return the global config file."

    config_file = os.environ.get('BENCHOPT_CONFIG', None)
    if config_file is not None:
        config_file = Path(config_file)
        assert config_file.exists(), (
            f"BENCHOPT_CONFIG is set but file {config_file} does not exists.\n"
            f"It can be created with `touch {config_file.resolve()}`."
        )
    else:

        config_file = Path('.') / CONFIG_FILE_NAME
        if not config_file.exists():
            config_file = Path.home() / '.config' / CONFIG_FILE_NAME

    # check that the global config file is only accessible to current user as
    # it stores critical information such as the github token.
    # On Windows, chmod does not support Unix permission bits, so skip.
    if (sys.platform != 'win32' and config_file.exists()
            and config_file.stat().st_mode != GLOBAL_CONFIG_FILE_MODE):
        mode = oct(config_file.stat().st_mode)[5:]
        expected_mode = oct(GLOBAL_CONFIG_FILE_MODE)[5:]
        warnings.warn(
            f"BenchOpt config file {config_file} is with mode {mode}.\n"
            "As it stores sensitive information such as the github token,\n"
            f"it is advised to use mode {expected_mode} (user rw only)."
        )

    return config_file


# Internal state to run each config validation only once. Kept out of
# DEFAULT_GLOBAL_CONFIG so it does not leak into the option list of warnings or
# into the documented settings.
_CONFIG_CHECK_STATE = {"global": False, "bench": False}


def _check_bench_config(config, config_file_id):
    """Check the config of a benchmark."""
    for k in config:
        if k not in DEFAULT_BENCHMARK_CONFIG:
            warnings.warn(
                f"{k} is set in {config_file_id} but is not a valid config "
                "option for benchopt's benchmark. Valid options are:\n-"
                + "\n-".join(DEFAULT_BENCHMARK_CONFIG)
            )


def _check_settings(config_file=None, benchmark_name=None):
    """Check a config, either global or for one benchmark."""
    if config_file is None:
        # only check the global config once
        if _CONFIG_CHECK_STATE["global"]:
            return

        global_config_file = get_global_config_file()

        # Load the config from the yaml file if the file exists.
        if global_config_file.exists():
            with open(global_config_file, "r") as f:
                config = yaml.safe_load(f) or {}
            for key in config:
                if key not in DEFAULT_GLOBAL_CONFIG:
                    bench_config = config[key]
                    if isinstance(bench_config, dict):
                        # If this is a dict, check for benchmark config
                        _check_bench_config(
                            bench_config, f"{global_config_file}[{key}]"
                        )
                    else:
                        # otherwise, warn for unknown config option
                        warnings.warn(
                            f"{key} is set in {global_config_file} but is not "
                            "a valid option for benchopt. Options are:\n-"
                            + "\n-".join(DEFAULT_GLOBAL_CONFIG)
                        )

        # Check for option set with environment variables.
        # Env var can be set for both global and benchmark configs.
        for var in os.environ:
            if var.startswith("BENCHOPT_"):
                key = var.replace("BENCHOPT_", "").lower()
                if (key not in DEFAULT_GLOBAL_CONFIG
                        and key not in DEFAULT_BENCHMARK_CONFIG
                        and key != "config"):
                    options = "\n-".join(
                        [*DEFAULT_GLOBAL_CONFIG, *DEFAULT_BENCHMARK_CONFIG]
                    )
                    warnings.warn(
                        f"{var} is set as an environment variable but is not "
                        f"a valid config option for benchopt. Options are:\n-"
                        f"{options}"
                    )

        _CONFIG_CHECK_STATE["global"] = True
        return

    if _CONFIG_CHECK_STATE["bench"]:
        return
    if config_file.exists():
        with open(config_file, "r") as f:
            config = yaml.safe_load(f) or {}
        _check_bench_config(config, config_file)


def set_setting(name, value, config_file=None, benchmark_name=None):

    _check_settings(config_file, benchmark_name)

    if config_file is None:
        config_file = get_global_config_file()

    # Get default value
    default_config = DEFAULT_BENCHMARK_CONFIG
    if benchmark_name is None:
        default_config = DEFAULT_GLOBAL_CONFIG

    if name not in default_config:
        print(
            f'ERROR: {name} is not a setting for {benchmark_name}. Possible '
            'settings are:\n  - ' + '\n  - '.join(default_config)
        )
        raise SystemExit(1)
    default_value = default_config[name]

    # Load the config from the yaml file if the file exists.
    config = {}
    if config_file.exists():
        with open(config_file, "r") as f:
            config = yaml.safe_load(f) or {}

    if benchmark_name is not None:
        if benchmark_name not in config:
            config[benchmark_name] = {}
        config[benchmark_name][name] = reverse_parse(default_value, value)
    else:
        config[name] = reverse_parse(default_value, value)

    # Create config file with the correct permission.
    if not config_file.exists():
        config_file.touch(mode=GLOBAL_CONFIG_FILE_MODE)

    with config_file.open('w') as f:
        yaml.safe_dump(config, f)


def get_setting(name, config_file=None, benchmark_name=None,
                default_config=None):
    """Get setting in order:
        1. env var
        2. config file
        3. default value

    Parameters
    ----------
    name : str
        Name of the config parameter to retrieve.
    config_file : str | Path
        Path to a config file from which the setting can be retrieved. When
        it is not provided, default to the global benchopt config file.
    benchmark_name : str
        Name of the benchmark for which the setting are retrieved.
    default_config : dict
        Extra default values, typically used to pass configs saved in the
        results parquet files.
    """
    # check that the settings are correctly set
    _check_settings(config_file, benchmark_name)

    if config_file is None:
        config_file = get_global_config_file()

    # Get default value
    default_config_ = DEFAULT_BENCHMARK_CONFIG
    if benchmark_name is None:
        default_config_ = DEFAULT_GLOBAL_CONFIG
    assert name in default_config_, (
        f"Unknown config key {name}. Valid key are {list(default_config_)}"
    )
    default_config = {} if default_config is None else default_config
    default_value = default_config.get(name, default_config_[name])

    # Load the config from the yaml file if the file exists.
    config = {}
    if config_file.exists():
        with open(config_file, "r") as f:
            config = yaml.safe_load(f) or {}

    # Get value from config file or keep the default value.
    if benchmark_name in config:
        value = config[benchmark_name].get(name, default_value)
    else:
        value = config.get(name, default_value)

    # Get the value for the environment variable or keep the value from config
    # file or default.
    env_var_name = f"BENCHOPT_{name.upper()}"
    value = os.environ.get(env_var_name, value)

    # Parse the value to the correct type
    value = parse_value(value, default_value)

    return value


def get_data_path(key: str = None):
    """
    Parameters
    ----------
    key (str): The key to look for in the configuration file.

    Returns
    -------
    If the key exists in config, it returns the path associated to the key.
    If the key does not exist, it returns the path ended by the key name.
    """
    from .benchmark import get_running_benchmark
    benchmark = get_running_benchmark()

    data_home = benchmark.get_setting("data_home")
    # Expand env var and user home to make config easier to share.
    if data_home is None:
        data_home = benchmark.benchmark_dir / "data"
    else:
        data_home = Path(os.path.expandvars(data_home)).expanduser()

    if key is not None:
        data_paths = benchmark.get_setting("data_paths")

        if key in data_paths and data_paths[key] is not None:
            # Expand env var and user home to make config easier to share.
            data_path = Path(os.path.expandvars(data_paths[key])).expanduser()
            # If it is not absolute, append it to data_home
            if not data_path.is_absolute():
                data_path = data_home / data_path
        else:
            data_path = data_home / key
    else:
        data_path = data_home

    return data_path.resolve()


def parse_value(value, default_value):
    if isinstance(default_value, bool):
        # convert string 0/1/true/false/yes/no/on/off to boolean
        if isinstance(value, str):
            value = value.lower()
            try:
                value = BOOLEAN_STATES[value]
            except KeyError:
                warnings.warn(
                    f'setting {value} could not be parsed as a '
                    'boolean. Should be one of '
                    f'{list(BOOLEAN_STATES.keys())}'
                )
                value = default_value
        assert isinstance(value, bool)
    elif isinstance(default_value, list):
        # parse multiline statements as list with separators '\n' and ','
        if isinstance(value, str):
            values = value.split()
            values = [v.strip() for value in values
                      for v in value.split(',') if v != '']
            value = values
        assert isinstance(value, list), value
    elif isinstance(default_value, int):
        value = int(value)
    elif isinstance(default_value, float):
        value = float(value)

    return value


def reverse_parse(default_value, value):
    if isinstance(value, bool) or isinstance(default_value, bool):
        if isinstance(value, bool):
            assert isinstance(default_value, bool)
            value = 'true' if value else 'false'
        else:
            assert value.lower() in BOOLEAN_STATES, (
                "boolean setting should have value in "
                f"{list(BOOLEAN_STATES.keys())}"
            )
    elif isinstance(value, Iterable) and not isinstance(value, str):
        assert isinstance(default_value, list)
        value = '\n' + '\n'.join(value)

    return value


# Make sure we load the lattest value of the config parameter, even if it is
# changed. This should only be useful for testing purposes.
class BooleanFlag(object):
    def __init__(self, name):
        self.name = name

    def __bool__(self):
        return get_setting(self.name)


DEBUG = BooleanFlag('debug')
RAISE_INSTALL_ERROR = BooleanFlag('raise_install_error')
RAISE_ON_ERROR = BooleanFlag('raise_on_error')
