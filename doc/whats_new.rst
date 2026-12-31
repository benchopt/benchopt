.. _whats_new:

What's new
==========

.. currentmodule:: benchopt

.. _dev:

Version 1.12.0 -- in development
--------------------------------

Results
~~~~~~~

- The result website shows the custom plots and HTML template of published
  benchmarks, set with the new ``html_template`` config option, and only
  renders the changed results. By `Thomas Moreau`_ (:gh:`1074`)

API
~~~

- Draw at most 10 markers per curve in scatter plots, spread over its points,
  so that dense curves stay readable. The ``max_markers`` style option changes
  this number, ``0`` draws a marker on every point.
  By `Thomas Moreau`_ (:gh:`1071`)

- The cache no longer stores the solver result of each point of a curve,
  which made it large for models with many coefficients. The cache of the
  runs is reset once with this version. By `Thomas Moreau`_ (:gh:`1076`)

- When every method is run once, the HTML report hides the objective curve and
  the bar chart, which only show one point per method, and the boxplot shows
  the metric first. A ``plots`` config still selects the plots to show.
  By `Thomas Moreau`_ (:gh:`1073`)

FIX
~~~

- ``benchopt prepare`` fallback to ``get_data`` now works when calling
  ``get_seed(use_repetition=True)``. By `Thomas Moreau`_ (:gh:`1070`)

- ``benchopt test`` quotes the arguments it passes to pytest, so that
  ``-k "not get_data"`` works, and its help lists ``--skip-install``.
  ``group_by`` in a parallel config accepts the comma-separated form of the
  CLI. ``get_instance`` raises on an unknown parameter, instead of silently
  keeping the default value.
  By `Thomas Moreau`_ (:gh:`1082`)

.. _changes_1_11:

Version 1.11.0 -- 08/12/2026
----------------------------

CLI
~~~

- Group runs into fewer execution units with ``group_by`` (and optional
  intra-group parallelism via ``batch_n_jobs``) to reduce per-run overhead when
  running in parallel, by sharing setup across the runs of a batch. ``group_by``
  is settable from the CLI (``--group-by dataset,objective``) and accepts
  ``repetition`` to share a cross-validation fold across solvers. See
  :ref:`run_grouping`. By `Bruno Aristimunha`_ and `Thomas Moreau`_ (:gh:`903`)


DOC
~~~

- The ``using-benchopt`` skill routes each task to its guide, including
  launching runs on a cluster with ``--parallel-config`` and reading results,
  and asks to consult it again when the task changes.
  By `Thomas Moreau`_ (:gh:`1067`)

- Update the landing page and the README to give a higher-level overview of
  what benchopt is for, with a prompt for coding agents to start a benchmark.
  By `Thomas Moreau`_ (:gh:`1056`)

- Show how to install a requirement from source, e.g. a git branch, with a
  ``pip::`` requirement. See :ref:`specify_requirements`. Also fix a dead link
  to the CLI documentation. By `Mark Santos`_ (:gh:`1027`)

- Add a contribution policy to the contributing guide, linked from the PR
  template. By `Thomas Moreau`_ (:gh:`1044`)


FIX
~~~

- Short labels in the report no longer merge names formatted with a
  ``parameter_template``, which are kept as is, and never give the same
  label to two names. The results store the names without template, in
  ``solver_default_name``, ``dataset_default_name`` and ``obj_default_name``.
  By `Thomas Moreau`_ (:gh:`1053`)

- The sampling strategy, stopping criterion and ``get_next`` of a solver are
  resolved for each run, from the solver then the ``Objective``, instead of
  being copied on the solver class. A ``"run_once"`` solver now always runs
  once, and an inconsistent strategy only fails its solver. See
  :ref:`global_strategy`. By `Thomas Moreau`_ (:gh:`1045`, :gh:`1047`)

- A parameter set in ``__init__`` to a value that differs from the one passed
  to the component now raises an error, instead of silently ignoring the
  parameter. By `Thomas Moreau`_ (:gh:`840`)

- Datasets, objectives and solvers whose ``__init__`` does not call
  ``super().__init__()`` no longer fail with an ``AttributeError`` on
  ``_used_seed``. By `Thomas Moreau`_ (:gh:`1029`, :gh:`1039`)

- The front node no longer calls ``Dataset.get_data`` before dispatching runs
  when ``-r`` is set, and the ``submitit`` backend no longer keeps every
  dataset in memory while submitting jobs. By `Hippolyte Verninas`_
  (:gh:`1020`)

- Consecutive runs in a process share the state of their dataset, objective
  and solver, and release it once a run uses another component. Memory no
  longer grows with the number of solvers, and ``Objective.set_data`` is
  called once per dataset and objective instead of once per run. The front
  node applies the same rule to the runs it sends to other processes. See
  :ref:`data_memory`. A solver lists in ``keep_state`` the attributes that do
  not depend on the data, such as model weights, to keep them across datasets.
  By `Hippolyte Verninas`_ and `Thomas Moreau`_ (:gh:`1030`, :gh:`1055`,
  :gh:`1057`)

- The "Export LaTeX" button of the HTML report shows the table in a text box
  when the clipboard is unavailable, and no longer adds an extra column. By
  `Thomas Moreau`_ (:gh:`1023`)

- ``benchopt install`` installs the ``requirements`` that a component inherits
  from a base class defined in ``benchmark_utils`` or in its own module, also
  when the component cannot be imported yet. By `Thomas Moreau`_ (:gh:`1046`)

- The HTML report now opens correctly in the browser on Windows, where the
  ``file://`` URL was malformed and gave a blank page.
  By `Sagnik Pal`_ (:gh:`1063`)

- ``benchopt plot`` no longer fails when a metric is missing for all the runs
  of a dataset, e.g. a test loss on a dataset without a test set: the
  objective curve skips the runs where the metric is missing.
  By `Thomas Moreau`_ (:gh:`1048`)

- A ``callback`` solver that returns before its first call to the callback no
  longer fails with an ``AttributeError``. By `Chen-Yang Su`_ (:gh:`1062`)

