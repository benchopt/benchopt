.. image:: https://raw.githubusercontent.com/benchopt/communication_materials/main/sharedimages/svg/benchopt_logo_black_path.svg
   :width: 350
   :alt: benchopt logo
   :align: center

**Compare AI and optimization methods, fairly and reproducibly.**
*Same data, same metrics, every method.*

----

|Test Status| |codecov| |Documentation| |Python 3.10+| |install-per-months| |discord| |SWH|

You have data, a metric and a few methods to compare? Turn them into a
benchopt benchmark, or start from an existing one.

- **Less work for you.** Add a method or a dataset in one file. Benchopt
  reruns every baseline, caches the results and plots the figures for your
  paper, on your laptop or on a cluster.
- **Code others can actually rerun.** Each method declares its dependencies,
  tests check every component, and one command installs and reruns the whole
  comparison. It works on someone else's machine, not only on yours.
- **Fair by construction.** Every method gets the same data and is scored by
  the same code. Built-in helpers make the results easy to reproduce: seeding,
  repetitions and per-method environments.

Add your method or your data to an existing benchmark, and compare it with
every baseline on the same data and metric:

.. image:: https://raw.githubusercontent.com/benchopt/communication_materials/main/landing_figures/web/benchopt_add_method.svg
   :width: 100%
   :alt: Add your method or your data to an existing benchmark: benchopt runs every method with the same data and metric, and shows how they compare.

Start with your project
-----------------------

Browse the `available benchmarks <https://benchopt.github.io/dev/available_benchmarks.html>`__
for a starting point or ideas for your own comparison. When you're ready to
try Benchopt on your project, open your project folder in your coding agent and
paste this prompt:

.. code-block:: text

   Set up a benchopt benchmark for <task>, starting from <the paper, repository or evaluation code I am using>.

   Install benchopt in this project's environment if needed (python -m pip install benchopt), run `benchopt sync-skills` in this folder, then read .agents/skills/using-benchopt/SKILL.md and follow it.

`See what the agent will do <https://github.com/benchopt/benchopt/blob/main/benchopt/skills/using-benchopt/create.md>`_.

Beyond your paper
-----------------

The benchmark you build for a paper can also run a competition or become the
reference benchmark of your field.

- **Compare my method:** compare your method with the baselines on the same
  data and metrics, add the datasets you think matter, and get figures for
  your paper and results others can rerun. Example: the `simulated benchmark
  <https://github.com/soda-inria/crossing-the-validation-crisis/tree/main/simulated>`_
  behind the NeurIPS 2026 paper *Crossing the Validation Crisis*.
  Start from a template: `ML <https://github.com/benchopt/template_benchmark_ml>`_ |
  `optimization <https://github.com/benchopt/template_benchmark>`_.
- **Run a competition:** score every submission with the same code, on hidden
  test data, and rank them on a leaderboard. Participants run the same
  benchmark locally before submitting. Example: the `EEG/EMG Foundation
  Challenge 2026 <https://neural-interfaces26.github.io/>`_, run on Codabench.
  Start from the `Codabench template <https://github.com/benchopt/template_codabench>`_.
- **Maintain a reference benchmark:** keep a living comparison for your field.
  Contributors add methods and datasets through pull requests, tests check
  every change, and results are published online. Examples: `L2-regularized
  logistic regression <https://github.com/benchopt/benchmark_logreg_l2>`_,
  `unsupervised domain adaptation <https://github.com/scikit-adaptation/skada-bench>`_.
  Start from a template: `ML <https://github.com/benchopt/template_benchmark_ml>`_ |
  `optimization <https://github.com/benchopt/template_benchmark>`_.

.. image:: https://raw.githubusercontent.com/benchopt/communication_materials/main/landing_figures/web/benchopt_overview.svg
   :width: 100%
   :alt: Research, competitions and reference benchmarks all rely on one benchopt benchmark, which produces paper figures, reusable results, leaderboards and a live results site.

Benchopt provides the toolbox for these campaigns:

- `parallel runs, locally or on SLURM <https://benchopt.github.io/dev/user_guide/distributed_run.html>`_;
- `caching <https://benchopt.github.io/dev/benchmark_workflow/run_benchmark.html#run-caching>`_ and checkpointing;
- `seeded <https://benchopt.github.io/dev/user_guide/controlling_randomness.html>`_ and
  `tested <https://benchopt.github.io/dev/benchmark_workflow/test_benchmark.html>`_ runs;
- `profiling <https://benchopt.github.io/dev/user_guide/CLI_ref.html#cmdoption-benchopt-run-profile>`_;
- `interactive reports <https://benchopt.github.io/dev/benchmark_workflow/manage_benchmark_results.html#plotting-results>`_;
- `agent skills <https://benchopt.github.io/dev/user_guide/agent_skills.html>`_ for coding agents;
- methods in `many programming languages <https://benchopt.github.io/dev/user_guide/solver_languages.html>`_:
  benchopt is written in Python and has been tested with R, Julia and C/C++
  compiled binaries with a command line interface.

Some existing benchmarks:

