import warnings
import yaml
import matplotlib.pyplot as plt

# helpers to manage metadata in the parquet files
from ..results import read_results
from ..results.parquet import get_metadata
from ..results.parquet import update_metadata

from .generate_html import plot_benchmark_html
from .helpers import get_default_kinds
from .generate_matplotlib import get_figures

from ..benchmark import Benchmark
from ..utils.parametrized_name_mixin import sanitize


BACKWARD_COMPAT_PLOTS = {
    "suboptimality_curve": "objective_curve",
    "relative_suboptimality_curve": "objective_curve"
}

ALL_PLOT_OPTIONS = [
    "plot_kind", "table_order", "table_hidden_columns", "groups", "style",
]
# XXX: remove in future version of benchopt
# Options of views and plot metadata of older versions of benchopt, now
# options of the `style`.
LEGACY_STYLE_OPTIONS = {
    "scale": "scale", "with_quantiles": "quantiles", "grid": "grid",
    "box_width": "box_width", "showfliers": "outliers",
}
LEGACY_VIEW_OPTIONS = [
    "suboptimal_curve", "relative_curve", "hidden_curves",
    *LEGACY_STYLE_OPTIONS,
]


def _sanitize_config(config):
    """Flatten a pytree into a list."""
    if isinstance(config, (list, tuple)):
        # Avoid duplicates while preserving order, items can be unhashable
        # like the dicts of `groups`.
        out = []
        for item in map(_sanitize_config, config):
            if item not in out:
                out.append(item)
        return out
    elif isinstance(config, dict):
        return {
            k: _sanitize_config(v) for k, v in config.items()
        }
    else:
        return BACKWARD_COMPAT_PLOTS.get(config, config)


# XXX: remove in future version of benchopt
def _update_legacy_options(options):
    """Update in place a view or plot metadata of an older benchopt.

    The `suboptimal_curve` and `relative_curve` toggles become the
    `objective_curve_Y_axis` option, the `hidden_curves` a group hiding them,
    and the options of `LEGACY_STYLE_OPTIONS` options of the `style`. Return
    the deprecated options found.
    """
    legacy = [k for k in LEGACY_VIEW_OPTIONS if k in options]
    subopt = options.pop("suboptimal_curve", None)
    relative = options.pop("relative_curve", None)
    if ((subopt, relative) != (None, None)
            and options.get("plot_kind") == "objective_curve"):
        options["objective_curve_Y_axis"] = (
            "Relative Suboptimality" if relative
            else "Suboptimality" if subopt else "Objective"
        )
    hidden = options.pop("hidden_curves", None)
    if hidden:
        options["groups"] = [
            {"terms": hidden, "visible": False}, *options.get("groups", [])
        ]
    style = {
        new: options.pop(old) for old, new in LEGACY_STYLE_OPTIONS.items()
        if old in options
    }
    if style:
        options["style"] = {**style, **options.get("style", {})}
    return legacy


# XXX: remove in future version of benchopt
def _update_legacy_view(name, view):
    """Update in place a view of an older benchopt, warning with its new form.
    """
    legacy = _update_legacy_options(view)
    if legacy:
        warnings.warn(
            f"View '{name}' uses the deprecated options {legacy}. Update it "
            "in the plot_configs of the config file to:\n"
            + yaml.safe_dump({name: view}, sort_keys=False), FutureWarning
        )


def _check_view(name, view, plots):
    all_options = ALL_PLOT_OPTIONS
    all_kinds = [plot._get_name() for plot in plots]

    kind = view.get("plot_kind")
    if kind is None:
        warnings.warn(f"View {name} has no 'plot_kind' specified.")
    elif kind not in all_kinds:
        warnings.warn(
            f"View '{name}' has invalid plot_kind '{kind}'. "
            "Valid kinds are:\n-" + "\n-".join(all_kinds)
        )
        return
    else:
        plot = next(plot for plot in plots if plot._get_name() == kind)
        all_options += [f"{kind}_{p}" for p in plot.options]

    all_options = set(all_options)
    mismatched_options = set(view) - all_options
    if mismatched_options:
        warnings.warn(
            f"View '{name}' has invalid options {mismatched_options} for "
            f"plot_kind {kind}. Valid options are:\n-"
            + "\n-".join(sorted(all_options))
        )


def plot_benchmark(fname, benchmark, kinds=None, display=True, plotly=False,
                   html=True, html_template=None):
    """Plot convergence curve and bar chart for a given benchmark.

    Parameters
    ----------
    fname : str
        Name of the file in which the results are saved.
    benchmark : str or Path-like or benchopt.Benchmark object
        Object to represent the benchmark.
    kinds : list of str or None
        List of the plots that will be generated. If None are provided, use the
        config file to choose or default to suboptimality_curve.
    display : bool
        If set to True, display the curves with plt.show.
    plotly : bool
        If set to True, generate figures with plotly if possible and save the
        result as a HTML file.
    html : bool
        If True plot the benchmark in an HTML page. If True, plotly
        is necessarily used.
    html_template : str or Path, optional
        Mako template used to render the HTML result page, instead of the
        default one.

    Returns
    -------
    figs : list
        The matplotlib figures for convergence curve and bar chart
        for each dataset.
    """
    benchmark = Benchmark(benchmark)
    plot_config = get_metadata(fname)
    plot_config = benchmark.get_plot_config(default_config=plot_config)
    plot_config = _sanitize_config(plot_config)
    # XXX: remove in future version of benchopt
    for name, view in plot_config.get("plot_configs", {}).items():
        _update_legacy_view(name, view)
    update_metadata(fname, plot_config)

    if kinds is not None and len(kinds) > 0:
        plot_config["plots"] = kinds

    plots = benchmark.get_plots()
    valid_kinds = [plot._get_name() for plot in plots]

    if "plots" not in plot_config or plot_config["plots"] is None:
        df = read_results(fname)
        plot_config["plots"] = get_default_kinds(benchmark, df)

    plot_config["plots"] = [sanitize(k) for k in plot_config["plots"]]
    hidden = [sanitize(k) for k in plot_config.get("hidden_plots") or []]
    if kinds is None or len(kinds) == 0:
        plot_config["plots"] = [
            k for k in plot_config["plots"] if k not in hidden
        ]

    for kind in [*plot_config["plots"], *hidden]:
        if kind not in valid_kinds:
            raise ValueError(
                f"Invalid plot kind '{kind}' specified in plot config. "
                "This config is either set in the config.yml file in the "
                f"benchmark directory or in the {benchmark.name} section of "
                "global benchopt config. "
                "Available kinds are:\n-" + "\n-".join(valid_kinds)
            )

    for name, view in plot_config.get("plot_configs", {}).items():
        _check_view(name, view, plots)

    if html:
        plot_benchmark_html(
            fname, benchmark, plot_config, display, template=html_template
        )

    else:
        # Load the results.
        df = read_results(fname)

        output_dir = benchmark.get_output_folder()

        figs = []

        kind_figs = get_figures(
            benchmark, df, output_dir, plot_config["plots"]
        )
        figs.extend(kind_figs)

        if display:
            plt.show()
        return figs
