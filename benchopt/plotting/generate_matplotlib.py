import warnings
import traceback

import matplotlib.pyplot as plt
import numpy as np

from .image_utils import _is_array
from .helpers import update_plot_data_style


def get_figures(benchmark, df, output_dir, kinds):
    "Get the matplotlib figures of the avaible custom plots"
    figs = []
    plot_data, _ = benchmark.get_plot_data(df, kinds)
    plot_data = update_plot_data_style(plot_data, plotly=False)
    for plot_name in plot_data.keys():
        if plot_name not in kinds:
            continue
        figs.append(get_plot_figure(plot_data[plot_name], output_dir))
    return figs


def get_plot_figure(plot_datas, output_dir):
    figs = []
    for key, plot_data in plot_datas.items():
        if plot_data["type"] == "scatter":
            fig = get_plot_scatter(plot_data)
        elif plot_data["type"] == "bar_chart":
            fig = get_plot_barchart(plot_data)
        elif plot_data["type"] == "boxplot":
            fig = get_plot_boxplot(plot_data)
        elif plot_data["type"] == "table":
            warnings.warn(
                f"Plot '{key}' (type 'table') cannot be "
                f"rendered with matplotlib; skipping.",
                UserWarning
            )
            continue
        elif plot_data["type"] == "image":
            fig = get_plot_image(plot_data)
        else:
            raise NotImplementedError(
                f"Plot type {plot_data['type']} "
                f"not implemented for matplotlib."
            )
        save_name = output_dir / f"{key}"
        save_name = save_name.with_suffix('.pdf')
        fig.savefig(save_name)
        print(f'Save {key} as: {save_name}')
        figs.append(fig)
    return figs


GRID_STYLES = {"dot": ":", "dash": "--", "solid": "-"}


def _apply_style(fig, ax, plot_data, scale, grid_axis):
    """Apply the `style` metadata of a plot to its figure.

    The options are the ones of the ``Customize plot`` panel of the HTML
    report. Unset, the figure keeps the look of the matplotlib backend.
    """
    style = plot_data.get("style", {})
    scale = style.get("scale", scale)
    if scale in ("loglog", "semilog-x"):
        ax.set_xscale("log")
    if scale in ("loglog", "log", "semilog-y"):
        ax.set_yscale("log")

    if style.get("grid", True):
        ls = GRID_STYLES[style.get("grid_style", "dash")]
        ax.grid(axis=grid_axis, ls=ls, lw=0.5)
    if not style.get("frame", True):
        for spine in ax.spines.values():
            spine.set_visible(False)

    ax.set_title(
        style.get("title_text") or plot_data["title"]
        if style.get("title", True) else "",
        fontsize=style.get("title_size", 14),
    )
    label_size = style.get("label_size", 14)
    ax.set_xlabel(
        style.get("xlabel") or plot_data.get("xlabel", ""), fontsize=label_size
    )
    ax.set_ylabel(
        style.get("ylabel") or plot_data.get("ylabel", ""), fontsize=label_size
    )
    if "tick_size" in style:
        ax.tick_params(labelsize=style["tick_size"])
    if "font_family" in style:
        for text in fig.findobj(plt.Text):
            text.set_family(style["font_family"])
    if style.get("ratio"):
        height = fig.get_figheight()
        fig.set_size_inches(height * style["ratio"], height)
    fig.tight_layout()


def _highlighted(plot_data):
    """The curves labelled by the `highlight` metadata, or None if unset.

    A term is a tag, a label, or part of the label when it is neither, and
    'all' takes every curve. Curves tagged 'all' are never highlighted.
    """
    terms = plot_data.get("highlight") or []
    terms = [terms] if isinstance(terms, str) else terms
    if not terms:
        return None
    terms = [t.lower() for t in terms]
    all_tags = {
        t.lower() for c in plot_data["data"] for t in c.get("tags", [])
    }
    labels = {c["label"].lower() for c in plot_data["data"]}
    highlighted = set()
    for curve_data in plot_data["data"]:
        tags = [t.lower() for t in curve_data.get("tags", [])]
        label = curve_data["label"].lower()
        if "all" not in tags and any(
            t == "all" or t in tags or t == label
            or (t not in all_tags and t not in labels and t in label)
            for t in terms
        ):
            highlighted.add(curve_data["label"])
    return highlighted


