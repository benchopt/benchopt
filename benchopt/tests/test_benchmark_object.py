import click
import pytest

from benchopt.utils.temp_benchmark import temp_benchmark


def test_dataset_name_default():
    # When test_dataset_name is None (the default), get_test_dataset_names
    # picks the sole dataset for single-dataset benchmarks, and falls back
    # to 'simulated' when multiple datasets are available.
    only_data = """from benchopt import BaseDataset
    class Dataset(BaseDataset):
        name = "only-data"
    """
    # For a benchmark with a single dataset, test_datset_name is this dataset
    with temp_benchmark(datasets=only_data) as bench:
        assert len(bench.get_dataset_names()) == 1
        assert bench.get_test_dataset_names() == ['only-data']

    # For a benchmark with multiple datasets, default is 'simulated'.
    # temp_benchmark add a simulated dataset by default when passed a dict.
    with temp_benchmark(datasets={'only-data': only_data}) as bench:
        assert len(bench.get_dataset_names()) > 1
        assert bench.get_test_dataset_names() == ['simulated']


def test_component_tag_filters():
    solvers = [
        """from benchopt import BaseSolver
        class Solver(BaseSolver):
            name = "cpu-solver"
            tags = ["easy", "cpu"]
            parameters = {"lr": [0.1, 1.0]}
        """,
        """from benchopt import BaseSolver
        class Solver(BaseSolver):
            name = "gpu-solver"
            tags = ["easy", "GPU"]
            parameters = {"lr": [0.1, 1.0]}
        """,
        """from benchopt import BaseSolver
        class Solver(BaseSolver):
            name = "hard-solver"
            tags = ["hard", "GPU"]
        """,
        """from benchopt import BaseSolver
        class Solver(BaseSolver):
            name = "untagged-solver"
        """,
    ]
    datasets = [
        """from benchopt import BaseDataset
        class Dataset(BaseDataset):
            name = "small-data"
            tags = ["easy", "small"]
        """,
        """from benchopt import BaseDataset
        class Dataset(BaseDataset):
            name = "large-data"
            tags = ["hard", "large"]
        """,
    ]

    with temp_benchmark(solvers=solvers, datasets=datasets) as bench:
        # Simple tag selector (case-insensitive)
        selected = bench.check_solver_patterns(["tag:gpu"])
        assert {solver.name for solver, _ in selected} == {
            "gpu-solver", "hard-solver"
        }

        # Multiple tag selectors combine with OR and deduplicate identical hits
        selected = bench.check_solver_patterns(["tag:cpu", "tag:easy"])
        assert [solver.name for solver, _ in selected] == [
            "cpu-solver", "gpu-solver"
        ]

        # Boolean expressions: and, or, not, parentheses
        selected = bench.check_solver_patterns(["tag:easy and not tag:gpu"])
        assert [solver.name for solver, _ in selected] == ["cpu-solver"]

        selected = bench.check_solver_patterns(["not tag:gpu"])
        assert {solver.name for solver, _ in selected} == {
            "cpu-solver", "untagged-solver"
        }

        selected = bench.check_solver_patterns(
            ["(tag:cpu or tag:hard) and not tag:easy"]
        )
        assert [solver.name for solver, _ in selected] == ["hard-solver"]

        # Mixing tag and name selectors
        selected = bench.check_solver_patterns(["tag:cpu", "hard-solver"])
        assert {solver.name for solver, _ in selected} == {
            "cpu-solver", "hard-solver"
        }

        # Parameter brackets on tag selectors
        selected = bench.check_solver_patterns(["tag:easy[lr=0.1]"])
        assert {solver.name: p for solver, p in selected} == {
            "cpu-solver": {"lr": 0.1},
            "gpu-solver": {"lr": 0.1},
        }

        # Dataset tag selector
        selected = bench.check_dataset_patterns(["tag:easy"])
        assert [dataset.name for dataset, _ in selected] == ["small-data"]

        assert len(bench.check_solver_patterns([])) == 4
        assert len(bench.check_dataset_patterns([])) == 2

        # Valid tags in an expression that matches no solver
        with pytest.raises(click.BadParameter, match="did not match any"):
            bench.check_solver_patterns(["tag:cpu and tag:gpu"])


@pytest.mark.parametrize("component", ["solver", "dataset"])
def test_invalid_component_tag(component):
    with temp_benchmark() as bench:
        check_patterns = getattr(bench, f"check_{component}_patterns")
        with pytest.raises(
                click.BadParameter,
                match=f"Tags .*missing.* did not match any {component}"):
            check_patterns(["tag:missing"])


@pytest.mark.parametrize(
    "expr", [
        "tag:", "tag:easy and", "tag:easy tag:gpu",
        "(tag:easy", "tag:easy and foo",
    ]
)
def test_invalid_tag_expressions(expr):
    solver = """from benchopt import BaseSolver
    class Solver(BaseSolver):
        name = "my-solver"
        tags = ["easy", "gpu"]
    """
    with temp_benchmark(solvers=solver) as bench:
        with pytest.raises(click.BadParameter, match="Invalid tag"):
            bench.check_solver_patterns([expr])


@pytest.mark.parametrize(
    "tags", [
        "None", "('easy',)", "['easy', 1]", "['easy,gpu']",
        "['easy gpu']", "['']",
    ]
)
def test_invalid_component_tags(tags):
    solver = f"""from benchopt import BaseSolver
    class Solver(BaseSolver):
        name = "invalid-tags"
        tags = {tags}
    """
    with temp_benchmark(solvers=solver) as bench:
        with pytest.raises(
                ValueError, match="literal list of"):
            bench.check_solver_patterns(["tag:easy"])


def test_tags_must_be_statically_readable():
    solvers = [
        """from benchopt import BaseSolver
        class Solver(BaseSolver):
            name = "valid-tags"
            tags = ["easy"]
        """,
        """from benchopt import BaseSolver
        failure
        class Solver(BaseSolver):
            name = "computed-tags"
            tags = make_tags()
        """,
    ]
    with temp_benchmark(solvers=solvers) as bench:
        with pytest.raises(ValueError, match="Could not read tags"):
            bench.check_solver_patterns(["tag:easy"])
