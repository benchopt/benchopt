import pytest
import pandas as pd

from benchopt.plotting.base import BasePlot
from benchopt.plotting.default_plots import BoxPlot
from benchopt.plotting.default_plots import ObjectiveCurvePlot


def _make_df(idx_rep=0, n_steps=5, objective_column='objective_value',
             objective_fn=None, stop_vals=None):
    """Helper: build a single-repetition results DataFrame."""
    if objective_fn is None:
        objective_fn = lambda sv: float(idx_rep + sv)  # noqa
    if stop_vals is None:
        stop_vals = list(range(n_steps))
    rows = [
        {
            'dataset_name': 'd1',
            'objective_name': 'obj1',
            'solver_name': 'solver1',
            'idx_rep': idx_rep,
            'stop_val': stop_val,
            objective_column: objective_fn(stop_val),
            'time': float(i + idx_rep + 1),
        }
        for i, stop_val in enumerate(stop_vals)
    ]
    return pd.DataFrame(rows)


@pytest.mark.parametrize(
    "strategy", ["iteration", "tolerance"],
)
def test_objective_curve_with_different_rep_lengths(strategy):
    objective_column = 'objective_test'
    max_steps = 7
    if strategy == "iteration":
        stop_vals = range(max_steps)
    else:
        stop_vals = [0.95**(max_steps - i) for i in range(max_steps)]

    df = pd.concat([
        _make_df(
            idx_rep=idx_rep,
            n_steps=n_steps,
            objective_column=objective_column,
            objective_fn=lambda sv, r=idx_rep: 42.0 + r,
            stop_vals=list(stop_vals)[:n_steps],
        )
        for idx_rep, n_steps in [(0, 3), (1, 5), (2, max_steps)]
    ], ignore_index=True)

    plot = ObjectiveCurvePlot()
    for x_axis in ['Iteration', 'Time']:
        traces = plot.plot(
            df,
            dataset='d1',
            objective='obj1',
            objective_column=objective_column,
            X_axis=x_axis,
        )

        assert len(traces) == 1
        trace = traces[0]

        if x_axis == 'Time':
            assert 'x_low' in trace
            assert 'x_high' in trace
            assert trace['x'] == [2., 3., 4., 5.5, 6.5, 8., 9.]
        else:
            # Check that all points are presents in the correct order
            assert trace['x'] == list(stop_vals)

        # Forward-filled tails keep the median constant for all iterations
        assert trace['y'] == [43.0] * max_steps


def test_objective_curve_non_numeric_column_returns_empty():
    """plot() must return [] when the objective column is non-numeric."""
    df = _make_df()
    df['objective_label'] = 'some_text'

    plot = ObjectiveCurvePlot()
    traces = plot.plot(
        df,
        dataset='d1',
        objective='obj1',
        objective_column='objective_label',
        X_axis='Iteration',
    )

    assert traces == []


def test_objective_curve_multiple_solvers_independent():
    """Each solver produces its own trace; values are independent."""
    rows = []
    for solver, base in [('A', 0.0), ('B', 100.0)]:
        for idx_rep in range(2):
            for stop_val in range(4):
                rows.append({
                    'dataset_name': 'd1',
                    'objective_name': 'obj1',
                    'solver_name': solver,
                    'idx_rep': idx_rep,
                    'stop_val': stop_val,
                    'objective_value': base + idx_rep,
                    'time': float(stop_val + 1),
                })
    df = pd.DataFrame(rows)

    plot = ObjectiveCurvePlot()
    traces = plot.plot(
        df,
        dataset='d1',
        objective='obj1',
        objective_column='objective_value',
        X_axis='Iteration',
    )

    assert len(traces) == 2
    by_label = {t['label']: t for t in traces}
    # Median of reps 0 and 1 → 0.5 and 100.5
    assert by_label['A']['y'] == [0.5] * 4
    assert by_label['B']['y'] == [100.5] * 4


def test_objective_curve_quantiles_ordered():
    """x_low must be <= x (median) <= x_high at every stop value."""
    df = pd.concat([
        _make_df(idx_rep=r, n_steps=6, objective_fn=lambda sv, r=r: float(r))
        for r in range(5)
    ], ignore_index=True)

    plot = ObjectiveCurvePlot()
    trace = plot.plot(
        df,
        dataset='d1',
        objective='obj1',
        objective_column='objective_value',
        X_axis='Time',
    )[0]

    for low, mid, high in zip(trace['x_low'], trace['x'], trace['x_high']):
        assert low <= mid <= high