def get_plot_scatter(plot_data):
    fig = plt.figure()
    style = plot_data.get("style", {})
    highlighted = _highlighted(plot_data)
    max_markers = style.get("max_markers", 10)
    for curve_data in plot_data["data"]:
        always = "all" in curve_data.get("tags", [])
        markevery = None
        if max_markers:
            markevery = -(-len(curve_data["x"]) // max_markers)
        tagged = highlighted is not None and curve_data["label"] in highlighted
        dimmed = highlighted is not None and not tagged and not always
        plt.plot(
            curve_data["x"], curve_data["y"],
            color=curve_data["color"],
            marker=curve_data["marker"] if style.get("markers", True) else "",
            markersize=style.get("marker_size", 6),
            markevery=markevery,
            linestyle="-" if style.get("lines", True) else "",
            label=None if always else curve_data["label"],
            linewidth=style.get("line_width", 3),
            alpha=.3 if dimmed else 1,
        )
        if tagged and len(curve_data["x"]):
            plt.annotate(
                curve_data["label"],
                (curve_data["x"][-1], curve_data["y"][-1]),
                xytext=(5, 5), textcoords="offset points",
            )

        if not style.get("quantiles", True):
            continue
        if "y_low" in curve_data and "y_high" in curve_data:
            y_low = curve_data["y_low"]
            y_high = curve_data["y_high"]
            plt.fill_between(
                curve_data["x"], y_low, y_high,
                color=curve_data["color"],
                alpha=.3
            )
        elif "x_low" in curve_data and "x_high" in curve_data:
            x_low = curve_data["x_low"]
            x_high = curve_data["x_high"]
            plt.fill_betweenx(
                curve_data["y"], x_low, x_high,
                color=curve_data["color"],
                alpha=.3
            )

    plt.legend(fontsize=14)
    _apply_style(fig, fig.gca(), plot_data, "loglog", "both")

    return fig


def get_plot_barchart(plot_data):
    fig = plt.figure()
    style = plot_data.get("style", {})
    n_bars = len(plot_data["data"])

    step = 1 / (n_bars + 2)
    width = step * style.get("bar_width", 1)
    colors = []

    val_list = []

    for i, bar_data in enumerate(plot_data["data"]):
        colors.append(bar_data["color"])
        val_list.append(bar_data["y"])

    ax = fig.gca()

    for idx in range(n_bars):
        no_cv = np.isnan(val_list[idx]).any()
        xi = (idx+1.5)*step
        height = np.median(val_list[idx])
        edges = colors[idx] if not no_cv else "k"
        ax.bar(
            x=xi, height=height, width=width,
            color=colors[idx], edgecolor=edges
        )
        if no_cv:
            ax.text(
                i, .5, "Did not converge",
                ha="center", va="center", color='k',
                rotation=90, transform=ax.transAxes
            )
        elif style.get("points", True):
            plt.scatter(
                np.ones_like(val_list[idx]) * xi, val_list[idx],
                marker='_', color='k', zorder=10
            )

    ax.set_xticks([(i+1.5)*step for i in range(n_bars)])
    ax.set_xticklabels(
        [data["label"] for data in plot_data["data"]],
        rotation=60
    )
    ax.set_xlim(0, 1)
    _apply_style(fig, ax, {"xlabel": "", **plot_data}, "semilog-y", "y")

    return fig


def get_plot_boxplot(plot_data):
    fig = plt.figure()
    ax = fig.gca()
    style = plot_data.get("style", {})

    # collect the union of all labels (x tick names)
    all_labels = []
    for d in plot_data["data"]:
        for x in d["x"]:
            if x not in all_labels:
                all_labels.append(x)

    for data in plot_data["data"]:
        # all datasets with the same label stack on the *exact* same x
        positions = [all_labels.index(x) for x in data["x"]]

        boxplot = plt.boxplot(
            data["y"],
            positions=positions,
            label=data["label"],
            widths=style.get("box_width", 0.6),
            whis=1.5 if style.get("whiskers", True) else 0,
            patch_artist=True,
            showfliers=style.get("outliers", False),
        )

        color = data["color"]
        for box in boxplot["boxes"]:
            box.set(color=color, linewidth=1, alpha=0.7)
            box.set_facecolor(color)
        for median in boxplot["medians"]:
            median.set(color=color, linewidth=1)
        for whisker in boxplot["whiskers"]:
            whisker.set(color=color, linewidth=1)
        for cap in boxplot["caps"]:
            cap.set(color=color, linewidth=1)

    ax.set_xticks(range(len(all_labels)), all_labels, rotation=45)

    # Plot unique labels in the legend
    handles, labels = ax.get_legend_handles_labels()
    unique = {}
    for handle, label in zip(handles, labels):
        if label and label not in unique:
            unique[label] = handle
    if unique:
        ax.legend(unique.values(), unique.keys())
    _apply_style(fig, ax, {"xlabel": "", **plot_data}, "linear", "y")

    return fig


def get_plot_image(plot_data):
    images = plot_data["data"]
    n = len(images)
    ncols = plot_data.get("ncols", min(n, 3))
    nrows = max(1, (n + ncols - 1) // ncols)

    fig, axes = plt.subplots(nrows, ncols, figsize=(4 * ncols, 4 * nrows),
                             squeeze=False)

    for idx, item in enumerate(images):
        ax = axes[idx // ncols][idx % ncols]
        ax.set_title(item.get("label", ""), fontsize=10)
        ax.axis("off")

        image = item.get("image")
        # List of frames (animated sequence) → use last frame
        if isinstance(image, list) and image and _is_array(image[0]):
            arr = np.asarray(image[-1])
        elif _is_array(image):
            arr = np.asarray(image)
        else:
            arr = None
        try:
            if arr is not None:
                arr = np.clip(arr, 0, 1)
                cmap = "gray" if arr.ndim == 2 else None
                ax.imshow(arr, cmap=cmap, vmin=0, vmax=1)
            elif image is None:
                ax.set_title("")  # Hide everything if no image provided
            else:
                raise ValueError(f"Incompatible image data: {type(image)}")
        except Exception:
            label = item.get("label", "No label").split("\n")[0]
            print(f"\n\nError rendering image '{label}':\n")
            traceback.print_exc()
            ax.text(
                0.5, 0.5, "Incompatible image data",
                ha="center", va="center", fontsize=12
            )
            print('-' * 30 + "\n")

    # Hide unused axes
    for idx in range(n, nrows * ncols):
        axes[idx // ncols][idx % ncols].axis("off")

    fig.suptitle(plot_data.get("title", ""), fontsize=14)
    fig.tight_layout()
    return fig