.. list-table::
   :header-rows: 1

   * - Benchmark
     - What it compares
   * - `TSRadar <https://github.com/benchopt/tsradar>`_
     - Time series foundation models on forecasting, classification and EEG
   * - `NanoGPT <https://github.com/benchopt/benchmark_nanogpt>`_
     - Optimizers for training GPT models (`results <https://benchopt.github.io/results/benchmark_nanogpt_benchmark_nanogpt_benchopt_run_2025-10-31_13h48m48.html>`__)
   * - `SKADA-Bench <https://github.com/scikit-adaptation/skada-bench>`_
     - Unsupervised domain adaptation
   * - `Inverse problems <https://github.com/benchopt/benchmark_inverse_problems>`_
     - Image restoration with DeepInv
   * - `BCI <https://github.com/benchopt/benchmark_bci>`_
     - Brain computer interface decoding
   * - `TSAD <https://github.com/benchopt/benchmark_tsad>`_
     - Time series anomaly detection
   * - `ResNet <https://github.com/benchopt/benchmark_resnet_classif>`_
     - Image classification with ResNets (`results <https://benchopt.github.io/results/benchmark_resnet_classif.html>`__)
   * - `Bilevel <https://github.com/benchopt/benchmark_bilevel>`_
     - Bilevel optimization solvers (`results <https://benchopt.github.io/results/benchmark_bilevel.html>`__)
   * - `Lasso <https://github.com/benchopt/benchmark_lasso>`_
     - Solvers for L1-regularized least squares (`results <https://benchopt.github.io/results/benchmark_lasso.html>`__)
   * - `Logreg L2 <https://github.com/benchopt/benchmark_logreg_l2>`_
     - Solvers for L2-regularized logistic regression (`results <https://benchopt.github.io/results/benchmark_logreg_l2.html>`__)

Older optimization benchmarks (least squares, sparse regression, total
variation, ICA, ...) are listed in the `documentation
<https://benchopt.github.io/dev/available_benchmarks.html#older-optimization-benchmarks>`__.

Install
-------

It is recommended to use ``benchopt`` within a ``conda`` environment to fully benefit
from ``benchopt`` Command Line Interface (CLI).


To install ``benchopt``, start by creating a new ``conda`` environment and then activate it

.. code-block:: bash

    conda create -n benchopt python
    conda activate benchopt

Then run the following command to install the **latest release** of ``benchopt``

.. code-block:: bash

    pip install -U benchopt

It is also possible to use the **latest development version**. To do so, run instead

.. code-block:: bash

    pip install git+https://github.com/benchopt/benchopt.git


Getting started
---------------

Run an existing benchmark
^^^^^^^^^^^^^^^^^^^^^^^^^

The `house prices benchmark <https://github.com/benchopt/benchmark_house_prices>`_
is a small example: which method predicts the sale price of a home with the
smallest error? Clone it and run it:

.. code-block:: bash

   git clone https://github.com/benchopt/benchmark_house_prices
   benchopt run benchmark_house_prices

Benchopt runs every method on every dataset, saves the results and opens an
interactive report to compare them:

.. image:: https://raw.githubusercontent.com/benchopt/benchopt/main/doc/_static/readme_report.png
   :width: 100%
   :alt: Interactive benchopt report comparing the methods of the house prices benchmark.

To compare your own method, add it as one file in the ``solvers/`` folder and
run the benchmark again. Learn more in the `benchmark workflow
<https://benchopt.github.io/dev/benchmark_workflow/index.html>`_.


Creating a benchmark
^^^^^^^^^^^^^^^^^^^^

The section `Write a benchmark <https://benchopt.github.io/dev/benchmark_workflow/write_benchmark.html>`_ of the documentation provides a tutorial
for creating a benchmark. The ``benchopt`` community also maintains
a `template benchmark <https://github.com/benchopt/template_benchmark>`_ to quickly and easily start a new benchmark.


Finding help
------------

Join ``benchopt`` `discord server <https://discord.gg/EA2HGQb7nv>`_ and get in touch with the community!
Feel free to drop us a message to get help with running/constructing benchmarks
or (why not) discuss new features to be added and future development directions that ``benchopt`` should take.


Citing Benchopt
---------------

``Benchopt`` is a continuous effort to make reproducible and transparent ML and optimization benchmarks.
Join us in this endeavor! If you use ``benchopt`` in a scientific publication, please cite

.. code-block:: bibtex

   @inproceedings{benchopt,
      author    = {Moreau, Thomas and Massias, Mathurin and Gramfort, Alexandre
                   and Ablin, Pierre and Bannier, Pierre-Antoine
                   and Charlier, Benjamin and Dagréou, Mathieu and Dupré la Tour, Tom
                   and Durif, Ghislain and F. Dantas, Cassio and Klopfenstein, Quentin
                   and Larsson, Johan and Lai, En and Lefort, Tanguy
                   and Malézieux, Benoit and Moufad, Badr and T. Nguyen, Binh and Rakotomamonjy,
                   Alain and Ramzi, Zaccharie and Salmon, Joseph and Vaiter, Samuel},
      title     = {Benchopt: Reproducible, efficient and collaborative optimization benchmarks},
      year      = {2022},
      booktitle = {NeurIPS},
      url       = {https://arxiv.org/abs/2206.13424}
   }


.. |Test Status| image:: https://github.com/benchopt/benchopt/actions/workflows/test.yml/badge.svg
   :target: https://github.com/benchopt/benchopt/actions/workflows/test.yml
.. |Python 3.10+| image:: https://img.shields.io/badge/python-3.10%2B-blue
   :target: https://www.python.org/downloads/release/python-3100/
.. |Documentation| image:: https://img.shields.io/badge/documentation-latest-blue
   :target: https://benchopt.github.io/dev/
.. |codecov| image:: https://codecov.io/gh/benchopt/benchopt/branch/main/graph/badge.svg
   :target: https://codecov.io/gh/benchopt/benchopt
.. |SWH| image:: https://archive.softwareheritage.org/badge/origin/https://github.com/benchopt/benchopt/
    :target: https://archive.softwareheritage.org/browse/origin/?origin_url=https://github.com/benchopt/benchopt
.. |discord| image:: https://dcbadge.limes.pink/api/server/EA2HGQb7nv?style=flat
   :target: https://discord.gg/EA2HGQb7nv
.. |install-per-months| image:: https://static.pepy.tech/badge/benchopt/month
   :target: https://pepy.tech/project/benchopt

