:html_theme.sidebar_secondary.remove: true

``Benchopt``
=============

**Compare AI and optimization methods, fairly and reproducibly.**
*Same data, same metrics, every method.*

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

.. raw:: html

   <p class="benchopt-add-title">Compare methods on your data. Or add your own method.</p>

.. tab-set::
    :class: example-tabs

    .. tab-item:: House prices
        :sync: house

        Which method predicts house prices with the smallest error?
        `See the benchmark <https://github.com/benchopt/benchmark_house_prices>`_.

    .. tab-item:: LLM training
        :sync: llm

        Which optimizer trains a small GPT to the lowest loss?
        `Code <https://github.com/benchopt/benchmark_nanogpt>`_ ·
        `Results <https://benchopt.github.io/results/benchmark_nanogpt_benchmark_nanogpt_benchopt_run_2026-02-20_22h18m17.html>`_

    .. tab-item:: Time series
        :sync: ts

        Which foundation model forecasts time series best?
        `See the benchmark <https://github.com/benchopt/benchmark_tsfm>`_.

    .. tab-item:: EEG/EMG challenge
        :sync: bci

        Which submission predicts hand pose from wrist EMG best, on sealed users?
        `Challenge <https://neural-interfaces26.github.io/>`_ ·
        `Leaderboard <https://www.codabench.org/competitions/18482/>`_

.. raw:: html

   <div class="benchopt-add" aria-label="Add your method or your data to an existing benchmark: benchopt runs every method with the same data and metric, and shows how they compare.">

.. raw:: html
   :file: _static/benchopt_add_method.svg

.. raw:: html
   :file: _static/benchopt_add_method_v.svg

.. raw:: html

   </div>


.. _start_project:

Start with your project
-----------------------

Browse :ref:`existing benchmarks <available_benchmarks>` for a starting point
or ideas for your own comparison. When you're ready to try Benchopt on your
project, open your project folder in your coding agent and paste the prompt
below.

.. literalinclude:: start_project_prompt.txt
   :language: none
   :class: agent-prompt

The agent adds the benchopt skill to your project, in ``.agents/skills/``,
and follows it: `see what it will do <https://github.com/benchopt/benchopt/blob/main/benchopt/skills/using-benchopt/create.md>`_.
Without an agent, start from a template and follow :ref:`get_started`.


Beyond your paper
-----------------

The benchmark you build for a paper can also run a competition or become the
reference benchmark of your field.

.. tab-set::
    :class: goal-tabs

    .. tab-item:: :octicon:`person` Compare my method
        :sync: research

        Compare your method with the baselines on the same data and metrics,
        add the datasets you think matter, and get figures for your paper and
        results others can rerun.

        **Example:** the `simulated benchmark
        <https://github.com/soda-inria/crossing-the-validation-crisis/tree/main/simulated>`_
        behind the NeurIPS 2026 paper *Crossing the Validation Crisis*.

        **Start from a template:**
        `ML <https://github.com/benchopt/template_benchmark_ml>`_ |
        `optimization <https://github.com/benchopt/template_benchmark>`_

    .. tab-item:: :octicon:`people` Run a competition
        :sync: competition

        Score every submission with the same code, on hidden test data, and
        rank them on a leaderboard. Participants run the same benchmark locally
        before submitting.

        **Example:** the `EEG/EMG Foundation Challenge 2026
        <https://neural-interfaces26.github.io/>`_, run on Codabench.

        **Start from the** `Codabench template
        <https://github.com/benchopt/template_codabench>`_.

    .. tab-item:: :octicon:`organization` Maintain a reference benchmark
        :sync: reference

        Keep a living comparison for your field: contributors add methods and
        datasets through pull requests, tests check every change, and results
        are published online.

        **Examples:** `L2-regularized logistic regression
        <https://github.com/benchopt/benchmark_logreg_l2>`_,
        `unsupervised domain adaptation
        <https://github.com/scikit-adaptation/skada-bench>`_.

        **Start from a template**
        (`ML <https://github.com/benchopt/template_benchmark_ml>`_ |
        `optimization <https://github.com/benchopt/template_benchmark>`_),
        **then publish results:** see :ref:`publish_benchmark`.

.. raw:: html

   <object class="benchopt-figure benchopt-overview" data="_static/benchopt_overview.svg"
           type="image/svg+xml"
           aria-label="Research, competitions and reference benchmarks all rely on one benchopt benchmark, which produces paper figures, reusable results, leaderboards and a live results site.">
   </object>
   <object class="benchopt-figure benchopt-overview benchopt-overview-v" data="_static/benchopt_overview_v.svg"
           type="image/svg+xml"
           aria-label="Research, competitions and reference benchmarks all rely on one benchopt benchmark, which produces paper figures, reusable results, leaderboards and a live results site.">
   </object>
   <p class="overview-hint">Pick or hover a use to see what it relies on and
   produces, click a box, a tool or an arrow to open its documentation.</p>


Use benchopt
------------

Start small and grow when needed: run one of the :ref:`available_benchmarks`, add your method
as one file, write your own benchmark from a template, then scale it to a
cluster or open it to others.

.. grid:: 2
    :gutter: 1

    .. grid-item-card::
        :link: get_started
        :link-type: ref

        :octicon:`rocket` **Get started**
        ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
        Install benchopt, run an existing benchmark, and write your own
        with minimal working examples

    .. grid-item-card::
        :link: benchmark_workflow
        :link-type: ref

        :octicon:`tools` **Benchmark workflow**
        ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
        Write an ML or optimization benchmark from scratch,
        run it, visualize it, and publish it

    .. grid-item-card::
        :link: user_guide
        :link-type: ref

        :octicon:`book` **User guide**
        ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
        Full documentation of benchopt API and CLI

    .. grid-item-card::
        :link: general_examples
        :link-type: ref

        :octicon:`mortar-board` **Examples**
        ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
        Gallery of use-cases crafted by the benchopt community


.. _faq:

.. Frequently Asked Questions (FAQ) subsection
.. include:: faq.rst

Join the community
------------------

Join benchopt `discord server <https://discord.gg/EA2HGQb7nv>`_ and get in touch with the community!

Feel free to drop a message to get help with running/constructing benchmarks
or (why not) discuss new features to be added and future development directions that benchopt should take.


Citing Benchopt
---------------

Benchopt is a continuous effort to make reproducible and transparent ML and optimization benchmarks.
Join this endeavor! If you use benchopt in a scientific publication, please cite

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


.. it mandatory to keep the toctree here although it doesn't show up in the page
.. when adding/modifying pages, don't forget to update the toctree

.. toctree::
   :maxdepth: 2
   :hidden:
   :includehidden:

   get_started
   benchmark_workflow/index
   user_guide/index
   auto_examples/index
   available_benchmarks
   contrib
   whats_new
