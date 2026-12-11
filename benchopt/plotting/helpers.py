import traceback
from hashlib import md5

import matplotlib.pyplot as plt
import matplotlib

from .base import BasePlot
from .image_utils import _is_array, _array_to_png_src, _arrays_to_gif_src

CMAP = plt.get_cmap('tab20')
COLORS = [CMAP(i) for i in range(CMAP.N)]
COLORS = COLORS[::2] + COLORS[1::2]
MARKERS = {i: v for i, v in enumerate(plt.Line2D.markers)}
MARKERS_STR = {v: i for i, v in MARKERS.items()}


# These plots show the metric along time, one point per method when each
# method is run once.
RUN_ONCE_HIDDEN_KINDS = ("objective_curve", "bar_chart")


def is_run_once(df):
    """Whether every run of the results was fitted once."""
    return (
        "sampling_strategy" in df
        and (df["sampling_strategy"] == "run_once").all()
    )


def get_default_kinds(benchmark, df):
    """Plot kinds shown when the config selects none."""
    kinds = benchmark.get_plot_names()
    if is_run_once(df):
        kinds = [k for k in kinds if k not in RUN_ONCE_HIDDEN_KINDS]
    return kinds


def reset_solver_styles():
    BasePlot._label_dict.clear()


def get_plot_id(benchmark, df):
    hasher = md5()

    # Hash benchmark, dataset, objective and solver names in the benchmark
    hasher.update(benchmark.encode('utf-8'))  # benchmark
    hasher.update(df['dataset_name'].unique()[0].encode('utf-8'))
    hasher.update(df['objective_name'].unique()[0].encode('utf-8'))
    for s in df['solver_name'].unique():
        hasher.update(s.encode('utf-8'))
    max_n_rep = df['idx_rep'].max()
    max_stop_val = df['stop_val'].max()
    min_stop_val = df['stop_val'].min()
    hasher.update(f'{max_n_rep} {max_stop_val} {min_stop_val}'.encode('utf-8'))
    plot_id = hasher.hexdigest()
    return plot_id


def update_plot_data_style(plot_data, plotly=True):
    """Update the color and marker of each trace in the plot data."""
    custom_data = {**plot_data}
    for plot_name in custom_data:
        for key in custom_data[plot_name]:
            if plotly:
                title = custom_data[plot_name][key]["title"]
                title = title.replace('\n', '<br />')
                custom_data[plot_name][key]["title"] = title

                # Convert image arrays to base64 data URIs for HTML embedding.
                if custom_data[plot_name][key].get("type") == "image":
                    for item in custom_data[plot_name][key]["data"]:
                        image = item.get("image")
                        try:
                            if isinstance(image, list) and image and _is_array(
                                    image[0]):
                                item["image"] = _arrays_to_gif_src(image)
                            elif _is_array(image):
                                item["image"] = _array_to_png_src(image)
                            elif image is None:
                                item["image"] = None
                            else:
                                raise ValueError(
                                    f"Incompatible image data: {type(image)}"
                                )
                        except Exception:
                            traceback.print_exc()
                            item["image"] = "__incompatible__"

            data = custom_data[plot_name][key]["data"]
            for idx in range(len(data)):
                if "marker" in data[idx]:
                    marker = data[idx]["marker"]

                    if plotly and isinstance(marker, str):
                        marker = MARKERS_STR[marker]
                    elif not plotly and isinstance(marker, int):
                        marker = MARKERS[marker % len(MARKERS)]

                    custom_data[plot_name][key]["data"][idx]["marker"] = marker

                if "color" in data[idx] and plotly:
                    color = data[idx]["color"]
                    if isinstance(color, str):
                        color = matplotlib.colors.to_rgba(color)
                    color = tuple(
                        int(255*x) if i != 3 else float(x)
                        for i, x in enumerate(color)
                    )
                    custom_data[plot_name][key]["data"][idx]["color"] = \
                        f"rgba{color}"

    return custom_data