- Parameter values starting with a digit and containing a letter, e.g.
  ``version=3-base``, are parsed as strings in the selection of components.
  By `Hippolyte Verninas`_ (:gh:`1066`)

API
~~~

- ``requirements`` and ``parameters`` are merged with those of the base
  classes: a component installs the ``requirements`` of its bases and runs
  their ``parameters``, updated by its own. Set ``"__inherit__": False`` in
  ``parameters`` to drop the inherited ones. See :ref:`parametrized`.
  By `Thomas Moreau`_ (:gh:`1054`)

- Component classes are represented as ``Solver<name>``, e.g. in error
  messages, instead of the default class representation.
  By `Thomas Moreau`_ (:gh:`1032`)

- ``Dataset.skip(self)``, ``Objective.skip(self, dataset)`` and
  ``Solver.skip(self, objective, dataset)`` are checked before launching the
  runs, and return the reason to skip or ``None``. The old signature and the
  ``(skip, reason)`` tuple are deprecated. See :ref:`skipping_config`.
  By `Thomas Moreau`_ (:gh:`1031`, :gh:`1038`)

- ``skip`` takes no argument for all components. The new attributes
  ``dataset_``, ``objective_``, ``solver_``, ``repetition_``,
  ``parallel_config_`` and ``run_parallel_config_`` give the current run in any method benchopt
  calls, including ``skip`` and a ``slurm_params`` property, and raise if
  the component is not chosen yet. See :ref:`current_run`.
  The run context is only attached to the components during these calls.
  By `Thomas Moreau`_ (:gh:`1042`)

- The ``run_id_`` attribute of the components and the ``run_id`` column of
  the results identify each run, with a hash of the seed, the names of its
  components and its repetition. See :ref:`current_run`.
  By `Thomas Moreau`_ (:gh:`1049`)

- Add ``get_checkpoint_path`` method to all benchmark components. It returns
  a directory that is kept from one run to the next, to resume an interrupted
  training or to evaluate a trained model again. Parameters listed in the new
  ``eval_parameters`` attribute and the code do not change this directory,
  and ``eval_parameters = "all"`` leaves a whole component out, e.g. the
  datasets that only evaluate a pretrained model.
  ``benchopt run --checkpoint refresh`` empties it and ``--checkpoint off``
  replaces it with a temporary one. ``--no-eval`` only runs one of the runs
  that share a directory, to train once before a parallel run. See
  :ref:`checkpoints`. By `Thomas Moreau`_ (:gh:`1051`)

- A solver with a callback can give its checkpoint with
  ``callback(checkpoint=...)`` and restart from ``self.checkpoint_``. benchopt
  stores the checkpoints with the state of the callback, to resume an
  interrupted run or to evaluate the points of its curve again with
  ``benchopt run --checkpoint rescore``. ``checkpoint_keep`` sets how many
  are kept and ``checkpoint_interval`` how often they are stored. See
  :ref:`callback_checkpoints`.
  By `Thomas Moreau`_ (:gh:`1051`)

- :func:`~benchopt.helpers.requires_gpu.gpu_available` tells in
  ``Solver.skip`` if the runs of a solver will have a GPU, using the SLURM
  config of its jobs with the ``submitit`` backend.
  By `Thomas Moreau`_ (:gh:`1040`)

- Add a ``hidden_plots`` benchmark config option to hide some plot kinds,
  e.g. some of the default plots. By `Hippolyte Verninas`_ (:gh:`1019`)

PLOT
~~~~

- A ``Customize plot`` panel in the HTML report sets the style of the
  figure. The scale, quantiles toggle and figure size options moved there.
  Each plot keeps its style, and views save it. The ``style`` can be set
  using ``get_metadata`` or in a view, with old styling options ``grid``,
  ``scale``, ``with_quantiles``, ``box_width`` and ``showfliers`` read with a
  warning.
  By `Hippolyte Verninas`_ & `Thomas Moreau`_ (:gh:`1061`)

- Traces of custom ``scatter`` plots can have ``tags``, that allow selection
  in ``Customize plot`` panel and in views. Extra tags are automatically
  created for traces from the same base components. The plot metadata sets
  the traces labelled by default with ``highlight``.
  By `Thomas Moreau`_ & `Hippolyte Verninas`_ (:gh:`1061`)

- ``benchopt plot --html-template`` renders the HTML result page with a
  custom Mako template. The template gets the data of the plots in
  ``result['json_plots']``.
  By `Hippolyte Verninas`_ (:gh:`1058`)

- The "Suboptimal Curve" and "Relative Curve" toggles are replaced by a
  ``Y_axis`` option of the ``objective_curve`` plot, so they no longer apply
  to custom scatter plots. Views using the deprecated ``suboptimal_curve``
  or ``relative_curve`` keys are converted to ``objective_curve_Y_axis``.
  By `Hippolyte Verninas`_ (:gh:`1018`)

- Improve ``'image'`` plots in the HTML report: borderless grid that keeps
  each image's aspect ratio, a maximal image size, and click-to-enlarge.
  By `Hippolyte Verninas`_ (:gh:`1017`, :gh:`1034`)

- Table plots wrap their column titles instead of truncating them, and
  scroll horizontally when wider than the page.
  By `Hippolyte Verninas`_ (:gh:`1026`)

- The HTML report shortens solver, dataset and objective names to the
  parameters that vary, with a hover icon showing the docstring and full
  parameters. Custom plots receive the short names, with ``*_full_name`` and
  ``*_description`` columns, and can set a ``description`` on traces, table
  cells and option values.
  By `Hippolyte Verninas`_ and `Thomas Moreau`_ (:gh:`935`)

- Add ``Download PDF`` button in the HTML interface to download the current
  plot as a PDF file.
  By `Jad Yehya`_ & `Hippolyte Verninas`_ (:gh:`989`)

TST
~~~

- Tests needing a conda env are skipped when no conda env is active, e.g. the
  install tests of ``benchopt test``, instead of failing.
  By `Thomas Moreau`_ (:gh:`1033`)