@pytest.mark.parametrize("Y_axis, expected", [
    ("Suboptimality", {'A': [3, 1, 0], 'B': [5, 4, 2]}),
    ("Relative Suboptimality", {'A': [1, 1 / 3, 0], 'B': [1, .8, .4]}),
])
def test_objective_curve_suboptimality(Y_axis, expected):
    """The min used for suboptimality is shared across solvers."""
    curves = {'A': [4, 2, 1], 'B': [6, 5, 3]}
    df = pd.concat([
        _make_df(objective_fn=lambda sv, y=y: float(y[sv]), n_steps=3)
        .assign(solver_name=solver)
        for solver, y in curves.items()
    ], ignore_index=True)

    traces = ObjectiveCurvePlot().plot(
        df, dataset='d1', objective='obj1',
        objective_column='objective_value', X_axis='Iteration', Y_axis=Y_axis,
    )
    for t in traces:
        assert t['y'] == pytest.approx(expected[t['label']], abs=1e-8)


# Short names with their hover HTML, as given by `shorten_names`. "Lasso" is
# both a solver and a dataset, and "S" has an empty description.
DESC_DF = pd.DataFrame({
    'solver_name': ['Lasso', 'S'],
    'solver_description': ['solver Lasso', ''],
    'dataset_name': ['Lasso', 'D'],
    'dataset_description': ['dataset Lasso', 'dataset D'],
    'objective_name': ['O', 'O'],
    'obj_description': ['objective O', 'objective O'],
})


def test_scatter_and_options_descriptions():
    # Names get their description implicitly, solver first; an explicit
    # `description` is kept, and plots receive plain option values.
    received = []

    class Plot(BasePlot):
        name = 'scatter'
        type = 'scatter'
        options = {
            'dataset': ...,
            'ref': lambda df: [{'value': 'v', 'description': 'custom'}, 'S'],
        }

        def plot(self, df, dataset, ref):
            received.append((dataset, ref))
            return [
                {'x': [0], 'y': [0], 'label': 'Lasso'},
                {'x': [0], 'y': [0], 'label': 'S'},
                {'x': [0], 'y': [0], 'label': 'D'},
                {'x': [0], 'y': [0], 'label': 'O', 'description': None},
                {'x': [0], 'y': [0], 'label': 'x', 'description': 'custom'},
                {'x': [0], 'y': [0], 'label': 'other'},
            ]

        def get_metadata(self, df, dataset, ref):
            return {'title': 'scatter'}

    plots, options = Plot()._get_all_plots(DESC_DF)
    assert sorted(received) == [
        ('D', 'S'), ('D', 'v'), ('Lasso', 'S'), ('Lasso', 'v')
    ]
    assert options == {
        'dataset': [
            {'value': 'Lasso', 'description': 'solver Lasso'},
            {'value': 'D', 'description': 'dataset D'},
        ],
        'ref': [
            {'value': 'v', 'description': 'custom'},
            {'value': 'S', 'description': None},
        ],
    }
    traces = next(iter(plots.values()))['data']
    assert {t['label']: t['description'] for t in traces} == {
        'Lasso': 'solver Lasso', 'S': None, 'D': 'dataset D', 'O': None,
        'x': 'custom', 'other': None,
    }


def test_scatter_solver_tags():
    # Traces of solvers sharing a base name get it as a tag.
    class Plot(BasePlot):
        name = 'scatter'
        type = 'scatter'
        options = {}

        def plot(self, df):
            return [
                {'x': [0], 'y': [0], 'label': 'S[a=1]', 'tags': ['GPU']},
                {'x': [0], 'y': [0], 'label': 'S[a=2]'},
                {'x': [0], 'y': [0], 'label': 'T'},
            ]

        def get_metadata(self, df):
            return {'title': 'scatter'}

    df = pd.DataFrame({
        'solver_name': ['S[a=1]', 'S[a=2]', 'T'],
        'solver_tag': ['S', 'S', None],
    })
    traces = list(Plot()._get_all_plots(df)[0].values())[0]['data']
    assert [t.get('tags') for t in traces] == [['GPU', 'S'], ['S'], None]

    # Class-level `solver_tags` are appended and deduplicated alongside
    # `solver_tag` and explicit trace tags.
    df['solver_tags'] = [['GPU', 'fast'], ['cpu'], []]
    traces = list(Plot()._get_all_plots(df)[0].values())[0]['data']
    assert [t.get('tags') for t in traces] == [
        ['GPU', 'S', 'fast'], ['S', 'cpu'], None
    ]

    # CSV-loaded string representation of `solver_tags` is also handled.
    df['solver_tags'] = ["['GPU', 'fast']", "['cpu']", "[]"]
    traces = list(Plot()._get_all_plots(df)[0].values())[0]['data']
    assert [t.get('tags') for t in traces] == [
        ['GPU', 'S', 'fast'], ['S', 'cpu'], None
    ]


