import warnings
from pathlib import Path

import yaml
import pytest
from unittest.mock import patch

from benchopt.cli.main import run
from benchopt.plotting import _update_legacy_view
from benchopt.plotting.generate_html import get_results
from benchopt.utils.temp_benchmark import temp_benchmark

from benchopt.tests.utils import CaptureCmdOutput


@pytest.mark.parametrize(
    "config, expected_warning",
    [
        (
            """
            plot_configs:
              my-view:
                style:
                  scale: log
            """,
            "has no 'plot_kind' specified",
        ),
        (
            """
            plot_configs:
              my-view:
                plot_kind: not_a_kind
            """,
            "invalid plot_kind",
        ),
        (
            """
            plot_configs:
              my-view:
                plot_kind: objective_curve
                objective_curve_unknown_option: true
            """,
            "has invalid options",
        ),
    ],
    ids=["no_plot_kind", "invalid_plot_kind", "invalid_plot_options"]
)
def test_plot_config_view_validation_warnings(config, expected_warning):
    with temp_benchmark(config=config) as bench:
        with CaptureCmdOutput() as out:
            with pytest.warns(UserWarning, match=expected_warning):
                run(
                    f"{bench.benchmark_dir} -n 1 -r 1 --no-display".split(),
                    standalone_mode=False
                )

        out.check_output("Rendering benchmark results", repetition=1)


def test_plot_config_view_style():
    # The style options of a view are passed as is to the HTML report.
    config = """
    plot_configs:
      my-view:
        plot_kind: objective_curve
        style:
          font_family: serif
          markers: false
    """

    with temp_benchmark(config=config) as bench:
        with CaptureCmdOutput(), warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            with patch("benchopt.plotting.plot_benchmark_html") as html:
                run(
                    f"{bench.benchmark_dir} -n 1 -r 1 --no-display".split(),
                    standalone_mode=False
                )
    assert not any("invalid options" in str(warning.message) for warning in w)
    view = html.call_args.args[2]["plot_configs"]["my-view"]
    assert view["style"] == {"font_family": "serif", "markers": False}


@pytest.mark.parametrize("key", ["plots", "hidden_plots"])
def test_plot_benchmark_invalid_kind_raises(key):
    config = f"""
    {key}:
      - not_a_plot_kind
    """

    with temp_benchmark(config=config) as bench:
        # `run` catches plotting errors and prints them.
        with CaptureCmdOutput(exit=1) as out:
            run(
                f"{bench.benchmark_dir} -n 1 -r 1 --no-display".split(),
                standalone_mode=False
            )
        out.check_output("Invalid plot kind 'not_a_plot_kind'", repetition=1)
        out.check_output(f"in the {bench.name} section", repetition=1)
        out.check_output("config. Available kinds", repetition=1)


def test_hidden_plots():
    # Names are lowercased, so 'BoxPlot' and 'Table' match the plot kinds.
    config = """
    hidden_plots:
      - BoxPlot
      - Table
    """

    with temp_benchmark(config=config) as bench:
        with CaptureCmdOutput():
            with patch("benchopt.plotting.plot_benchmark_html") as html:
                run(
                    f"{bench.benchmark_dir} -n 1 -r 1 --no-display".split(),
                    standalone_mode=False
                )
        plots = html.call_args.args[2]["plots"]
        assert "boxplot" not in plots and "table" not in plots
        assert "objective_curve" in plots


@pytest.mark.parametrize("config, hidden", [
    (None, ["objective_curve", "bar_chart"]),
    # An explicit selection keeps the plots over time.
    ("plots: [objective_curve, boxplot]", ["bar_chart", "table"]),
])
def test_run_once_default_kinds(config, hidden):
    objective = """from benchopt.utils.temp_benchmark import TempObjective

        class Objective(TempObjective):
            sampling_strategy = "run_once"
    """
    with temp_benchmark(objective=objective, config=config) as bench:
        with CaptureCmdOutput():
            with patch("benchopt.plotting.plot_benchmark_html") as html:
                run(
                    f"{bench.benchmark_dir} -r 1 --no-display".split(),
                    standalone_mode=False
                )
            # The results site renders the file with the config it stores.
            fname = html.call_args.args[0]
            results = get_results([fname], Path("."), bench, copy=False)
        plots = html.call_args.args[2]["plots"]
        assert "boxplot" in plots
        assert not set(hidden) & set(plots)
        assert not set(hidden) & set(results[0]["kinds"])


# XXX: remove in benchopt 2.0
@pytest.mark.parametrize("legacy, expected", [
    ({"suboptimal_curve": True},
     {"objective_curve_Y_axis": "Suboptimality"}),
    ({"suboptimal_curve": True, "relative_curve": True},
     {"objective_curve_Y_axis": "Relative Suboptimality"}),
    ({"suboptimal_curve": False, "relative_curve": False},
     {"objective_curve_Y_axis": "Objective"}),
    ({"hidden_curves": ["a", "b"]},
     {"groups": [{"terms": ["a", "b"], "visible": False}]}),
    ({"hidden_curves": []}, {}),
    ({"hidden_curves": ["a"],
      "groups": [{"terms": ["GPU"], "labelled": True}]},
     {"groups": [{"terms": ["a"], "visible": False},
                 {"terms": ["GPU"], "labelled": True}]}),
    ({"scale": "loglog", "with_quantiles": False},
     {"style": {"scale": "loglog", "quantiles": False}}),
    ({"scale": "loglog", "style": {"grid": False}},
     {"style": {"scale": "loglog", "grid": False}}),
])
def test_update_legacy_view(legacy, expected):
    view = {"plot_kind": "objective_curve", **legacy}
    with pytest.warns(FutureWarning, match="deprecated") as record:
        _update_legacy_view("my-view", view)
    assert view == {"plot_kind": "objective_curve", **expected}
    # The warning gives the updated view to paste in the config file.
    assert yaml.safe_load(str(record[0].message).split(":\n", 1)[1]) == {
        "my-view": view
    }

    # An up-to-date view is left as is, without warning.
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        _update_legacy_view("my-view", view)