.. _changes_1_10:

Version 1.10.0 -- 21/09/2026
----------------------------

.. warning::
    This release changes the run cache key, so upgrading will recompute
    every cached run once.

CLI
~~~

- ``-s`` / ``-d`` now accept a path to a ``.py`` file, loading the
  ``Solver`` / ``Dataset`` directly from that file (even outside the
  benchmark's ``solvers/`` / ``datasets/`` folders), with optional
  ``file.py[param=value]`` sub-selection. By `Thomas Moreau`_ (:gh:`1003`)

- ``--output`` now accepts a path: a value containing a path separator is
  written verbatim instead of under ``<BENCHMARK>/outputs/``.
  By `Thomas Moreau`_ (:gh:`1003`)

- Add ``benchopt info -f <result_file>`` (repeatable, or ``-f all``) to
  summarize result file(s) instead of listing benchmark solvers/datasets;
  plain ``benchopt info`` now also lists available result files.
  By `Thomas Moreau`_ (:gh:`990`)

- Add ``benchopt info <benchmark> --version`` to check that the installed
  benchopt satisfies the benchmark's ``min_benchopt_version``.
  By `Thomas Moreau`_ (:gh:`1009`)

- Add a ``raise_on_error`` config setting (``BENCHOPT_RAISE_ON_ERROR``) that
  re-raises the first solver/dataset/objective error to make a run fail fast,
  without turning on the extra logging of ``BENCHOPT_DEBUG``.
  By `Thomas Moreau`_ (:gh:`1005`)

- Ship agent skills (``SKILL.md``, `Agent Skills <https://agentskills.io>`_
  standard) as package data and add ``benchopt sync-skills`` to install them
  into a project's ``.agents/skills/`` (or globally with ``--global``), with a
  ``.claude/skills/`` mirror for Claude Code. The skills are consolidated into a
  single ``using-benchopt`` skill (router ``SKILL.md`` plus task sub-files and
  asset templates) and ``sync-skills`` stamps the installed version and
  retargets doc links.
  By `Thomas Moreau`_ (:gh:`959`, :gh:`980`, :gh:`982`, :gh:`1008`)

PLOT
~~~~

- Table cells can be formatted with ``**bold**``, ``*italic*`` and
  ``__underlined__`` markers.
  By `Hippolyte Verninas`_ (:gh:`993`)

- Change the plotly style to make it more like matplotlib.
  By `Hippolyte Verninas`_ (:gh:`966`)

- Figures in the html interface are now resizable.
  By `Hippolyte Verninas`_ (:gh:`965`)

- Quantile toggle is now hidden if no quantiles are available
  By `Hippolyte Verninas`_ (:gh:`964`)

- Improve the html report table, now rendered with `Grid.js
  <https://gridjs.io/>`_: sortable by any column, filter by solver name,
  hide/show any columns. By `Hippolyte Verninas`_ (:gh:`953`)

API
~~~

- Cache hits are now detected on the main process before dispatching, so no
  parallel job (loky, dask or SLURM/submitit) is launched for a
  ``(dataset, objective, solver)`` run whose result is already cached. Such
  runs are reported as ``done (cached)``. The same skip and ``done (cached)``
  reporting also apply to dataset preparation.
  By `Thomas Moreau`_ (:gh:`976`)

- Custom plot ``options`` values can now be a callable taking the results
  DataFrame as input and returning the list of possible values for the option.
  By `Hippolyte Verninas`_ (:gh:`952`)

- Add ``param=all`` shorthand to sweep every valid value of a parameter,
  e.g. ``-d "Foo[x=all]"``. The valid values are declared per class through
  the ``get_all_parameter_values`` classmethod, and are also listed
  by ``benchopt info -v``. By `Eduardo Montesuma`_ (:gh:`941`)

- Add ``get_run_output_path`` method to all benchmark components (``Dataset``,
  ``Objective``, ``Solver``). It returns a directory unique to the current
  (dataset/objective/solver/repetition) run, to save per-run artifacts such as
  model checkpoints or diagnostic logs. See :ref:`run_artifacts` for usage
  details. By `Thomas Moreau`_ (:gh:`961`)

TST
~~~

- Improve test configuration for multi-task benchmarks:
  ``test_config['dataset']['name']`` now accepts a list of dataset names.
  Also flag solvers whose every ``test_solver_run`` variant was skipped, and
  raise a clear error when no test dataset is configured.
  By `Thomas Moreau`_ (:gh:`942`)

- Add ``test_dataset_install`` test to check install of datasets and
  make sure to install test_datasets when creating a test env.
  By `Thomas Moreau`_ (:gh:`944`)

FIX
~~~

- Config warnings cleanup: setting a benchmark option (e.g. ``data_home``)
  through its ``BENCHOPT_*`` environment variable no longer warns, since these
  are honored for every benchmark. The unused ``data_dir`` global option is
  removed, and the internal ``_g_config_check``/``_bench_config_check`` flags
  no longer leak into the warning's option list or the documented settings.
  By `Thomas Moreau`_ (:gh:`1005`)
- Fix warning onvalid a benchmark option (e.g. ``data_home``) passed
  through its ``BENCHOPT_*`` env var. Also clean up trailing unused or
  private keys from user facing information.
  By `Thomas Moreau`_ (:gh:`1005`)
- Fix ``get_seed`` raising in a ``Dataset``'s ``get_data`` when running with
  ``-j`` greater than 1. By `Thomas Moreau`_ (:gh:`984`)

- Fix shell handling on Windows so ``benchopt install``/``test`` work with a
  bash-like shell (e.g. GitHub ``shell: bash`` runners).
  On Windows the ``SHELL`` env var is now ignored, use ``BENCHOPT_SHELL``
  to override it. Underlying shell errors are also better reported,
  instead of being swallowed. By `Johan Larsson`_ (:gh:`974`)

- Fix ``sampling_strategy`` inherited from the objective being resolved too
  late, causing the reported strategy -- and the cache key it feeds into --
  to depend on which solver had already run in the process.
  By `Thomas Moreau`_ (:gh:`981`)

- Fix ``benchopt sync-skills`` symlink with global install for Claude.
  By `Thomas Moreau`_ (:gh:`969`)

- Fix ``get_seed`` failing during ``benchopt prepare`` when a dataset's
  ``get_data`` uses it. ``prepare`` now sets up a seeding context and accepts a
  ``--seed`` option that is part of the preparation cache. Datasets whose
  preparation does not depend on the seed can drop it from the cache key with
  ``prepare_cache_ignore = ('base_seed',)``.
  By `Thomas Moreau`_ (:gh:`962`)

- Fix single dataset benchmark test_dataset_names detection for test env
  creation. By `Thomas Moreau`_ (:gh:`951`)

- Fix ``benchopt archive`` not including ``benchmark_utils/`` in the generated
  archive. By `Thomas Moreau`_ (:gh:`970`)

- Fix ``--profile`` parsing that was resulting in always activated profile.
  By `Thomas Moreau`_ (:gh:`950`)

- Fix error reporting when ``Solver.set_objective`` fails, which was
  preventing the run to finish normally.
  By `Thomas Moreau`_ (:gh:`949`)

- Detect the requirements installed by ``benchopt install`` in the current
  environment, by reloading the classes instead of relying on the import
  outcome cached when collecting the benchmark.
  By `Felix Divo`_ (:gh:`978`)

.. _changes_1_9_1:

Version 1.9.1 -- 28/05/2026
---------------------------

CLI
~~~

- Add ``benchopt prepare`` command to prepare the benchmark's dataset
  before launching them. Also deprecate the ``--download`` option in
  ``benchopt install``, replaced by ``--prepare``. By `Thomas Moreau`_ (:gh:`912`)

API
~~~

- Add validation step on config options, to avoid silent failure when
  setting the wrong option. By `Thomas Moreau`_ (:gh:`910`)

- Add ``prepare`` method to ``Dataset`` to allow specifying preparation steps
  for a dataset. This method is cached, and some parameters of the class can
  be ignored for caching by specifying them in ``prepare_cache_ignore``.
  By `Thomas Moreau`_ (:gh:`912`)

- Add an API function for merging benchmark result files, similar to
  the ``benchopt merge`` command. By `Damien Lesens`_ (:gh:`916`)

- Add ``'image'`` plot type to display images and per-iteration frame
  animations (as animated GIFs) in the HTML result page. Return a list of
  dicts with ``"image"`` (a NumPy array or a list of arrays) and an optional
  ``"label"`` key from :meth:`BasePlot.plot`.
  By `Thomas Moreau`_ (:gh:`923`)

- Non-primitive objective values (NumPy arrays, etc.) can now be serialized
  into the parquet result file using ``safetensors`` and safe pickler.
  By `Thomas Moreau`_ (:gh:`923`, :gh:`934`)

- New metadata plot options.
  By `Hippolyte Verninas`_ (:gh:`920`, :gh:`928` & :gh:`932`)

- Repetitions are now parallelised by default when submitting runs with a parallel backend.
  By `Hippolyte Verninas`_ and `Thomas Moreau`_ (:gh:`860`)

- Make `get_one_result` optional, to make it easier to have a first working
  benchmark without having to implement it.
  By `Thomas Moreau`_ (:gh:`933`)

DOC
~~~

- Improve documentation on extenging a benchmark and on using benchopt
  with various programming languages. see :ref:`solver_languages`
  and :ref:`write_benchmark` for more details.
  By `Thomas Moreau`_ (:gh:`905`, :gh:`933`)

- Add a gallery of examples for ``benchopt``, with easy to explore
  benchmark definition. By `Thomas Moreau`_ (:gh:`905`)

- Make it possible to download the benchmark examples as a zip file from
  the example gallery. By `Thomas Moreau`_ (:gh:`927`)

FIX
~~~

- Fix quantile display with suboptimality and relative plots.
  Also fix median computation for objective curve, to ensure the same
  number of points for all solvers even when one stops earlier.
  By `Thomas Moreau`_ (:gh:`904`)

- Fix boxplot displays when encountering NaN values, and improved the matplotlib
  backend to display the boxplots. By `Hippolyte Verninas`_ (:gh:`921` & :gh:`913`)

- When passing un-supported extension to ``--output``, benchopt now fallback
  to parquet and raise a warning instead of an error. By `Thomas Moreau`_ (:gh:`926`)

- Fix ``save_last_result`` behavior when using cache results.
  By `Thomas Moreau`_ (:gh:`931`)

.. _changes_1_9:

Version 1.9 - 15/03/2026
------------------------

CLI
~~~

- Add ``benchopt merge`` to merge results from multiple benchopt runs.
  See :ref:`merge_results` for more details.
  By `Thomas Moreau`_ (:gh:`892`)

- Add ``--hub`` option to ``benchopt publish`` to allow publishing results
  to `Hugging Face <https://huggingface.co/>`_ in addition to GitHub.
  Results are merged with any existing ones in the HF dataset repo.
  See :ref:`publish_benchmark` for more details.
  By `Thomas Moreau`_

- Remove deprecated ``--slurm`` option in ``benchopt run``. SLURM runs should
  now be setup with the parallel backend system. See :ref:`parallel_run` for
  more details.
  By `Thomas Moreau`_ (:gh:`902`, :gh:`673`)

API
~~~

- Add ``python_version`` attribute to :class:`BaseObjective` to specify the
  Python version to use when creating a dedicated conda environment with
  ``benchopt install --env-name``. Both an exact minor version (e.g. ``"3.11"``)
  and a PEP-440 specifier (e.g. ``">=3.11"``) are accepted.
  By `Hippolyte Verninas`_ and `Thomas Moreau`_ (:gh:`885`)

- Allow to specify ``test_config`` in all classes, and ``Objective.test_dataset``
  to tweak the behavior of ``benchopt test``.
  By `Thomas Moreau`_ (:gh:`889`)

DOC
~~~

- Improve documentation on how to get started with benchopt.
  See :ref:`get_started`. By `Thomas Moreau`_ (:gh:`899`)

FIX
~~~

- Fix failure in ``benchopt test`` when using ``get_seed`` in a class.
  By `Thomas Moreau`_ (:gh:`889`)

- Fix conda env creation and ``--recreate`` option, to include minimal reqs.
  By `Thomas Moreau`_ (:gh:`891`)

- Fix display in boxplot to show variance correctly.
  By `Thomas Moreau`_ (:gh:`898`)

- Fix display for `n_repetitions=None` correctly render.
  By `Thomas Moreau`_ (:gh:`901`)

.. _changes_1_8_1:

Version 1.8.1 - 16/02/2026
--------------------------

API
~~~

- Add ``minimize`` param to the stopping criterions to specify if the criterion
  should be minimized or maximized.
  By `Hippolyte Verninas`_ (:gh:`878`)

- Add API to control randomness in benchmarks via ``get_seed`` method in
  base classes. See :ref:`controlling_randomness` for more details.
  By `Hippolyte Verninas`_ and `Thomas Moreau`_ (:gh:`837`)

FIX
~~~

- Add ``minimize`` option for the default bar-chart, to allow visualising solvers
  which are minimizing or maximizing the objective.
  By `Hippolyte Verninas`_ (:gh:`881`)

- ``benchopt install`` now uses the ``conda-forge`` channel by default
  By `Hippolyte Verninas`_ (:gh:`879`)

.. _changes_1_8:

Version 1.8 - 19/01/2026
------------------------

CLI
~~~

- Allow skipping any tests in ``benchopt test`` with configuration in
  ``test_conf.py``, by defining a function ``check_TEST_NAME``, which
  is called before the test with the same arguments.
  By `Thomas Moreau`_ (:gh:`801`)

- Add a parallel backend system for ``benchopt run`` to setup distributed
  run with ``dask`` and ``submitit``. See :ref:`parallel_run` for details.
  By `Thomas Moreau`_ (:gh:`673`).

- Deprecate the ``--slurm`` parameter which will be removed in benchopt 1.9.
  By `Thomas Moreau`_ (:gh:`673`).

- Improved output formatting for benchmark ``run/install/test``.
  By `Thomas Moreau`_ (:gh:`847`).

API
~~~

- Allow to set the default ``sampling_strategy`` and ``stopping_criterion``
  globally for a benchmark in the ``Objective``.
  By `Thomas Moreau`_ (:gh:`874`)

- Add the possibility of creating custom plots for each benchmark.
  See :ref:`add_custom_plot` for the documentation.
  By `Hippolyte Verninas`_ (:gh:`842`)

- Implement ``bar_chart`` and ``boxplot`` using the new plotting backend.
  By `Hippolyte Verninas`_ (:gh:`852`)

- Add possibility to output a table in the HTML interface, with the new
  plot type ``table`` using the new plotting backend.
  By `Hippolyte Verninas`_ and `Melvine Nargeot`_ (:gh:`866`)

- Allow to override SLURM config on a per run basis with ``Solver.parameters``
  See :ref:`slurm_override`. By `Geraud Ilinca`_ and `Thomas Moreau`_ (:gh:`848`)

- Add filename metadata in the result parquet files for
  objective, solver, and dataset. By `Thomas Moreau`_ (:gh:`873`)

DOC
~~~

- Improve documentation on how to run a ML benchmark.
  By `Thomas Moreau`_ (:gh:`874`)

- Allow to run benchmarks as examples in the documentation.
  By `Thomas Moreau`_ (:gh:`841`)

FIX
~~~

- Improve tests for ML benchmarks, by avoiding constraints linked
  to evaluating iterative solvers.
  By `Thomas Moreau`_ (:gh:`874`)

- Improve AST parsing when missing attributes in the class.
  By `Thomas Moreau`_ (:gh:`846`)

- Fix check_patterns when a class is not installed and represented with a
  FailedImport class. By `Thomas Moreau`_ (:gh:`844`)

- Fix running ``benchopt test`` when ``pytest`` is not installed
  in the conda env. By `Thomas Moreau`_ (:gh:`838`)

- Fix ``--download`` option in ``benchopt install`` when using multiple datasets.
  By `Thomas Moreau`_ (:gh:`821`)

- Fix ``-n-repetitions`` option required for ``benchopt run`` in conda env.
  By `Thomas Moreau`_ (:gh:`831`)

.. _changes_1_7:

Version 1.7 - 18/09/2025
------------------------

Major change
~~~~~~~~~~~~

- Benchopt is now supported on Windows!! \\o/
  By `Wassim Mazouz`_, `Mathurin Massias`_ and `Thomas Moreau`_ (:gh:`717`)

- Imports in the benchmark are now done without the ``safe_import_context``,
  while keeping the possibility to list solvers and datasets even when a
  package is not installed. The helper should only be used when a class
  attribute that should be accessed without install (``name``, ``requirements``)
  is computed dynamically.
  By `Mathurin Massias`_  and `Thomas Moreau`_ (:gh:`788`)

CLI
~~~

- Add ``--no-cache`` option to ``benchopt run``, to disable caching.
  By `Thomas Moreau`_ (:gh:`800`)

- Add ``--gpu`` flag to ``benchopt install``, to handle different requirements
  for GPU and CPU. By `Mathurin Massias`_ (:gh:`793`)

- Make it possible to run ``benchopt`` as ``python -m benchopt``, to ease
  running in various environment and debugging. By `Rémi Flamary`_ (:gh:`685`)

API
~~~

- Add ``slurm_params`` attribute to ``Solver`` to allow overriding the
  default SLURM config. By `Pierre-Louis Barbarant`_ (:gh:`805`)

- Support ``requirements`` being a dictionary with keys ``"gpu"`` and
  ``"cpu"``, for classes whose install differ on GPU and CPU.
  By `Mathurin Massias`_ (:gh:`793`)

- Change channel specification in requirements, replacing the split format
  with ``::`` instead of ``:``. This allow specifying URL channels.
  By `Thomas Moreau`_ (:gh:`758`)

- Add ``Objective``, ``Solver`` and ``Dataset`` parameters as columns in the
  result DataFrame. The parameters' names are respectively prefixed with
  ``p_obj_|p_solver_|p_dataset_`` to avoid collapse between the different
  components. By `Melvine Nargeot`_  and `Thomas Moreau`_ (:gh:`703`).

- ``Objective`` can now return multiple evaluation at once, to store
  non-aggregated metrics. See :ref:`multiple_evaluation`.
  By `Thomas Moreau`_ (:gh:`778`).

FIX
~~~

- Display for boxplot in the ``result.js`` was broken.
  By `Thomas Moreau`_ (:gh:`757`)

- Default value for ``data_home`` was incorrect.
  By `Thomas Moreau`_ (:gh:`758`)

- Fix the ``skip`` API for objectives that was leading to a display error.
  By `Thomas Moreau`_ (:gh:`763`)

- Fix the ``info`` command. By `Pierre-Antoine Comby`_ (:gh:`768`)

- Fix ignored ``--minimal`` option in ``benchopt install``.
  By `Lionel Kusch`_ (:gh:`786`)

- Fix cache miss when order of the solver changes.
  By `Thomas Moreau`_ (:gh:`806`)

- Fix ``get_data_path`` not working with parallel runs.
  By `Thomas Moreau`_ (:gh:`815`)

- Fix ``UnboundedLocalError`` when RuntimeError on ``warm_up``.
  By `Johan Larsson`_ (:gh:`809`)

- Fix error when solver finishes before callback.
  By `Thomas Moreau`_ (:gh:`817`)

.. _changes_1_6:

Version 1.6 - 15/07/2024
------------------------

API
~~~

- Add a ``save_final_results`` method to Objective. If implemented it is run
  after the last solver iteration, to get desired outputs to be saved to file
  system. By `Pierre-Antoine Comby`_ (:gh:`722`)

- Add native way to do cross-validation in a benchmark with
  ``Objective.cv`` attribute that change split for each repetition.
  By `Christopher Marouani`_ and `Thomas Moreau`_ (:gh:`623`).

- Run-config files now support having parameters as nested dict, with
  potentially non-trivial structures (like dictionaries).
  By `Thomas Moreau`_ (:gh:`706`).

- Raise error when an invalid install_cmd is provided.
  By `Jad Yehya`_ (:gh:`714`).

- Add boxplot option to plot the benchmark results.
  By `Melvine Nargeot`_ (:gh:`714`).

CLI
~~~

- Add ``--collect`` option to allow gathering results which are already
  in cache in a single parquet file. By `Thomas Moreau`_ (:gh:`710`)

- Add ``--download`` option in ``benchopt install`` to allow downloading
  the data when installing the benchmark. By `Thomas Moreau`_ (:gh:`718`)

- Add ``--no-timeout`` option in ``benchopt run`` to allow solvers to bypass
  timeout. By `Célestin Eve`_ (:gh:`725`)

- Remove support for deprecated ``.ini`` config files. All config files should
  now use the ``yaml`` format. By `Thomas Moreau`_ (:gh:`699`)

FIX
~~~

- Disable caching of diverged/errored runs. By `Julie Alberge`_ and
  `Virginie Loison`_ (:gh:`735`)

- Fix pickling of dynamic modules to allow for nested parallelism in
  distributed runs. By `Thomas Moreau`_ (:gh:`713`)

DOC
~~~

- Add documentation for the ``run_once`` sampling strategy.
  By `Mathieu Dagréou`_ (:gh:`700`).

.. _changes_1_5_1:

Version 1.5.1 - 22/09/2023
--------------------------

Bugfix release.

FIX
~~~

- Fix benchopt dependency specification to install benchopt in child env
  with extra ``[test]``. By `Thomas Moreau`_ (:gh:`662`).


.. _changes_1_5:

Version 1.5 - 18/09/2023
------------------------

API
~~~

- Add a ``Objective.url`` attribute to specify the original repo of the
  benchmark. By `Thomas Moreau`_ (:gh:`621`).

- Deprecate passing in arguments to callback of when ``sampling_strategy='callback'``.
  Now on, the results from the ``Solver`` are collected using ``get_result``.
  By `Thomas Moreau`_ (:gh:`631`).

- Deprecate ``Objective.get_one_solution`` in favor of ``Objective.get_one_result``
  for consistency with ``Objective.evaluate_result``.
  By `Thomas Moreau`_ (:gh:`631`).

- Deprecate ``Objective.compute`` in favor of ``Objective.evaluate_result``, for
  consistency with ``Solver.get_result``. Like ``Dataset.get_data``,
  ``Solver.get_result`` must now return a dictionary, which is unpacked as
  arguments to ``Objective.evaluate_result``.
  By `Mathurin Massias`_ (:gh:`576`).

- ``Solver.support_sparse`` attribute is deprecated in favor of the use of
  ``Solver.skip``, by `Mathurin Massias`_ (:gh:`614`).

- ``stopping_strategy`` attribute is replaced by ``sampling_strategy`` to clarify
  the concept, by `Mathurin Massias`_ (:gh:`585`).

- Add ``Solver.warm_up`` function for explicit warmup instructions, such as
  empty run for jitting. This function is called only once per solver.
  By `Pierre Ablin`_ (:gh:`602`).


PLOT
~~~~

- Add the possibility to save views of the plot in the HTML. These views can be
  created in the HTML interface and saved in config files, linked to output
  parquet files, by `Amélie Vernay`_, `Tanguy Lefort`_, `Melvine Nargeot`_
  and `Thomas Moreau`_ (:gh:`552`).

DOC
~~~

- Reformatting and enriching the documentation for easy onboarding.
  By `Badr Moufad`_ and `Mathurin Massias`_ (:gh:`619`, :gh:`629`).

- Tutorial on adding a new solver to a benchmark.
  By `Badr MOUFAD`_ and `Mathurin Massias`_ (:gh:`635`).


Internals
~~~~~~~~~

- Add helper to store and retrieve metadata in parquet files. This will
  allow storing per-run plotting information.
  By `Thomas Moreau`_ (:gh:`637`).


.. _changes_1_4:

Version 1.4 - 03/07/2023
------------------------

CLI
~~~

- Add support for minute and hour unit suffix in timeout limit through the syntax
  ``--timeout 10m`` or ``--timeout 1h``.
  By `Mathurin Massias`_ (:gh:`535`).
- Remove deprecated ``-o/--objective-filter`` option in ``benchopt run``.
  By `Thomas Moreau`_ (:gh:`569`)
- Deprecate ``.ini`` config file and use ``.yml`` files instead. A conversion
  should be performed automatically.
  By `Tanguy Lefort`_, `Amélie Vernay`_ and `Thomas Moreau`_ (:gh:`552`).

API
~~~

- The ``get_next`` method of :class:`~benchopt.BaseSolver` is no longer static.
  By `Badr Moufad`_ (:gh:`566`)
- Add :class:`~benchopt.stopping_criterion.SingleRunCriterion` to run a solver
  only once. This can be used for benchmarking methods where we are interested
  in objective value at convergence. By `Thomas Moreau`_ (:gh:`511`)
- Add :func:`~benchopt.BaseSolver.run_once` helper to easily warmup solvers
  with callback. By `Thomas Moreau`_ (:gh:`511`)
- Add :func:`~benchopt.BaseSolver.pre_run_hook` hook to ignore cost that cannot
  be cached globally for a solver. By `Thomas Moreau`_ (:gh:`525`)

- Remove deprecated ``Objective.to_dict``, ``safe_import_context.import_from``.
  Force implementation of :meth:`~benchopt.Objective.get_one_solution`.
  By `Thomas Moreau`_ (:gh:`569`)

PLOT
~~~~

- Add a tooltip beside to show description of objective. Description is provided as docstring of
  the :class:`~benchopt.BaseObjective` class. By `Badr Moufad`_ (:gh:`556`)
- Show solver description when hovering over solvers. Description is provided as docstring of
  the :class:`~benchopt.BaseSolver` class. By `Badr Moufad`_ (:gh:`543`)
- Enable visualizing the objective as function of ``stopping_criterion``: time,
  iteration, or tolerance. By `Badr Moufad`_ (:gh:`479`)
- Add button to share and set specific views on the plot. For now, the view needs
  to be defined manually in the benchmark config file but an export button will
  be added in follow up PRs.
  By `Tanguy Lefort`_, `Amélie Vernay`_ and `Thomas Moreau`_ (:gh:`552`).

FIX
~~~

- Do not fail and raise a warning when ``safe_import_context`` is not named
  ``import_ctx``. By `Mathurin Massias`_ (:gh:`524`)


.. _changes_1_3_1:

Version 1.3.1 - 01/12/2022
--------------------------

Bug fix release

FIX
~~~

- Typo in README and doc

- Barchart solver color to be the same as the other plots.

- Warning for deprecation not using the right class

- Plot quantile incorrect display

.. _changes_1_3:

Version 1.3 - 21/11/2022
------------------------

CLI
~~~

- Add support for custom parameters in CLI for objectives, datasets, and
  solvers, through the syntax ``-s solver_name[parameter=value]``. See the
  :ref:`CLI documentation <cli_ref>` for more details on the syntax.
  By `Tom Dupré la Tour`_ (:gh:`362`).

- Add ``--slurm`` option in ``benchopt run`` to allow running the benchmark on
  a SLURM cluster. See the :ref:`slurm_backend` for more details on the config.
  By `Thomas Moreau`_ (:gh:`407`)

- Add ``benchopt archive`` to create a ``tar.gz`` archive with the benchmark's
  files for sharing with others or as supplementary materials for papers.
  By `Thomas Moreau`_ (:gh:`408`).

- Now the result data are saved in the Parquet format. The use of CSV files is deprecated.
  By `Melvine Nargeot`_ (:gh:`433`).

- Change the default number of repetitions to ``1``.
  By `Benoît Malézieux`_ (:gh:`457`).

API
~~~

- Allow changing tracked metric in ``StoppingCriterion``.
  By `Amélie Vernay`_ and `Thomas Moreau`_ (:gh:`461`).

- Add latest git tag via ``benchmark-git-tag`` key in :func:`benchopt.utils.sys_info.get_sys_info`.
  By `Mathurin Massias`_ (:gh:`421`).

- Deprecate ``Objective.to_dict`` in favor of :func:`~benchopt.BaseObjective.get_objective`.
  By `Mathurin Massias`_ (:gh:`489`).

- Deprecate ``import_from`` in favor of a ``benchmark_utils`` module dynamically installed
  when running a benchmark. By `Mathurin Massias`_ and `Thomas Moreau`_ (:gh:`472`).

- Allow specifying channels for conda requirements with syntax ``chan:deps``.
  By `Thomas Moreau`_ (:gh:`483`).

- Allow for template ``Solver`` and ``Dataset`` in ``datasets``/ ``solvers`` directory.
  By `Thomas Moreau`_ (:gh:`473`).

.. _changes_1_2:

Version 1.2 - 06/05/2022
------------------------

Changelog
~~~~~~~~~

- New ``benchopt info`` command to display information about solvers and datasets
  of a benchmark, by `Ghislain Durif`_ (:gh:`140`).

- New ``--profile`` option to the ``run`` command in order to profile
  with the line-profiler package all functions decorated with
  :func:`benchopt.utils.profile`, by `Alexandre Gramfort`_ (:gh:`186`).

- Replace ``SufficientDescentCriterion`` by ``SufficientProgressCriterion``,
  which measures progress relative to the best attained value instead of
  the previous one, by `Thomas Moreau`_ (:gh:`176`)

- Now all values returned by ``Objective.compute`` are included in reports,
  by `Thomas Moreau`_ and `Alexandre Gramfort`_ (:gh:`200`).

- New ``--n-jobs, -j`` option to run the benchmark in parallel with
  ``joblib``, by `Thomas Moreau`_ (:gh:`265`).

API
~~~

- When returning a dictionary, ``Objective.compute`` should at least include
  ``value`` key instead of ``objective_value``, by `Thomas Moreau`_ and
  `Alexandre Gramfort`_ (:gh:`200`).

- ``stop_strategy`` attribute is replaced by ``stopping_strategy`` to harmonize
  with ``stopping_criterion``, by `Benoît Malézieux`_ (:gh:`274`).

- Add ``import_from`` method in ``safe_import_context`` to allow importing common
  files and packages without installation from `BENCHMARK_DIR/utils`,
  by `Thomas Moreau`_ (:gh:`286`).

- Add ``X_density`` argument to ``datasets.make_correlated_data`` to simulate
  sparse design matrices, by `Mathurin Massias`_ (:gh:`289`).

- ``Dataset.get_data`` should now return a dictionary and not a tuple. A point for
  testing  should be returned by a dedicated method
  ``Objective.get_one_solution``, by `Thomas Moreau`_ (:gh:`345`).

CLI
~~~

- Replace ``-p`` flag by ``-o`` for Objective, by `Mathurin Massias`_ (:gh:`281`).

- Add ``--config`` option to support passing argument with a ``yaml``
  config file, by `Mathurin Massias`_ (:gh:`325`).

.. _changes_1_1:

Version 1.1 - 22-04-2021
------------------------

Changelog
~~~~~~~~~

- New plotting functions with different optimality criteria,
  by `Nidham Gazagnadou`_ (:gh:`96`).

- Support Plotly for plotting functions, by `Thomas Moreau`_,
  `Tanguy Lefort`_ and `Joseph Salmon`_ (:gh:`110`, :gh:`111`, :gh:`112`).

- Change envrionment variable for config from ``BENCHO_*`` to ``BENCHOPT_*``,
  by `Thomas Moreau`_ (:gh:`128`).

- Add autocompletion support in the ``benchopt`` command,
  by `Alexandre Gramfort`_, `Tanguy Lefort`_ and `Thomas Moreau`_
  (:gh:`133`, :gh:`135`).

- Move most CI to GitHub action, with auto-release on PyPi,
  by `Thomas Moreau`_ (:gh:`150`, :gh:`154`).

- Remove ``BENCHOPT_ALLOW_INSTALL`` and always install to requested env as
  the user now must request explicitly the install,
  by `Thomas Moreau`_ (:gh:`155`).

API
~~~

- ``Objective.compute`` can now return a dictionary with multiple outputs to
  monitor several metrics at once, by `Thomas Moreau`_ (:gh:`84`).

- ``Solver.skip`` can now be used to skip objectives that are incompatible
  for the Solver, by `Thomas Moreau`_ (:gh:`113`).

- ``Solver`` can now use ``stop_strategy='callback'`` to allow for
  single call curve construction, by `Tanguy Lefort`_ and `Thomas Moreau`_
  (:gh:`137`).

- Add ``StoppingCriterion`` to reliably and flexibly assess a solver convergence (cvg).
  For now, only ``SufficientDescentCriterion`` is implemented but better
  API to set criterion per benchmark should be implemented in a future release,
  by `Thomas Moreau`_ (:gh:`151`)

CLI
~~~

- Add ``--version`` option for ``benchopt``, by `Thomas Moreau`_ (:gh:`83`).

- Add ``--pdb`` option for ``benchopt run`` to open debugger on error and help
  benchmark debugging, by `Thomas Moreau`_ (:gh:`86`).

- Change default run to local mode. Can call a run in a dedicated env with
  option ``--env`` or ``--env-name ENV_NAME`` to specify the env,
  by `Thomas Moreau`_ (:gh:`94`).

- Add ``benchopt publish`` command to push benchmark results to GitHub,
  by `Thomas Moreau`_ (:gh:`110`).

- Add ``benchopt clean`` command to remove cached files and output files locally,
  by `Thomas Moreau`_ (:gh:`128`).

- Add ``benchopt config`` command to allow easy configuration of ``benchopt``
  using the CLI, by `Thomas Moreau`_ (:gh:`128`).

- Add ``benchopt install`` command to install benchmark requirements
  (not done in ``benchopt run`` anymore) by `Ghislain Durif`_ (:gh:`135`).

- Add ``benchopt info`` command to print information about a benchmark
  (including solvers, datasets, dependencies, etc.)
  by `Ghislain Durif`_ (:gh:`140`).


BUG
~~~

- Throw a warning when benchopt version in conda env does not match the one of
  calling ``benchopt``, by `Thomas Moreau`_ (:gh:`83`).

- Fix Lapack issue with R code, by `Tanguy Lefort`_ (:gh:`97`).


DOC
~~~

- Improve how-to narrative documentation, by `Alexandre Gramfort`_ (:gh:`93`).

- Add what's new page, by `Alexandre Gramfort`_ (:gh:`114`).

- Add documentation on how to publish results, by `Alexandre Gramfort`_ (:gh:`118`).

The committer list for this release is the following:

  * `Alexandre Gramfort`_
  * `Benoît Malézieux`_
  * `Ghislain Durif`_
  * `Joseph Salmon`_
  * `Mathurin Massias`_
  * `Nidham Gazagnadou`_
  * `Tanguy Lefort`_
  * `Thomas Moreau`_
  * `Tom Dupré la Tour`_

.. _changes_1_0:

Version 1.0 - 2020-09-25
------------------------

Release highlights
~~~~~~~~~~~~~~~~~~

- Provide a command line interface for benchmarking optimisation algorithm
  implementations:

  - ``benchopt run`` to run the benchmarks
  - ``benchopt plot`` to display the results
  - ``benchopt test`` to test that a benchmark folder is correctly structured.

The committer list for this release is the following:

  * `Alexandre Gramfort`_
  * `Joseph Salmon`_
  * `Mathurin Massias`_
  * `Thomas Moreau`_
  * `Tom Dupré la Tour`_

.. include:: names.inc
