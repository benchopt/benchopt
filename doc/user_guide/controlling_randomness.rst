.. _controlling_randomness:

Reproducibility helpers: seeding and run artifacts
===================================================

Benchopt provides a mechanism to control randomness across runs, solvers,
datasets and repetitions, by producing deterministic and reproducible seeds.
This page explains how the ``get_seed`` method works and how to use it inside
``Objective``, ``Dataset`` and ``Solver`` classes.

Seed helper
-----------

All benchopt base classes provide a ``get_seed``
method, to derive **a deterministic seed from the chosen experiment axes.**

This function returns an integer seed computed deterministically from the
benchmark's global seed and the boolean flags you pass. The seed can then
be used to seed random number generators (*e.g.* ``numpy.random.RandomState``,
or ``torch.manual_seed``) to obtain deterministic pseudo-random streams.

.. code-block:: python

     seed = self.get_seed(use_objective=True, use_dataset=True,
                           use_solver=True, use_repetition=True)

Each argument is a flag which corresponds to an axis of the experiment. Setting the
flag to ``True`` makes the seed vary when this element changes.

- ``use_objective``: seed changes when the objective vary.
- ``use_dataset``: seed changes when the dataset vary.
- ``use_solver``: seed changes when the solver vary.
- ``use_repetition``: seed changes on each the repetition.

The objective, dataset and solver are considered to vary when their name
or parameters change. This means that if you change the parameters of a
solver, it will be considered as a different solver and the seed will change if
``use_solver=True``.

By toggling these flags, you choose which experimental axes cause randomness
to change. By default, the generated seed is independent from the combination
of ``Dataset``, ``Objective``, ``Solver`` and across repetitions.

Examples:

- If you want different randomness per repetition but the same randomness for
  all solvers for a given ``(dataset, objective)`` couple, set
  ``use_solver=False`` and ``use_repetition=True``.
- If you want the same randomness for all repetitions and solvers, set
  ``use_repetition=False`` and ``use_solver=False``.

How seeding is provided
-----------------------

The user may provide a **main seed** to the benchmark via the ``--seed`` flag.
By default, this seed is set to 0, to avoid disrupting caching. This means that
During the benchmark, Benchopt calls ``set_seed`` to combine the main seed with
the components selected by the flags (objective, dataset, solver, repetition).
This produces a unique, reproducible per-run integer seed.
During the benchmark, Benchopt calls ``set_seed`` to combine the main seed with
the components selected by the flags (objective, dataset, solver, repetition).
This produces a unique, reproducible per-run integer seed.

When to call get_seed
---------------------

Call ``get_seed`` **only during execution** of the benchmark, ie. for Solver
from ``set_objective``, for Dataset from ``get_data``, and for Objective from
and ``set_data`` and ``get_objective``.

Do **not** call it at import time or during class definition — at that stage,
the benchmark runner has not yet created the correct runtime context, and the
seed has not been initialized.

.. note::

    During :ref:`benchopt prepare <prepare_datasets>`, only the dataset is
    known. A ``Dataset.prepare`` may therefore only call
    ``get_seed(use_dataset=True)``. Requesting the objective, solver or
    repetition seed raises an error, since these are not defined at preparation
    time. A dataset without ``prepare`` falls back to ``get_data``, which runs as
    the first repetition and may also use ``use_repetition=True``. Use the same
    ``--seed`` for ``prepare`` and ``run`` so the prepared data matches the run.

.. note::

    Do not declare a ``seed`` or ``random_state`` parameter in a component. A
    fixed parameter gives every repetition the same draw, so
    ``--n-repetitions`` only repeats the same result. Call ``get_seed`` instead,
    for instance ``get_seed(use_dataset=True, use_repetition=True)`` to draw a
    new train/test split in each repetition, and set the main seed with
    ``benchopt run --seed``.

Examples
~~~~~~~~

We provide an example for custom ``Objective``, however, the same logic applies for
``Dataset`` and ``Solver`` objects.

.. code-block:: python

    from benchopt import BaseObjective
    import numpy as np

    class Objective(BaseObjective):
        name = "example"

        def get_objective(self):
            # Get a deterministic seed that depends on objective, dataset, solver,
            # and repetition
            seed = self.get_seed(
                use_objective=True,
                use_dataset=True,
                use_solver=False,
                use_repetition=True
            )

            # Use the seed to create a random number generator and generate noise.
            rng = np.random.RandomState(seed)
            noise = rng.randn(*beta.shape)
            return dict(X=self.X, aux_noise=noise)

.. _run_artifacts:

Saving run artifacts
--------------------

All benchopt base classes also provide a ``get_run_output_path`` method that
returns a directory **unique to the current run** (dataset x objective x solver
x repetition). Use it to save per-run artifacts such as intermediate models,
diagnostic plots, or convergence logs.

.. code-block:: python

    class Solver(BaseSolver):
        name = "my-solver"

        def run(self, n_iter):
            # … training loop …
            output_dir = self.get_run_output_path()
            np.save(output_dir / "weights.npy", self.weights)

The directory is created automatically on first call and lives under
``<benchmark>/outputs/<run_name>/<dataset>/<objective>/<solver>/rep_<k>/``.

Like ``get_seed``, this method is available on ``Dataset``, ``Objective``, and
``Solver``, and must be called during execution (not at import time or class
definition). It raises ``RuntimeError`` when called outside of a
``benchopt run`` invocation (e.g. during ``benchopt test``).