def test_table_cells_descriptions():
    # String cells naming an object get its description, in any column and
    # through markup; explicit `{value, description}` cells are kept.
    custom = {'value': 'x', 'description': 'custom'}

    class Plot(BasePlot):
        name = 'table'
        type = 'table'
        options = {}

        def plot(self, df):
            return [['Lasso', 1.0], [custom, '**O**'], [3, 'other']]

        def get_metadata(self, df):
            return {'title': 'table', 'columns': ['a', 'b']}

    plots, _ = Plot()._get_all_plots(DESC_DF)
    assert next(iter(plots.values()))['data'] == [
        [{'value': 'Lasso', 'description': 'solver Lasso'}, 1.0],
        [custom, {'value': '**O**', 'description': 'objective O'}],
        [3, 'other'],
    ]


def test_scatter_highlight_tag_matplotlib():
    from benchopt.plotting.generate_matplotlib import get_plot_scatter

    trace = dict(x=[1, 2], y=[1, 2], color="C0", marker="o")
    plot_data = dict(
        title="", xlabel="", ylabel="", highlight=["GPU", "pareto"], data=[
            dict(trace, label="tagged", tags=["GPU"]),
            dict(trace, label="other", tags=["CPU"]),
            dict(trace, label="no_tags"),
            dict(trace, label="frontier", tags=["all"]),
        ]
    )
    fig = get_plot_scatter(plot_data)
    ax = fig.axes[0]
    assert [t.get_text() for t in ax.texts] == ["tagged"]
    assert [line.get_alpha() for line in ax.lines] == [1, .3, .3, 1]
    # The curve tagged 'all' is not in the legend.
    assert [t.get_text() for t in ax.get_legend().get_texts()] == [
        "tagged", "other", "no_tags"
    ]

    plot_data["highlight"] = "all"
    ax = get_plot_scatter(plot_data).axes[0]
    assert [t.get_text() for t in ax.texts] == ["tagged", "other", "no_tags"]

    # A term that is no tag can be part of a label, and a tag only matches
    # tags, even if it is part of a label.
    plot_data["highlight"] = "OTH"
    ax = get_plot_scatter(plot_data).axes[0]
    assert [t.get_text() for t in ax.texts] == ["other"]
    plot_data["data"][1]["label"] = "other_gpu"
    plot_data["highlight"] = "gpu"
    ax = get_plot_scatter(plot_data).axes[0]
    assert [t.get_text() for t in ax.texts] == ["tagged"]

    # A label only matches its curve, even if it is part of another label.
    plot_data["highlight"] = "tagged"
    plot_data["data"][2]["label"] = "tagged_too"
    ax = get_plot_scatter(plot_data).axes[0]
    assert [t.get_text() for t in ax.texts] == ["tagged"]


def test_plot_metadata_style_matplotlib():
    # The `style` metadata applies to the matplotlib figures; unset, they
    # keep their look.
    from benchopt.plotting.generate_matplotlib import (
        get_plot_scatter, get_plot_barchart, get_plot_boxplot
    )

    trace = dict(x=[1, 2], y=[1, 2], color="C0", marker="o", label="S",
                 y_low=[0, 1], y_high=[2, 3])
    plot_data = dict(title="T", xlabel="X", ylabel="Y", data=[trace])
    ax = get_plot_scatter(plot_data).axes[0]
    assert (ax.get_xscale(), ax.get_yscale()) == ("log", "log")
    assert ax.xaxis.get_gridlines()[0].get_visible()
    assert ax.get_title() == "T" and ax.lines[0].get_marker() == "o"
    assert len(ax.collections) == 1
    assert ax.lines[0].get_markevery() == 1

    # At most `max_markers` markers per curve, every 3rd of 25 points here.
    long_trace = dict(x=list(range(25)), y=list(range(25)), color="C0",
                      marker="o", label="S")
    ax = get_plot_scatter(dict(plot_data, data=[long_trace])).axes[0]
    assert ax.lines[0].get_markevery() == 3
    style = dict(max_markers=0)
    ax = get_plot_scatter(dict(plot_data, data=[long_trace], style=style))
    assert ax.axes[0].lines[0].get_markevery() is None

    plot_data["style"] = dict(
        scale="semilog-y", grid=False, title=False, xlabel="new x",
        markers=False, line_width=1, quantiles=False, frame=False,
    )
    ax = get_plot_scatter(plot_data).axes[0]
    assert (ax.get_xscale(), ax.get_yscale()) == ("linear", "log")
    assert not ax.xaxis.get_gridlines()[0].get_visible()
    assert ax.get_title() == "" and ax.get_xlabel() == "new x"
    assert ax.lines[0].get_marker() in ("", "None")
    assert ax.lines[0].get_linewidth() == 1
    assert len(ax.collections) == 0
    assert not ax.spines["left"].get_visible()

    plot_data = dict(title="T", ylabel="Y", data=[
        dict(x=["S"], y=[[1, 2, 3]], label="S", color="C0")
    ], style=dict(scale="linear", title_text="new title"))
    ax = get_plot_boxplot(plot_data).axes[0]
    assert ax.get_title() == "new title" and ax.get_yscale() == "linear"
    plot_data["data"] = [dict(label="S", y=[1, 2], color="C0")]
    plot_data["style"] = dict(points=False)
    ax = get_plot_barchart(plot_data).axes[0]
    assert ax.get_yscale() == "log" and len(ax.collections) == 0

    # 'log', the scale of bars and boxes in the HTML, only applies to y.
    plot_data["style"] = dict(scale="log")
    ax = get_plot_barchart(plot_data).axes[0]
    assert (ax.get_xscale(), ax.get_yscale()) == ("linear", "log")


def test_legacy_plot_metadata_style():
    # Style metadata of older versions are moved to `style`, with a warning,
    # and the `style` returned by the plot takes precedence.
    class Plot(BasePlot):
        name = 'old'
        type = 'boxplot'
        options = {'n': [1, 2]}

        def plot(self, df, n):
            return []

        def get_metadata(self, df, n):
            return {'title': '', 'scale': 'log', 'grid': False,
                    'showfliers': True, 'style': {'grid': True}}

    with pytest.warns(FutureWarning, match="deprecated style") as record:
        plots, _ = Plot()._get_all_plots(pd.DataFrame())
    assert len(record) == 1
    for data in plots.values():
        assert not {'scale', 'grid', 'showfliers'} & set(data)
        assert data['style'] == {
            'scale': 'log', 'grid': True, 'outliers': True
        }


def test_scatter_highlight_empty_trace_matplotlib():
    # A highlighted trace without points is not annotated.
    from benchopt.plotting.generate_matplotlib import get_plot_scatter

    plot_data = dict(title="", xlabel="", ylabel="", highlight="all", data=[
        dict(x=[], y=[], color="C0", marker="o", label="empty"),
        dict(x=[1], y=[1], color="C1", marker="o", label="full"),
    ])
    ax = get_plot_scatter(plot_data).axes[0]
    assert [t.get_text() for t in ax.texts] == ["full"]


@pytest.mark.parametrize("Y_axis", ["Objective", "Suboptimality"])
def test_objective_curve_nan_column(Y_axis):
    """plot() must skip the runs where the objective column is NaN."""
    df = pd.concat([
        _make_df(),
        _make_df().assign(solver_name='solver2', objective_value=float('nan')),
    ], ignore_index=True)

    plot = ObjectiveCurvePlot()
    kwargs = dict(dataset='d1', objective='obj1', X_axis='Time',
                  objective_column='objective_value', Y_axis=Y_axis)
    traces = plot.plot(df, **kwargs)
    assert [t['label'] for t in traces] == ['solver1']

    traces = plot.plot(df.query("solver_name == 'solver2'"), **kwargs)
    assert traces == []


@pytest.mark.parametrize("strategy, X_axis, Y_axis", [
    ("run_once", ["Solver"], ["Objective Metric", "Time"]),
    ("iteration", ["Solver", "Iteration"], ["Time", "Objective Metric"]),
])
def test_boxplot_axes_run_once(strategy, X_axis, Y_axis):
    # Runs fitted once have no iterations, and show the metric first.
    df = _make_df(n_steps=1).assign(sampling_strategy=strategy)
    _, options = BoxPlot()._get_all_plots(df)
    assert [v['value'] for v in options['X_axis']] == X_axis
    assert [v['value'] for v in options['Y_axis']] == Y_axis
