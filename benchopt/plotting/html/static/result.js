const UNDEFINED_COLOR = 'rgba(0.8627, 0.8627, 0.8627)'

/*
 * ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
 * STATE MANAGEMENT
 *
 * The state represent the plot state. It's an object
 * that is stored into the window._state variable.
 *
 * Do not manually update window._state,
 * instead, foreach state modification,
 * you shoud call the setState() function
 * to keep the plot in sync with its state.
 *
 * The state contains the following keys :
 *   - dataset (string),
 *   - objective (string),
 *   - objective_column (string),
 *   - plot_kind (string),
 *   - scale (string)
 *   - groups (array of {terms, visible, labelled, dimmed, color, marker,
 *     dash, width}, by priority; an unset or null value is left to the
 *     next groups, then to the curve's own; the legend hides or shows a
 *     curve with a group of its label)
 *   - style (object, the options of the style panel) and scale, kept for
 *     each plot kind, and set by the plot's `style` metadata on a first
 *     visit
 * ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
 */

/**
 * Update the state and create/update the plot
 * using the new state.
 *
 * @param {Object} partialState
 */
const setState = (partialState) => {
  const plotKindChanged = (
    "plot_kind" in partialState && partialState.plot_kind !== window._state?.plot_kind
  );
  if (plotKindChanged && window._state) {
    visitedStyles[window._state.plot_kind] = window._state.style;
    visitedScales[window._state.plot_kind] = window._state.scale;
  }
  // The scale of the page, for the plots that set none.
  pageScale ??= partialState.scale;

  window._state = {...state(), ...partialState};

  // When changing chart type, apply the scale and style of the last visit of
  // this kind, or its default.
  if (plotKindChanged) {
    if (!("groups" in partialState)) delete window._state.groups;
    window._state.scale = visitedScales[window._state.plot_kind] ?? plotDefaultScale();
    if (!("style" in partialState)) {
      window._state.style = visitedStyles[window._state.plot_kind] ?? plotDefaultStyle();
    }
  }

  renderSidebar();

  /**
   * Hide all containers for the different plots
   */
  ["table", "image", "plot", "plot_with_legend", "legend"].forEach(key => {
    let container = document.getElementById(`${key}_container`);
    hide(container);
  });

  renderGroupSelector();

  if  (isChart('table')) {
    renderTable();
  } else {
    // Pending table-view settings only apply to tables; drop them otherwise.
    tablePendingView = null;
    if (isChart('image')) {
      renderImages();
    } else {
      renderPlot();
    }
  }

};

/**
 * Retrieve the state object from window._state
 *
 * @returns Object
 */
const state = (key = undefined) => {
  if (key) {
    return window._state[key];
  }

  return window._state;
}

/**
 * Mapping between selectors and configuration
*/
const config_mapping = {
  'dataset': 'dataset_selector',
  'objective': 'objective_selector',
  'objective_column': 'objective_column',
  'plot_kind': 'plot_kind',
  'scale': 'change_scale',
  'hidden_curves': '',
  'groups': '',
  'style': '',
};

/*
 * ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
 * PLOT MANAGEMENT
 *
 * Retrieve formatted data for PlotlyJS using state
 * and create/update the plot.
 * ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
 */

/**
 * Create/Update the plot.
 */
const renderPlot = () => {

  // Show and purge the container
  let plot_container = document.getElementById('plot_container');
  let plot_with_legend_container = document.getElementById('plot_with_legend_container');
  Plotly.purge(plot_with_legend_container);
  Plotly.purge(plot_container);
  show(plot_container);

  let div = plot_container;
  if (isChart('scatter')) {
    plot_container.classList.remove('js-plotly-plot');
    // Drop the ratio it had as a figure: show() left nothing else in its style.
    plot_container.removeAttribute('style');
    show(plot_with_legend_container);
    div = plot_with_legend_container;
    renderLegend();
  }

  // Render the plot with PlotlyJS
  const data = getChartData();
  const layout = getLayout();
  Plotly.react(div, data, layout);

  // By default, the figure takes the width of the page and a fixed height.
  // With a ratio set in the style panel, it is the largest figure of this
  // ratio that fits in this box, centered.
  const ratio = state().style.ratio;
  Object.assign(div.style, {
    aspectRatio: ratio ?? '',
    width: ratio ? `calc(var(--fig-height) * ${ratio})` : '',
    height: ratio ? 'auto' : '',
    marginInline: ratio ? 'auto' : '',
  });
  resizeFig(div);
};

/*
 * ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
 * FIGURE SIZE
 *
 * The figure takes the size of its div, which follows the page and the ratio
 * set from the style panel. resizeFig refits Plotly to it.
 * ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
 */

// The div Plotly draws into for the current chart (scatter keeps its legend
// separate, so its plot lives in plot_with_legend_container).
const getPlotDiv = () => document.getElementById(
  isChart('scatter') ? 'plot_with_legend_container' : 'plot_container'
);

const applyLogDtick = (div) => {
  const fl = div._fullLayout;
  if (!fl) return;
  const update = {};
  ['xaxis', 'yaxis'].forEach(name => {
    const ax = fl[name];
    if (!ax || ax.type !== 'log' || !ax.range || !ax._length) return;
    const decades = Math.abs(ax.range[1] - ax.range[0]);
    const dtick = Math.max(1, Math.ceil(decades / Math.max(2, ax._length / 60)));
    if (ax.dtick !== dtick) update[name + '.dtick'] = dtick;
  });
  if (Object.keys(update).length) Plotly.relayout(div, update);
};

// Refit Plotly to the figure box.
const resizeFig = (div) => {
  Plotly.Plots.resize(div).then(() => applyLogDtick(div));
};

// Drag handle on the right edge of `div`, to set its width.
const makeResizeHandle = (div, onResize) => {
  const handle = document.createElement('div');
  handle.className = 'resize-handle';
  handle.addEventListener('pointerdown', (e) => {
    e.preventDefault();
    handle.setPointerCapture(e.pointerId);
    const startX = e.clientX, startW = div.offsetWidth;
    const onMove = (ev) => {
      div.style.width = `${Math.max(200, startW + ev.clientX - startX)}px`;
      onResize(div);
    };
    const onUp = () => {
      handle.removeEventListener('pointermove', onMove);
      handle.removeEventListener('pointerup', onUp);
    };
    handle.addEventListener('pointermove', onMove);
    handle.addEventListener('pointerup', onUp);
  });
  return handle;
};

/**
 * Returns data formatted for Plotly.
 *
 * @returns {Array|*[]}
 */
const getChartData = () => {
  if (isChart('scatter')) {
    return getScatterData();
  } else if (isChart('bar_chart')) {
    return getBarData();
  } else if (isChart('boxplot')) {
    return getBoxplotData();
  }
  throw new Error("Unknown plot kind : " + state().plot_kind);
}

/**
 * Returns layout object according to the plot kind.
 *
 * @returns Object
 */
const getLayout = () => {
  if (isChart('scatter')) {
    return styleLayout(getScatterChartLayout());
  } else if (isChart('bar_chart')) {
    return styleLayout(getBarChartLayout());
  } else if (isChart('boxplot')) {
    return styleLayout(getBoxplotChartLayout());
  }
  throw new Error("Unknown plot kind : " + state().plot_kind);
}

/**
 * Gives the data formatted for plotlyJS bar chart.
 *
 * @returns {array}
 */
const getBarData = () => {
  if (!isAvailable()) return [{type:'bar'}];

  const {x, y, colors, texts} = barDataToArrays();

  // Add bars
  const barData = [{
    type: 'bar',
    x: x,
    y: y,
    marker: {
      color: colors,
    },
    width: state().style.bar_width,
    text: texts,
    textposition: 'inside',
    insidetextanchor: 'middle',
    textangle: '-90',
  }];

  getPlotData().data.forEach(curveData => {
    // Add the individual times of bars with several values
    let nbTimes = curveData.y.length;
    if (nbTimes > 1 && state().style.points) {
      barData.push({
        type: 'scatter',
        x: new Array(nbTimes).fill(curveData.label),
        y: curveData.y,
        marker: {
          color: 'black',
          symbol: 'line-ew-open'
        },
        line: {
          width: 0
        },
      });
    }
  });

  return barData;
};


// The box of `values`, precomputed for Plotly, which cannot hide the
// whiskers, and draws them to the extremes without points: its quartiles,
// computed as Plotly does, whiskers at the furthest values within 1.5 IQR
// or at the box, and the values beyond them, its outliers.
const boxStats = (values, whiskers) => {
  const v = values.filter(Number.isFinite).sort((a, b) => a - b);
  const quantile = (p) => {
    const i = Math.min(Math.max(p * v.length - 0.5, 0), v.length - 1);
    const lo = Math.floor(i);
    return v[lo] + (v[Math.ceil(i)] - v[lo]) * (i - lo);
  };
  const [q1, median, q3] = [0.25, 0.5, 0.75].map(quantile);
  const [low, high] = [q1 - 1.5 * (q3 - q1), q3 + 1.5 * (q3 - q1)];
  const outliers = v.filter(x => x < low || x > high);
  return {
    q1: [q1], median: [median], q3: [q3],
    lowerfence: [whiskers ? v.find(x => x >= low) : q1],
    upperfence: [whiskers ? v.findLast(x => x <= high) : q3],
    // An empty `y` makes Plotly draw no box.
    ...(outliers.length && {y: [outliers]}),
  };
};

const getBoxplotData = () => {
  const boxplotData = [];
  const {outliers, whiskers} = state().style;

  getPlotData().data.forEach(plotData => {
    plotData.x.forEach((label, i) => {
      const values = plotData.y[i];
      boxplotData.push({
        // Precomputed boxes are placed by `x`, not by `name`.
        ...(values.some(Number.isFinite)
          ? {x: [label], ...boxStats(values, whiskers)} : {y: values}),
        name: label,
        type: 'box',
        // A lighter fill, for the median to show over it.
        line: {color: plotData.color},
        fillcolor: pastelColor(plotData.color),
        width: state().style.box_width,
        boxpoints: outliers && 'outliers',
      });
    });
  });

  return boxplotData;
};


const getPlotData = () => {
  let dropdowns = getPlotDropdowns();
  let dropdown_values = dropdowns.map(dropdown => state()[dropdown]);
  let data_key = [state().plot_kind, ...dropdown_values].join('_');
  return window._plots[state().plot_kind][data_key];
}


// `color`, in any CSS format, with its opacity scaled by `alpha`.
const fadeCanvas = document.createElement('canvas').getContext(
  '2d', {willReadFrequently: true}
);
const rgba = (color) => {
  fadeCanvas.clearRect(0, 0, 1, 1);
  fadeCanvas.fillStyle = color;
  fadeCanvas.fillRect(0, 0, 1, 1);
  return fadeCanvas.getImageData(0, 0, 1, 1).data;
};
const fadeColor = (color, alpha) => {
  const [r, g, b, a] = rgba(color);
  return `rgba(${r}, ${g}, ${b}, ${alpha * a / 255})`;
};
// `color` mixed with white, opaque, e.g. to fill a box under its lines.
const pastelColor = (color) => {
  const [r, g, b] = rgba(color).map(c => Math.round(c + 0.6 * (255 - c)));
  return `rgb(${r}, ${g}, ${b})`;
};

// Color of the quantile band of a curve: half transparent, and fading faster
// than its curve, for the band of a dimmed curve not to cover the others.
const bandColor = (color, opacity) => fadeColor(color, 0.5 * opacity ** 2);

/**
 * Gives the data formatted for plotlyJS scatter chart.
 *
 * @returns {array}
 */
const getScatterData = () => {
  // create a list of object to plot in plotly
  const curves = [];
  const labelled = labelledCurves();
  const dimmed = dimmedCurves();
  const style = state().style;

  getPlotData().data.forEach(curveData => {
    label = curveData.label;
    y = curveData.y;
    const look = curveStyle(label);
    // Labelled curves get their label next to their last point.
    const tagged = labelled.includes(label);
    // Dimmed curves fade with their quantiles, through the color of the band:
    // Plotly drops the opacity of the traces of a filled area.
    const opacity = dimmed.includes(label) ? 0.3 : 1;
    if ("y_low" in curveData && "y_high" in curveData && style.quantiles) {
      y_low = curveData.y_low;
      y_high = curveData.y_high;
    }
    else if ("x_low" in curveData && "x_high" in curveData && style.quantiles) {
      x_low = curveData.x_low;
      x_high = curveData.x_high;
    }
    curves.push({
      type: 'scatter',
      name: label,
      mode: [style.lines && 'lines', style.markers && look.symbol !== null && 'markers', tagged && 'text']
        .filter(Boolean).join('+') || 'none',
      text: tagged ? curveData.x.map((_, i) => i === curveData.x.length - 1 ? label : '') : undefined,
      textposition: 'top right',
      opacity: opacity,
      line: {
        color: look.color,
        width: look.width,
        dash: look.dash,
      },
      marker: {
        symbol: look.symbol,
        size: style.marker_size,
        color: look.color,
      },
      legendgroup: label,
      hovertemplate: label + ' <br> (%{x:.3e},%{y:.3e}) <extra></extra>',
      visible: isVisible(label) ? true : 'legendonly',
      x: curveData.x,
      y: y,
    });


    if ("y_low" in curveData && "y_high" in curveData && style.quantiles) {
      curves.push({
        type: 'scatter',
        mode: 'lines',
        showlegend: false,
        line: {
          width: 0,
          color: look.color,
        },
        legendgroup: label,
        hovertemplate: '(%{x:.3e},%{y:.3e}) <extra></extra>',
        visible: isVisible(label) ? true : 'legendonly',
        x: curveData.x,
        y: y_low,
      }, {
        type: 'scatter',
        mode: 'lines',
        showlegend: false,
        fill: 'tonextx',
        fillcolor: bandColor(look.color, opacity),
        line: {
          width: 0,
          color: look.color,
        },
        legendgroup: label,
        hovertemplate: '(%{x:.3e},%{y:.3e}) <extra></extra>',
        visible: isVisible(label) ? true : 'legendonly',
        x: curveData.x,
        y: y_high,
      });
    }
    else if ("x_low" in curveData && "x_high" in curveData && style.quantiles) {
      curves.push({
        type: 'scatter',
        mode: 'lines',
        showlegend: false,
        line: {
          width: 0,
          color: look.color,
        },
        legendgroup: label,
        hovertemplate: '(%{x:.3e},%{y:.3e}) <extra></extra>',
        visible: isVisible(label) ? true : 'legendonly',
        x: x_low,
        y: y,
      }, {
        type: 'scatter',
        mode: 'lines',
        showlegend: false,
        fill: 'tonextx',
        fillcolor: bandColor(look.color, opacity),
        line: {
          width: 0,
          color: look.color,
        },
        legendgroup: label,
        hovertemplate: '(%{x:.3e},%{y:.3e}) <extra></extra>',
        visible: isVisible(label) ? true : 'legendonly',
        x: x_high,
        y: y,
      });
    }
  });

  return curves;
};


/*
 * ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
 * CONFIG MANAGEMENT
 *
 * Configs are used to save particular benchmark results' views.
 *
 * ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
 */

const DEFAULT_CONFIG_OPTIONS = [
  "plot_kind",
  "scale",
];

const setConfig = (config_item) => {
  if (!config_item) {
    return;
  }

  // Retrieve the name of the config.
  let config_name = config_item.textContent;
  // Select on mobile version
  if (config_item.tagName === "SELECT") {
    config_name = config_item.value;
  }

  // Clear all selected views and select the good one.
  setAllViewsToNonActive();
  config_item.classList.add('active');
  // Select on mobile version
  if (config_item.tagName === "SELECT") {
    config_item.value = config_name;
  }

  if (config_name !== "no_selected_view") {
    // Get the updated state
    let config = window.metadata.plot_configs[config_name];
    let update = {};
    // const lims = ['xlim', 'ylim', 'hidden_curves']
    const lims = ['hidden_curves']
    let kind = state().plot_kind;
    if ("plot_kind" in config) {
      kind = config["plot_kind"];
    }
    // Table settings are applied by renderTable, not through the state.
    tablePendingView = ('table_order' in config || 'table_hidden_columns' in config)
      ? {order: config.table_order ?? null, hidden: config.table_hidden_columns ?? []}
      : null;
    for(let key in config){
      if (['table_order', 'table_hidden_columns', 'with_quantiles'].includes(key)) {
        continue;
      }
      const value = config[key];
      if (key in config_mapping) {
        if (config_mapping[key] !== '') {
          div_key = config_mapping[key];
          document.getElementById(div_key).value = value;
        }
      }
      else {
        // Custom parameters which should be related to the current kind
        // and the div prefix is 'change_{kind}_'. Ignore otherwise with
        // a warning in the console.
        if (!key.startsWith(kind)) {
          key = kind + "_" + key;
        }
        div_key = "change_" + key;
        try {
          document.getElementById(div_key).value = value;
        } catch (error) {
          // Element not found, ignore
          console.warn("Unknown config parameter: '" + key + "'");
        }
      }
      update[key] = value;
    }
    // Views from before the groups hide curves one by one.
    if ('hidden_curves' in config) {
      delete update.hidden_curves;
      update.groups ??= config.hidden_curves.map(
        curve => ({terms: [curve], visible: false})
      );
    }
    delete update.style;
    setState(update);

    // The scale and style of a view apply over the defaults of its plot, and
    // its style is relative to them. Views from before the style panel set
    // the quantiles on their own.
    const after = 'scale' in config ? {scale: config.scale} : {};
    if ('style' in config || 'with_quantiles' in config) {
      after.style = 'style' in config ? viewStyle(config.style) : state().style;
      if ('with_quantiles' in config) after.style.quantiles = config.with_quantiles;
    }
    if (Object.keys(after).length) setState(after);
  }
};

const saveView = () => {
  let n_configs = Object.keys(window.metadata.plot_configs).length;

  let config_name = prompt("Config Name", "Config " + n_configs);
  if(config_name === null || config_name === ""){
    return;
  }

  // Retrieve the dropdown menu selected values
  let config = {};
  dropdowns = getPlotDropdowns();
  for(let key of dropdowns) {
    config[key] = state()[key];
  }
  for (let option of DEFAULT_CONFIG_OPTIONS) {
    config[option] = state()[option];
  }
  // Only the style options that differ from the default of the plot.
  const defaultStyle = plotDefaultStyle();
  config.style = Object.fromEntries(Object.entries(state().style).filter(
    ([key, value]) => value !== defaultStyle[key]
  ));
  if (isChart('scatter')) {
    config.groups = getGroups();
  }

  // Persist the table order and hidden columns when viewing a table.
  if (isChart('table')) {
    const order = getTableOrder();
    if (order) {
      config.table_order = order;
    }
    config.table_hidden_columns = [...tableHiddenColumns];
  }

  let noViewAvailableElement = document.getElementById('no_view_available');

  if (noViewAvailableElement) {
    noViewAvailableElement.classList.add('hidden');
  }
  setAllViewsToNonActive();

  // Only add a button if the config does not exist yet:
  if (!(config_name in window.metadata.plot_configs)){
    let viewTabs = document.getElementById("view-tabs");
    let node = document.createElement("span");
    node.innerHTML = config_name;
    node.className = "view border-transparent whitespace-nowrap border-b-2 py-4 px-1 text-sm text-gray-400 hover:text-gray-500 hover:border-gray-300 cursor-pointer active";
    node.onclick = function() {setConfig(node)};
    viewTabs.appendChild(node);

    let option = document.createElement("option");
    option.setAttribute("value", config_name);
    option.innerHTML = config_name;
    let tabs = document.getElementById("tabs");
    tabs.appendChild(option);
    tabs.value = config_name;
  }

  // Add the config in the configs mapping.
  window.metadata.plot_configs[config_name] = config;

  return false;
};

const setAllViewsToNonActive = () => {
  let view_items = document.getElementsByClassName('view');
  for (let i = 0; i < view_items.length; i++) {
     view_items.item(i).classList.remove('active');
  }

  document.getElementById('tabs').value = "no_selected_view";
}

const downloadBlob = (blob, name) => {
  var tempLink = document.createElement("a");
  tempLink.setAttribute('href', URL.createObjectURL(blob));
  tempLink.setAttribute('download', name);
  tempLink.click();
  URL.revokeObjectURL(tempLink.href);

  // To prevent the screen from going up when the user clicks on the button
  return false;
};

const exportConfigs = () => {
  // Construct the yaml export of the config.
  var config_yaml = "plot_configs:\n"

  for(var config_name in window.metadata.plot_configs){
    var config = window.metadata.plot_configs[config_name];
    config_yaml += "  " + config_name + ":\n";
    for(var key in config){
      var value = config[key];
      if (key === 'xlim' || key === 'ylim')
        value = "[" + value + "]";
      else if (value !== null && typeof value === 'object')
        // Arrays/objects (e.g. table_order, hidden columns): JSON is valid YAML.
        value = JSON.stringify(value);
      config_yaml += "    " + key + ": " + value + "\n";
    }
  }

  // Download the resulting yaml file.
  var blob = new Blob([config_yaml], {type: 'text/yaml'});
  return downloadBlob(blob, 'config.yml');
};

const exportHTML = () => {
  var blob = new Blob(
    [document.documentElement.innerHTML],
    {type: 'text/html'}
  );
  return downloadBlob(blob, location.pathname.split("/").pop());
};

const exportLatex = (button) => {
  // Copy the table as displayed by Grid.js to the clipboard as a booktabs
  // LaTeX tabular, so the output matches the current sorting, search filter,
  // visible columns and float precision.
  const columns = Array.from(
    document.querySelectorAll('#table_container .gridjs-th-content'),
    elementToLatex);
  const rows = Array.from(
    document.querySelectorAll('#table_container .gridjs-table tbody tr'),
    tr => Array.from(tr.querySelectorAll('td'), elementToLatex));

  const title = (getPlotData() || {}).title;
  let latex = "% Table generated with benchopt, needs \\usepackage{booktabs}\n";
  if (title) {
    // Caption above the table, kept on a single line.
    latex += "\\begin{table}[h]\n\\centering\n\\caption{";
    latex += escapeLatex(title.replace(/<br\s*\/?>/g, ", "));
    latex += "}\n";
  }
  latex += '\\begin{tabular}{';
  latex += 'l'.repeat(columns.length);
  latex += '}\n\\toprule\n';
  latex += columns.join(' & ');
  latex += ' \\\\\n\\midrule\n';
  latex += rows.map(r => r.join(' & ') + ' \\\\').join('\n');
  latex += '\n\\bottomrule\n\\end{tabular}';
  if (title) latex += "\n\\end{table}";

  // Flash feedback on the button label (the trailing span on the desktop
  // button, the link text itself in the mobile menu).
  const label = button.querySelector('span:last-child') || button;
  const original = label.textContent;
  navigator.clipboard.writeText(latex)
    .then(() => label.textContent = 'Copied!', () => {
      // No clipboard access (e.g. file opened on a phone): show the LaTeX in
      // a text box so it can be copied by hand.
      let area = document.getElementById("table-export-text");
      if (!area) {
        area = document.createElement("textarea");
        area.id = "table-export-text";
        area.readOnly = true;
        area.rows = 10;
        area.className = "w-full mt-2 p-2 font-mono text-xs border border-gray-300 rounded-md";
        area.addEventListener('blur', () => area.remove());
        document.getElementById('table_container').appendChild(area);
      }
      area.value = latex;
      area.focus();
      area.select();
      label.textContent = 'Copy below';
    })
    .then(() => setTimeout(() => label.textContent = original, 2500));
  return false;
};

// svg2pdf lays <tspan>s out on its own and gets them wrong: the exponents of
// the log ticks end up off the page.
const flattenText = (svg) => {
  svg.querySelectorAll('text').forEach(text => {
    // Text nodes in rendering order, with where each one starts in the string.
    const runs = [];
    let index = 0;
    const walk = node => node.childNodes.forEach(child => {
      if (child.nodeType === Node.TEXT_NODE) {
        runs.push({node: child, index: index, parent: node});
        index += child.length;
      } else {
        walk(child);
      }
    });
    walk(text);

    const spans = runs.map(run => {
      const content = run.node.data.replace(/−/g, '-')
        .replace(/​/g, '');
      if (content.trim() === '') return null;

      const at = text.getStartPositionOfChar(run.index);
      const style = getComputedStyle(run.parent);
      const span = svgNode('tspan', {
        x: at.x, y: at.y, fill: style.fill,
        'font-family': style.fontFamily, 'font-size': style.fontSize,
        'font-weight': style.fontWeight, 'font-style': style.fontStyle,
      });
      span.textContent = content;
      return span;
    });

    // The runs carry their own position now, so the anchoring is already done.
    text.setAttribute('text-anchor', 'start');
    text.textContent = '';
    spans.filter(span => span).forEach(span => text.appendChild(span));
  });
};

// jsPDF only knows the standard PDF fonts, so the figures would come out in
// Helvetica instead of the DejaVu Sans they are drawn with.
const DEJAVU_URL =
  'https://cdn.jsdelivr.net/npm/dejavu-fonts-ttf@2.37.3/ttf/DejaVuSans.ttf';
// Private name for the page copy, so the plots on screen keep their font.
const EXPORT_FONT = 'DejaVu Sans Export';
let dejaVuFont = null;
const loadDejaVu = () => {
  dejaVuFont = dejaVuFont || fetch(DEJAVU_URL)
    .then(response => response.blob())
    .then(blob => Promise.all([
      // Base64 without walking the 750kB of glyphs one character at a time.
      new Promise(resolve => {
        const reader = new FileReader();
        reader.onload = () => resolve(reader.result.split(',')[1]);
        reader.readAsDataURL(blob);
      }),
      // Plotly lays the export out with it, or with the browser's fallback
      // font when DejaVu is not installed, and the PDF text then overflows.
      blob.arrayBuffer()
        .then(buffer => new FontFace(EXPORT_FONT, buffer).load())
        .then(face => document.fonts.add(face)),
    ]))
    .then(([base64]) => base64);
  return dejaVuFont;
};
const embedDejaVu = (pdf) => loadDejaVu().then(base64 => {
  pdf.addFileToVFS('DejaVuSans.ttf', base64);
  pdf.addFont('DejaVuSans.ttf', EXPORT_FONT, 'normal');
}).catch(err => console.warn('Falling back to Helvetica:', err));

// Shrink the title to fit in the figure width.
const fitTitle = (layout, width) => {
  const full = layout.title.font.size;
  const ctx = document.createElement('canvas').getContext('2d');
  ctx.font = `${full}px ${layout.font.family}`;
  const lines = String((layout.title || {}).text || '')
    .split(/<br\s*\/?>/).map(line => line.replace(/<[^>]*>/g, ''));
  const widest = Math.max(...lines.map(line => ctx.measureText(line).width));
  const size = Math.min(full, Math.floor(full * (width - 20) / widest));
  return {...layout.title, font: {...(layout.title || {}).font, size: size}};
};

// Write the PDF with jsPDF + svg2pdf.js.
const svgToPDF = (svg, filename, width, height) => {
  // svg2pdf measures text through getBBox, so the SVG has to be rendered:
  // park it off-screen for the conversion.
  svg.style.cssText = 'position:fixed;left:-10000px;top:0';
  document.body.appendChild(svg);

  flattenText(svg);

  // The orientation has to match, jsPDF sorts the format to fit it otherwise.
  const pdf = new window.jspdf.jsPDF({
    unit: 'pt', format: [width, height],
    orientation: width >= height ? 'landscape' : 'portrait',
    putOnlyUsedFonts: true,  // or every export carries the 750kB of DejaVu
  });
  return embedDejaVu(pdf)
    .then(() => pdf.svg(svg, {width: width, height: height, x: 0, y: 0}))
    .then(() => pdf.save(filename + '.pdf'))
    .catch(err => console.error('PDF export failed:', err))
    .then(() => svg.remove());
};

const exportFilename = () => [state().plot_kind,
  ...getPlotDropdowns().map(dropdown => state()[dropdown])].join('_');

const SVG_NS = 'http://www.w3.org/2000/svg';
const svgNode = (tag, attrs) => {
  const node = document.createElementNS(SVG_NS, tag);
  for (const key in attrs) node.setAttribute(key, attrs[key]);
  return node;
};

// The legend is plain HTML, so redraw it as an SVG, reading the position of
// every piece from the live layout: the export then wraps exactly like what
// is on screen, whatever width the resize handle was dragged to.
const legendSVG = () => {
  const all = Array.from(document.querySelectorAll('#plot_legend .curve'),
                         label => label.parentElement);
  // Hidden curves are filtered out
  const hidden = all.filter(
    item => !isVisible(item.querySelector('.curve').dataset.curve));
  hidden.forEach(item => { item.style.display = 'none'; });
  const items = all.filter(item => !hidden.includes(item));
  const bounds = items.map(item => item.getBoundingClientRect());
  const left = Math.min(...bounds.map(b => b.left));
  const top = Math.min(...bounds.map(b => b.top));
  const width = Math.ceil(Math.max(...bounds.map(b => b.right)) - left);
  const height = Math.ceil(Math.max(...bounds.map(b => b.bottom)) - top);

  const svg = svgNode('svg', {
    xmlns: SVG_NS, width: width, height: height,
    viewBox: `0 0 ${width} ${height}`,
  });

  // The HTML legend is left-aligned, the exported one is centred: shift each
  // wrapped row (items sharing a top) by what is left over on its right.
  const rowShift = bounds.map(box => {
    const row = bounds.filter(other => Math.abs(other.top - box.top) < 1);
    return (width - (Math.max(...row.map(b => b.right))
                     - Math.min(...row.map(b => b.left)))) / 2
           - (Math.min(...row.map(b => b.left)) - left);
  });

  items.forEach((item, i) => {
    const box = bounds[i];
    const group = svgNode('g', {transform: `translate(${rowShift[i]}, 0)`});
    const at = el => {
      const rect = el.getBoundingClientRect();
      return {x: rect.left - left, y: rect.top - top,
              w: rect.width, h: rect.height};
    };

    // The curve line, a top border on screen (see createLegendItem).
    const hBar = item.querySelector('div[style*="border-top"]');
    const bar = at(hBar);
    // The stroke straddles y, the border is drawn below it: shift by half.
    const plotStyle = state().style;
    const lineWidth = parseFloat(getComputedStyle(hBar).borderTopWidth);
    if (plotStyle.lines) group.appendChild(svgNode('line', {
      x1: bar.x, x2: bar.x + bar.w,
      y1: bar.y + bar.h / 2, y2: bar.y + bar.h / 2,
      stroke: hBar.dataset.color,
      'stroke-width': lineWidth,
      'stroke-dasharray': DASHES[hBar.dataset.dash] || 'none',
    }));

    // Marker: the path is drawn around (15, 15) of its holder <svg>, so line
    // that point up with the middle of the box the <svg> actually occupies.
    const symbol = item.querySelector(':scope > svg');
    const marker = at(symbol);
    const holder = svgNode('g', {
      transform: `translate(${marker.x + marker.w / 2 - 15}, `
                 + `${marker.y + marker.h / 2 - 15})`,
    });
    Array.from(symbol.children).forEach(
      child => holder.appendChild(child.cloneNode(true)));
    if (symbol.style.visibility !== 'hidden') group.appendChild(holder);

    const label = item.querySelector('.curve');
    const style = getComputedStyle(label);
    const text = svgNode('text', {
      x: at(label).x, y: (box.top + box.bottom) / 2 - top,
      // svg2pdf reads alignment-baseline (or vertical-align) only, it ignores
      // dominant-baseline: with that one the text comes out half a line high.
      'alignment-baseline': 'central',
      'font-family': style.fontFamily, 'font-size': style.fontSize,
      fill: style.color,
    });
    text.textContent = label.dataset.curve;
    group.appendChild(text);

    svg.appendChild(group);
  });

  hidden.forEach(item => { item.style.display = 'flex'; });
  return {svg: svg, width: width, height: height};
};

// Matplotlib's loc='best', roughly: drop the legend in whichever corner of the
// axes holds the fewest visible data points.
const bestLegendCorner = (data, layout) => {
  const corners = [
    {x: 0.98, y: 0.98, xanchor: 'right', yanchor: 'top'},
    {x: 0.02, y: 0.98, xanchor: 'left', yanchor: 'top'},
    {x: 0.98, y: 0.02, xanchor: 'right', yanchor: 'bottom'},
    {x: 0.02, y: 0.02, xanchor: 'left', yanchor: 'bottom'},
  ];

  // Log axes compared in decades, like the plot draws them.
  const scale = axis => axis.type === 'log' ? Math.log10 : (v => v);
  const xs = [], ys = [];
  data.filter(trace => trace.visible === true && trace.x && trace.y)
    .forEach(trace => {
      const x = trace.x.map(scale(layout.xaxis));
      const y = trace.y.map(scale(layout.yaxis));
      x.forEach((xi, i) => {
        if (isFinite(xi) && isFinite(y[i])) { xs.push(xi); ys.push(y[i]); }
      });
    });
  if (xs.length === 0) return corners[0];

  const range = values => values.reduce(
    ([lo, hi], v) => [Math.min(lo, v), Math.max(hi, v)], [Infinity, -Infinity]);
  const [xmin, xmax] = range(xs);
  const [ymin, ymax] = range(ys);
  const norm = (v, lo, hi) => hi > lo ? (v - lo) / (hi - lo) : 0.5;

  const BOX = 0.4;  // share of the axes the legend is assumed to cover
  const crowding = corner => xs.reduce((count, x, i) => {
    const u = norm(x, xmin, xmax), v = norm(ys[i], ymin, ymax);
    const inX = corner.xanchor === 'right' ? u > 1 - BOX : u < BOX;
    const inY = corner.yanchor === 'top' ? v > 1 - BOX : v < BOX;
    return count + (inX && inY ? 1 : 0);
  }, 0);

  return corners.reduce(
    (best, corner) => crowding(corner) < crowding(best) ? corner : best,
    corners[0]);
};

// Dropdown next to the PDF button, listing what the export can contain. The
// arrow sits inside the button, so its click must not trigger the export.
const togglePDFMenu = (event) => {
  event.stopPropagation();
  const menu = event.currentTarget.closest('.pdf-export-btn')
    .querySelector('.pdf-menu');
  menu.style.display = menu.style.display === 'block' ? 'none' : 'block';
  return false;
};

const closePDFMenu = () => {
  hide(document.querySelectorAll('.pdf-menu'));
  return false;
};

document.addEventListener('click', event => {
  if (!event.target.closest('.pdf-export-btn')) closePDFMenu();
});

// kind: 'figure', 'legend' or 'both'. Defaults to legend-on-figure, except
// for charts with no separate legend to add.
const exportPDF = (kind) => {
  closePDFMenu();
  kind = kind || (isChart('scatter') ? 'both' : 'figure');
  const filename = exportFilename()
    + {figure: '', legend: '_legend', both: '_with_legend'}[kind];

  if (kind === 'legend') {
    const legend = legendSVG();
    svgToPDF(legend.svg, filename, legend.width, legend.height);
    return false;
  }

  const plot = getPlotDiv();
  // Scale small plots (e.g. on a phone) up to matplotlib's default width.
  const scale = Math.max(1, 460 / (plot.layout.width || plot.clientWidth));
  const width = scale * (plot.layout.width || plot.clientWidth);
  const height = scale * (plot.layout.height || plot.clientHeight);

  // Render from a figure object, not the div, so the export changes do not
  // affect what's on screen. plot.layout, not getLayout(): it carries what is
  // on screen right now, including the axis ranges and the log dtick.
  const layout = {...plot.layout};
  let data = plot.data;
  if (kind === 'both') {
    // Drop the hidden curves
    data = getChartData().filter(trace => trace.visible !== 'legendonly');
    layout.showlegend = true;
    layout.legend = {
      ...bestLegendCorner(data, layout),
      bgcolor: 'rgba(255, 255, 255, 0.8)',
      bordercolor: '#cccccc', borderwidth: 1,
    };
  }

  // The other fonts map to the standard PDF ones, only DejaVu is embedded.
  const dejaVu = state().style.font_family === STYLE_DEFAULTS.font_family;
  (dejaVu ? loadDejaVu().catch(() => null) : Promise.resolve())
    .then(() => {
      if (dejaVu) layout.font = {...layout.font, family: EXPORT_FONT};
      layout.title = fitTitle(layout, width);
      return Plotly.toImage({data: data, layout: layout},
                            {format: 'svg', width: width, height: height});
    })
    .then(dataUrl => svgToPDF(
      new DOMParser().parseFromString(
        decodeURIComponent(dataUrl.split(',')[1]), 'image/svg+xml')
        .documentElement,
      filename, width, height))
    .catch(err => console.error('PDF export failed:', err));

  return false;
};

/*
 * ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
 * LEFT SIDEBAR MANAGEMENT
 *
 * Functions that control the left sidebar.
 * ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
 */

/**
 * Render sidebar
 */
const renderSidebar = () => {
  renderScaleSelector();
  mapSelectorsToState();
  renderPlotDropdowns();
  renderExportButtons();
  renderStylePanel();
}

// Tables export to LaTeX, everything else to PDF.
const renderExportButtons = () => {
  const isTable = isChart('table');
  const [shown, hidden] = isTable
    ? ['.latex-export-btn', '.pdf-export-btn']
    : ['.pdf-export-btn', '.latex-export-btn'];
  show(document.querySelectorAll(shown));
  hide(document.querySelectorAll(hidden));

  // Only scatter has a legend outside the figure, so it is the only chart with
  // something to choose from.
  (isChart('scatter') ? show : hide)(
    document.querySelectorAll('.pdf-legend-choice'));
  const toggle = document.getElementById('pdf-menu-toggle');
  // Alone, the PDF button rounds on both sides again.
  toggle.parentElement.classList.toggle('no-menu', !isChart('scatter'));
  closePDFMenu();
}

const escapeHTML = (s) => String(s)
  .replace(/&/g, '&amp;').replace(/</g, '&lt;')
  .replace(/>/g, '&gt;').replace(/"/g, '&quot;');

// SVG "info" icon: unlike a text glyph, it stays out of the LaTeX export.
const infoIconHTML = (attrs = '') =>
  `<svg class="param-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor"` +
  ` stroke-width="2" stroke-linecap="round" stroke-linejoin="round"${attrs}>` +
  `<circle cx="12" cy="12" r="10"></circle>` +
  `<line x1="12" y1="16" x2="12" y2="12"></line>` +
  `<line x1="12" y1="8" x2="12.01" y2="8"></line></svg>`;
const descIconHTML = (text) => infoIconHTML(` data-desc="${escapeHTML(text)}"`);

// Selector icons (`data-desc-state` spans) show the same icon as the legend.
document.querySelectorAll('span[data-desc-state]').forEach(span => {
  span.innerHTML = infoIconHTML();
});

// Tooltip HTML of an icon: its own `data-desc`, or for a selector icon
// (`data-desc-state`) the `data-desc` of the selected option.
const descForIcon = (icon) => {
  if (icon.dataset.desc != null) return icon.dataset.desc;
  const key = icon.dataset.descState;
  if (!key) return '';
  const option = document.querySelector(
    `#change_${key} option[value="${CSS.escape(String(state()[key]))}"]`
  );
  return (option && option.dataset.desc) || '';
};

/** Show the shared params tooltip. */
const showDescTooltip = (event, html) => {
  if (!html) return;
  const tip = document.getElementById('params-tooltip');
  tip.innerHTML = html;
  tip.style.display = 'block';
  _moveParamsTooltip(event);
};

/** Hide the shared params tooltip. */
const hideParamsTooltip = () => {
  document.getElementById('params-tooltip').style.display = 'none';
};

// Delegated hover for all icons, as Grid.js re-renders cells on sort/search.
const PARAMS_ICON_SEL = '[data-desc], [data-desc-state]';
document.addEventListener('mouseover', (e) => {
  const icon = e.target.closest?.(PARAMS_ICON_SEL);
  if (icon) showDescTooltip(e, descForIcon(icon));
});
document.addEventListener('mouseout', (e) => {
  if (e.target.closest?.(PARAMS_ICON_SEL)) hideParamsTooltip();
});

const _moveParamsTooltip = (event) => {
  const tip = document.getElementById('params-tooltip');
  if (!tip || tip.style.display !== 'block') return;
  tip.style.left = (event.clientX + 14) + 'px';
  tip.style.top  = (event.clientY - tip.offsetHeight - 8) + 'px';
};

document.addEventListener('mousemove', _moveParamsTooltip);

/**
 * Render Scale selector
 */
const renderScaleSelector = () => {
  // Boxplots and bar charts only have their values on a log scale.
  const isBox = isChart(['boxplot', 'bar_chart']);
  for (const option of document.getElementById('change_scale').options) {
    const shown = option.value === 'linear' || (option.value === 'log') === isBox;
    (shown ? show : hide)(option);
  }
};

// True if any curve in the current plot carries quantile bounds.
const hasQuantiles = () => getPlotData().data.some(
  c => ("y_low" in c && "y_high" in c) || ("x_low" in c && "x_high" in c)
);

const renderPlotDropdowns = () => {
  hide(document.querySelectorAll(`[id$='-custom-params-container']`));
  show(document.querySelectorAll(`#${state().plot_kind}-custom-params-container`), 'block');
  // Hide dropdowns with only one option
  for (let dropdown of document.getElementsByTagName('select')) {
    // Keep view selectors visible in the config container.
    if (dropdown.closest('#config_container')) {
      continue;
    }
    if (dropdown.options.length <= 1) {
      hide(dropdown.parentElement.parentElement);
    }
  }

}

const mapSelectorsToState = () => {
  const currentState = state();
  document.getElementById('plot_kind').value = currentState.plot_kind;
  document.getElementById('change_scale').value = currentState.scale;
};

/*
 * ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
 * TOOLS
 *
 * Various functions to simplify life.
 * ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
 */

// Get the data for a given plot state, indexed by curve names.
const data = (curve = null) => {
  let curves = getPlotData().data.reduce(
    (map, obj) => {map[obj.label] = obj; return map}, {}
  );
  return curve ? curves[curve]: curves;
}

const getPlotDropdowns = () => {
  let kind = state().plot_kind;
  let params = [];
  Object.keys(state()).forEach(key => {
    if (key.startsWith(kind)) {
      params.push(key);
    }
  });
  return params;
}

const getCurves = () => Object.keys(data());

const isChart = chart => {
  if (typeof chart === 'string' || chart instanceof String) {
    chart = [chart]
  }

  let plot_kind = state().plot_kind;
  // If the plot kind is not a default one, check the type of the custom plot in the data.
  if (!["bar_chart", "boxplot", "table", "scatter"].includes(plot_kind)) {
    let custom_data = getPlotData();
    plot_kind = custom_data.type;
  }
  return chart.includes(plot_kind);
}

// A group has a list of terms, each a tag, a solver name or part of one, and
// tells if its curves are visible, labelled and dimmed, and their look.
// Groups are sorted by priority: each value of a curve comes from the first
// group it is in that sets it. Unset, a curve is visible, and labelled or
// dimmed as set by the plot's `highlight` metadata, a term or a list of
// terms: the matching curves are labelled and the others dimmed.
const getGroups = () => state().groups ?? [];
const curveGroup = (curve) => getGroups().find(
  group => inGroup(data(curve), group.terms)
);
const groupValue = (curve, key) => getGroups().find(
  group => group[key] != null && inGroup(data(curve), group.terms)
)?.[key];
const isVisible = curve => groupValue(curve, 'visible') ?? true;
// The look of a curve: what its groups set over its own.
const LOOK_KEYS = ['color', 'marker', 'dash', 'width'];
const curveLook = (curve) => Object.fromEntries(
  LOOK_KEYS.map(k => [k, groupValue(curve, k)]).filter(([, v]) => v != null)
);
const curveStyle = (curve) => {
  const curveData = data(curve);
  const group = curveLook(curve);
  return {
    color: group.color ?? curveData.color,
    // 'none' hides the markers of the group's curves.
    symbol: group.marker === 'none' ? null
      : group.marker ? SYMBOLDEFS[group.marker].n
      : curveData.marker % N_SYMBOLS,
    dash: group.dash ?? 'solid',
    width: group.width ?? state().style.line_width,
  };
};
// Plotly dashes, drawn in the legend with these SVG dash arrays.
const DASHES = {
  solid: '', dash: '9,5', dot: '2,4', dashdot: '9,4,2,4', longdash: '16,6',
};
// Curves tagged 'all', e.g. reference lines, are never in a group.
const groupCurves = () => getCurves().filter(c => !(data(c).tags ?? []).includes('all'));
const selectedCurves = (terms) => groupCurves().filter(
  curve => inGroup(data(curve), terms)
);
const defaultLabelled = () => selectedCurves(
  [getPlotData().highlight ?? []].flat()
);
// The curves with `key` set, by their groups or else by the `list`.
const groupedCurves = (key, list) => groupCurves().filter(
  curve => groupValue(curve, key) ?? list.includes(curve)
);
const labelledCurves = () => groupedCurves('labelled', defaultLabelled());
const dimmedCurves = () => groupedCurves('dimmed', getPlotData().highlight
  ? groupCurves().filter(c => !defaultLabelled().includes(c)) : []
);

// A curve is in the group if a term is one of its tags, its label, or part of
// its label for a term that is neither a tag nor a label, ignoring case. The
// term 'all' takes every curve. Curves tagged 'all' never are.
const inGroup = (curveData, terms) => {
  const allTags = getTags().map(t => t.toLowerCase());
  const labels = getCurves().map(c => c.toLowerCase());
  const tags = (curveData.tags ?? []).map(t => t.toLowerCase());
  const label = curveData.label.toLowerCase();
  return !tags.includes('all') && terms.some(term => {
    term = term.toLowerCase();
    if (term === 'all') return true;
    if (allTags.includes(term)) return tags.includes(term);
    if (labels.includes(term)) return label === term;
    return label.includes(term);
  });
};

// The tags of the current plot's curves, in order of appearance.
const getTags = () => [...new Set(
  getPlotData().data.flatMap(curveData => curveData.tags ?? [])
)].filter(tag => tag !== 'all');

const isSolverAvailable = solver => data(solver) !== null;

const isSmallScreen = () => window.screen.availHeight < 900;

/**
 * Check for each solver
 * if data is available
 *
 * @returns {Boolean}
 */
const isAvailable = () => {
  let isNotAvailable = true;

  getCurves().forEach(solver => {
    if (isSolverAvailable(solver)) {
      isNotAvailable = false;
    }
  });

  return !isNotAvailable;
}

const getMedian = (arr) => {
  const sorted = [...arr].sort((a, b) => a - b);
  let median = null;
  if (sorted.length > 0) {
    const mid = Math.floor(sorted.length / 2);
    median = (sorted.length % 2 === 1) ? sorted[mid] : (sorted[mid - 1] + sorted[mid]) / 2;
  }
  return median;
}

const barDataToArrays = () => {
  const colors = [], texts = [], x = [], y = [];

  getPlotData().data.forEach(plotData => {
    x.push(plotData.label);
    y.push(getMedian(plotData.y));
    const plotText = plotData.text || '';
    colors.push(plotData.color || UNDEFINED_COLOR);
    texts.push(plotText);
  });

  return {x, y, colors, texts}
}

const getScale = () => {
  return _getScale(state().scale)
}

const _getScale = (scale) => {
  switch (scale) {
    case 'loglog':
      return {
        xaxis: 'log',
        yaxis: 'log',
      };
    case 'log': // used for boxplot or barchart
      return {
        xaxis: 'log',
        yaxis: 'log',
      };
    case "semilog-y":
      return {
        xaxis: 'linear',
        yaxis: 'log',
      };
    case "semilog-x":
      return {
        xaxis: 'log',
        yaxis: 'linear',
      };
    case "linear":
      return {
        xaxis: 'linear',
        yaxis: 'linear',
      };
    default:
      console.error('Unknown scale value : ' + state().scale);
  }
}

const MPL_AXIS = {
  showline: true,
  linecolor: 'black',
  linewidth: 1,
  mirror: true,
  ticks: 'outside',
  tickcolor: 'black',
  gridcolor: '#b0b0b0',
  griddash: 'dot',
  gridwidth: 1,
  zeroline: false,
  automargin: true,
  exponentformat: 'power',
  minexponent: 2,
  minor: { ticks: 'outside', ticklen: 4, tickcolor: 'black', showgrid: false },
};
const MPL_LAYOUT = {
  plot_bgcolor: 'white',
  paper_bgcolor: 'white',
  font: { color: 'black' },
};

const TITLE_LINE_HEIGHT = 22 / 17;  // one title line, in font sizes
const TITLE_GAP = 7;                // space left under the title

const axisTitle = (text) => ({ text, standoff: 10 });

// Top margin sized from the title's line count; the title block is centered on
// half of it, hence the 2x. Left/right/bottom are grown by the axes' automargin.
const titleLayout = (text, size) => {
  const lines = String(text).split(/<br\s*\/?>/).length;
  return {
    title: { text, font: { size } },
    margin: {
      l: 5, r: 5, b: 5,
      t: 2 * (TITLE_LINE_HEIGHT * size * lines + TITLE_GAP) - 30,
    },
  };
};

const FONT_FAMILIES = {
  'DejaVu Sans': 'DejaVu Sans, Arial, sans-serif',
  'sans-serif': 'Helvetica, Arial, sans-serif',
  'serif': '"Times New Roman", Times, serif',
  'monospace': '"Courier New", Courier, monospace',
};

// Apply the style options to a layout: font, title, axis labels, ticks, grid.
const styleLayout = (layout) => {
  const style = state().style;
  const title = style.title ? style.title_text || layout.title.text : '';
  const styled = {
    ...layout,
    ...titleLayout(title, style.title_size),
    font: {
      ...layout.font,
      family: FONT_FAMILIES[style.font_family] ?? style.font_family,
    },
  };
  ['x', 'y'].forEach(name => {
    const axis = layout[name + 'axis'];
    const label = style[name + 'label'] || axis.title?.text;
    styled[name + 'axis'] = {
      ...axis,
      title: label
        ? {...axisTitle(label), font: { size: style.label_size }} : undefined,
      // Plotly draws 10^n tick labels 25% bigger than the others (formatLog),
      // so a log axis asks for less to tick at the same size as a linear one.
      tickfont: {
        size: axis.type === 'log' ? style.tick_size / 1.25 : style.tick_size,
      },
      showgrid: style.grid && axis.showgrid !== false,
      griddash: style.grid_style,
      mirror: style.frame,
    };
  });
  return styled;
};

const getBarChartLayout = () => {
  let data = getPlotData();
  const layout = {
    autosize: true,
    modebar: {
      orientation: 'v',
    },
    yaxis: {
      ...MPL_AXIS,
      type: getScale().yaxis,
      title: axisTitle(data["ylabel"]),
    },
    xaxis: {
      ...MPL_AXIS,
      tickangle: -60,
      ticktext: Array(data.data.map(d => d.label)),
      categoryorder: 'trace',
      showgrid: false,  // X axis is text: no vertical gridlines
    },
    showlegend: false,
    title: { text: data["title"] },
    ...MPL_LAYOUT,
  };

  if (isSmallScreen()) {
    layout.dragmode = false;
  }

  // If no data available, plot "Not available"
  if (!isAvailable()) {
    layout.annotations = [{
      xref: 'paper',
      yref: 'paper',
      x: 0.5,
      y: 0.5,
      text: 'Not available',
      showlegend: false,
      showarrow: false,
      font: {
        color: 'black',
        size: 32,
      }
    }];
  }
  return layout;
};

const getBoxplotChartLayout = () => {
  const plot_info = getPlotData()
  const layout = {
    autosize: true,
    modebar: {
      orientation: 'v',
    },
    yaxis: {
      ...MPL_AXIS,
      type: getScale().yaxis,
      title: axisTitle(plot_info["ylabel"]),
    },
    xaxis: {
      ...MPL_AXIS,
      tickangle: (typeof plot_info.data[0].x[0] === "string") ? -60 : 0,
      showgrid: typeof plot_info.data[0].x[0] !== "string",  // hide vertical gridlines for text X axis
    },
    showlegend: false,
    title: { text: plot_info["title"] },
    ...MPL_LAYOUT,
  };

  if (isSmallScreen()) {
    layout.dragmode = false;
  }

  return layout;
};


const getScatterChartLayout = () => {
  let customData = getPlotData();

  const layout = {
    autosize: true,  // Let Plotly handle sizing; CSS controls aspect ratio and min-height
    modebar: {
      orientation: 'v',
    },
    showlegend: false,
    legend: {
      title: {
        text: 'Solvers',
      },
      orientation: 'h',
      xanchor: 'center',
      yanchor: 'top',
      y: -.2,
      x: .5
    },
    xaxis: {
      ...MPL_AXIS,
      type: getScale().xaxis,
      title: axisTitle(customData.xlabel),
      tickangle: 0,
    },
    yaxis: {
      ...MPL_AXIS,
      type: getScale().yaxis,
      title: axisTitle(customData.ylabel),
    },
    title: { text: `${customData.title}` },
    ...MPL_LAYOUT,
  };

  if (isSmallScreen()) {
    layout.dragmode = false;
  }

  if (!isAvailable()) {
    layout.annotations = [{
      xref: 'paper',
      yref: 'paper',
      x: 0.5,
      y: 0.5,
      text: 'Not available',
      showarrow: false,
      font: {
        color: 'black',
        size: 32,
      }
    }];
  };

  return layout;
};


/**
 * Hide an HTML element by applying a none value to its display style property.
 *
 * @param HTMLElements
 */
const hide = HTMLElements => {
  if (HTMLElements instanceof Element) {
    HTMLElements = [HTMLElements]
  }

  HTMLElements.forEach(h => h.style.display = 'none');
};

/**
 * Show an HTML element by applying an initial value to its display style property.
 *
 * @param HTMLElements
 * @param style
 */
const show = (HTMLElements, style = '') => {
  if (HTMLElements instanceof Element) {
    HTMLElements = [HTMLElements]
  }

  HTMLElements.forEach(h => h.style.display = style);
};

/*
 * ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
 * MANAGE HIDDEN CURVES
 *
 * Functions to hide/display and memorize curves which
 * were clicked by user on the legend of the plot.
 * ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
 */
const getCurveFromEvent = event => {
  const text = event.currentTarget.querySelector(':scope > .curve');
  return text ? text.dataset.curve : null;
};

// Set the visibility of curves, by their label, with a group of the label
// moved first, which keeps what it sets besides.
const setVisibility = visibility => {
  const own = group => group.terms.length === 1 && group.terms[0] in visibility;
  const groups = Object.fromEntries(
    getGroups().filter(own).map(group => [group.terms[0], group])
  );
  setState({groups: [
    ...Object.entries(visibility).map(([curve, visible]) => (
      {...(groups[curve] ?? {terms: [curve]}), visible}
    )),
    ...getGroups().filter(group => !own(group)),
  ]});
};

// Show all the curves: groups that only hide or show are dropped.
const purgeHiddenCurves = () => setState({groups: getGroups()
  .filter(group => Object.keys(group).some(k => !['terms', 'visible'].includes(k)))
  .map(group => ({...group, visible: true}))
});

const hideAllCurvesExcept = curve => setVisibility(Object.fromEntries(
  getCurves().map(other => [other, other === curve])
));

const hideCurve = curve => setVisibility({[curve]: false});

const showCurve = curve => setVisibility({[curve]: true});

/**
 * Add or remove curve name from the list of hidden curves.
 *
 * @param {String} curve
 * @returns {void}
 */
const handleCurveClick = curve => {
  if (!isVisible(curve)) {
    showCurve(curve);

    return;
  }

  hideCurve(curve);
};

const handleCurveDoubleClick = curve => {
  // If all curves except one are hidden, so double click should show all curves
  if (getCurves().filter(c => !isVisible(c)).length === getCurves().length - 1) {
    purgeHiddenCurves();

    return;
  }

  hideAllCurvesExcept(curve);
};


/*
 * ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
 * MANAGE IMAGE RENDERING
 * ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
 */

const renderImages = () => {

  // Show and purge the container
  let image_container = document.getElementById('image_container');
  image_container.innerHTML = '';
  show(image_container);

  const plotData = getPlotData();
  if (!plotData || !plotData.data || plotData.data.length === 0) {
    image_container.innerHTML = '<div>No image data available</div>';
    return;
  }

  // Title
  if (plotData.title) {
    const titleEl = document.createElement('h2');
    titleEl.className = 'image-title';
    titleEl.innerText = plotData.title;
    image_container.appendChild(titleEl);
  }

  const ncols = plotData.ncols || Math.min(plotData.data.length, 3);
  const grid = document.createElement('div');
  grid.className = 'image-grid';
  // Columns shrink to fit the page but never exceed 512px.
  grid.style.gridTemplateColumns = `repeat(${ncols}, minmax(0, 512px))`;

  plotData.data.forEach(imgData => {
    const cell = document.createElement('figure');
    cell.className = 'image-cell';
    grid.appendChild(cell);

    // Empty invisible block for grid alignment
    if (imgData.image === null) return;

    if (imgData.image === '__incompatible__') {
      const msg = document.createElement('span');
      msg.className = 'image-incompatible';
      msg.innerText = 'Incompatible image';
      cell.appendChild(msg);
    } else {
      const img = document.createElement('img');
      img.src = imgData.image;
      img.alt = imgData.label || '';
      img.title = 'Click to enlarge';
      img.onclick = () => openImageModal(img, imgData.label);
      cell.appendChild(img);
    }

    if (imgData.label) {
      const labelEl = document.createElement('figcaption');
      labelEl.innerText = imgData.label;
      cell.appendChild(labelEl);
    }
  });

  image_container.appendChild(grid);
};

const openImageModal = (img, label) => {
  const modal = document.getElementById('image-modal');
  const modalImg = modal.querySelector('img');
  modalImg.src = img.src;
  // Upscale to fit the viewport while keeping the aspect ratio
  modalImg.decode().then(() => {
    const ratio = modalImg.naturalWidth / modalImg.naturalHeight;
    modalImg.style.width = `min(90vw, ${80 * ratio}vh)`;
  });
  modal.querySelector('figcaption').innerText = label || '';
  modal.showModal();
};

/*
 * ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
 * MANAGE TABLE RENDERING
 * ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
 */

// Global state for precision
let tableFloatPrecision = 4;

// Grid.js instance for the table plot, keyed by the table identity so that
// switching to another table rebuilds the grid (and resets its sorting),
// while re-rendering the same table (e.g. on precision change) keeps the
// user's current sorting.
let tableGrid = null;
let tableGridKey = null;

// Columns of the current table hidden through the column toggles.
let tableHiddenColumns = new Set();

// Table settings (order + hidden columns) coming from a saved view, applied
// once by the next renderTable build then cleared. Kept out of window._state
// so they don't leak onto other tables shown via the dropdowns.
let tablePendingView = null;

// Order ({column, ascending}) the current table was built with, used as the
// fallback when Grid.js reports a neutral sort (e.g. right after loading a
// view), so re-saving the view keeps that order.
let tableAppliedOrder = null;

const valueToFixed = (value) => {
  if (typeof value === 'number' && !Number.isInteger(value)) {
    return value.toFixed(tableFloatPrecision);
  }
  return value;
}

/*
 * Inline markup for table cells: `**bold**`, `*italic*` and `__underlined__`.
 * They are rendered as HTML in the report and converted to the matching LaTeX
 * commands on export. A cell whose text is a single number, e.g. `**1.234**`,
 * is still handled as a number by the float precision control and the sorting.
 */
const CELL_MARKUP = [
  [/\*\*([^*]+)\*\*/g, 'b'],
  [/__([^_]+)__/g, 'u'],
  [/\*([^*]+)\*/g, 'i'],
];
const LATEX_COMMANDS = {B: 'textbf', I: 'textit', U: 'underline'};

const escapeHtml = (value) => value.replace(
  /[&<>]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;'}[c])
);

// `\*` and `\_` give a literal marker: hide them behind a placeholder while
// the markup is converted, then put them back.
const PLACEHOLDERS = {'*': '\u0000', '_': '\u0001'};
const LITERALS = {'\u0000': '*', '\u0001': '_'};

// Escape the cell content first: only our own markup produces HTML tags.
const markupToHtml = (value) => CELL_MARKUP.reduce(
  (html, [regexp, tag]) => html.replace(regexp, `<${tag}>$1</${tag}>`),
  escapeHtml(value).replace(/\\([*_])/g, (match, c) => PLACEHOLDERS[c])
).replace(/[\u0000\u0001]/g, c => LITERALS[c]);

// Cell text without its markup, used to sort and to format a wrapped number.
const stripMarkup = (value) => CELL_MARKUP.reduce(
  (text, [regexp]) => text.replace(regexp, '$1'),
  String(value).replace(/\\([*_])/g, (match, c) => PLACEHOLDERS[c])
).replace(/[\u0000\u0001]/g, c => LITERALS[c]);

// Value of a cell, unwrapping `{value, description}` cells.
const cellValue = (cell) =>
  cell !== null && typeof cell === 'object' ? cell.value : cell;

// Numeric value of a cell, or null if its text is not a single number.
const cellNumber = (value) => {
  if (typeof value === 'number') return value;
  const text = typeof value === 'string' ? stripMarkup(value).trim() : '';
  return text !== '' && !isNaN(text) ? Number(text) : null;
};

/**
 * Render a cell, applying the float precision to numbers, markup or not.
 */
const formatCell = (value) => {
  if (typeof value !== 'string') return valueToFixed(value);
  const number = cellNumber(value);
  const text = number === null ? value
    : value.replace(stripMarkup(value).trim(), valueToFixed(number));
  return gridjs.html(markupToHtml(text));
};

// Single pass: escaping in several passes would re-escape the braces of the
// `\textbackslash{}` replacements.
const LATEX_ESCAPES = {
  '\\': '\\textbackslash{}', '~': '\\textasciitilde{}',
  '^': '\\textasciicircum{}',
};
const escapeLatex = (value) => value.replace(
  /[\\~^&%$#_{}]/g, c => LATEX_ESCAPES[c] || `\\${c}`
);

// Recurse: Grid.js wraps formatted cells in a <span>, and markup can be
// nested (`**__text__**`).
const nodeToLatex = (node) => {
  if (node.nodeType === Node.TEXT_NODE) return escapeLatex(node.textContent);
  const content = Array.from(node.childNodes, nodeToLatex).join('');
  const command = LATEX_COMMANDS[node.nodeName];
  return command ? `\\${command}{${content}}` : content;
};

/**
 * Convert a rendered cell (or header) to LaTeX, keeping its formatting.
 */
const elementToLatex = (element) => nodeToLatex(element).trim();

/**
 * Compare two cell values, handling both numbers and strings.
 *
 * The result must be -1/0/1, not a difference: Grid.js combines comparator
 * results with a bitwise OR, which truncates fractional values to 0 and
 * would make all close numbers compare as equal.
 */
const compareCells = (a, b) => {
  [a, b] = [cellValue(a), cellValue(b)];
  const [numA, numB] = [cellNumber(a), cellNumber(b)];
  if (numA !== null && numB !== null) {
    return numA > numB ? 1 : numA < numB ? -1 : 0;
  }
  return stripMarkup(a).localeCompare(stripMarkup(b));
}

const sortRows = (plotData, column, ascending) =>
  [...plotData.data].sort((a, b) => {
    const cmp = compareCells(a[column], b[column]);
    return ascending ? cmp : -cmp;
  });

/**
 * Sort the rows for the initial display. A saved view `order`
 * ({column: <name>, ascending: <bool>}) takes precedence; otherwise the
 * `default_order_column` (a column name or index) and `default_order_ascending`
 * metadata keys are used, defaulting to the first column ascending. Grid.js
 * then handles the interactive sorting from this initial order.
 */
const orderTableData = (plotData, order) => {
  let column = 0;
  const orderColumn = plotData.default_order_column;
  if (typeof orderColumn === 'string') {
    const idx = plotData.columns.indexOf(orderColumn);
    column = idx >= 0 ? idx : 0;
  } else if (typeof orderColumn === 'number') {
    column = orderColumn;
  }
  let ascending = plotData.default_order_ascending !== false;

  if (order && order.column != null) {
    const idx = plotData.columns.indexOf(order.column);
    if (idx >= 0) {
      column = idx;
      ascending = order.ascending !== false;
    }
  }

  tableAppliedOrder = {column: plotData.columns[column], ascending};
  return sortRows(plotData, column, ascending);
}

/**
 * Read the current sort (column name + direction) from the Grid.js header, or
 * null when no column is sorted. Grid.js tags the active sort button with
 * `gridjs-sort-asc` / `gridjs-sort-desc`.
 */
const getTableOrder = () => {
  for (const th of document.querySelectorAll('#table_container .gridjs-th')) {
    const btn = th.querySelector('.gridjs-sort');
    if (!btn) continue;
    const name = th.querySelector('.gridjs-th-content')?.textContent.trim();
    if (btn.classList.contains('gridjs-sort-asc')) {
      return {column: name, ascending: true};
    }
    if (btn.classList.contains('gridjs-sort-desc')) {
      return {column: name, ascending: false};
    }
  }
  // Grid.js reports a neutral sort: fall back to the order the table was built
  // with (default or restored from a view).
  return tableAppliedOrder;
}

function renderTable() {

  let table_container = document.getElementById('table_container');
  show(table_container);

  const plotData = getPlotData();
  if (!plotData || !plotData.columns || !plotData.data) {
    table_container.innerHTML = "<div>No data available</div>";
    tableGrid = null;
    tableGridKey = null;
    return;
  }

  const dropdownValues = getPlotDropdowns().map(dropdown => state()[dropdown]);
  const gridKey = [state().plot_kind, ...dropdownValues].join('|');
  if (tableGrid && tableGridKey === gridKey && !tablePendingView) {
    // Same table: refresh in place (e.g. after a precision change), keeping
    // the current sorting. The formatters read the global precision.
    document.getElementById('table-precision-label').innerText =
      `Float Precision: ${tableFloatPrecision}`;
    tableGrid.forceRender();
    return;
  }

  // Grid.js fills the table asynchronously: keep the new card at the previous
  // grid height during a rebuild so the column pills and footer below don't
  // jump around while the rows load.
  const prevGrid = table_container.querySelector('.gridjs-container');
  const prevGridHeight = prevGrid ? prevGrid.offsetHeight : 0;

  table_container.innerHTML = "";

  // Restore the hidden columns / order from a saved view when one is being
  // loaded, otherwise keep the ones set through the column toggles.
  const hidden = tablePendingView && Array.isArray(tablePendingView.hidden)
    ? tablePendingView.hidden : [...tableHiddenColumns];
  const valid = hidden.filter(c => plotData.columns.includes(c));
  // Never hide every column.
  tableHiddenColumns = new Set(
    valid.length < plotData.columns.length ? valid : []
  );
  const orderedData = orderTableData(plotData, tablePendingView && tablePendingView.order);
  tablePendingView = null;

  // Title. Titles are stored with plotly line breaks (<br />).
  if (plotData.title) {
    const titleEl = document.createElement('h2');
    titleEl.className =
      'text-xl text-center text-gray-800 mb-6 whitespace-pre-line';
    titleEl.innerText = plotData.title.replace(/<br\s*\/?>/g, '\n');
    table_container.appendChild(titleEl);
  }

  // Grid.js table with sortable columns and a search bar
  const card = document.createElement("div");
  card.className = "w-full bg-white overflow-hidden mx-auto";

  // A `{value, description}` cell shows its value with a hover icon.
  const tableCell = (cell) => {
    const value = cellValue(cell);
    const desc = cell !== null && typeof cell === 'object' && cell.description;
    return desc
      ? gridjs.html(markupToHtml(String(value)) + descIconHTML(desc))
      : formatCell(value);
  };

  // Grid.js has no initial sort option: the rows are already sorted, so set
  // its sort state directly for the sort arrow to show this order. The
  // `direction` on the column is needed too, as Grid.js resets the direction
  // to it when first rendering a sorted column.
  const sortIndex = plotData.columns.indexOf(tableAppliedOrder.column);
  const sortDirection = tableAppliedOrder.ascending ? 1 : -1;

  const buildColumns = () => plotData.columns.map((name, i) => ({
    name,
    hidden: tableHiddenColumns.has(name),
    sort: i === sortIndex
      ? { compare: compareCells, direction: sortDirection }
      : { compare: compareCells },
    formatter: tableCell,
  }));

  tableGrid = new gridjs.Grid({
    columns: buildColumns(),
    data: orderedData,
    sort: true,
    // Search the value only, not the description HTML.
    search: { selector: (cell) => String(cellValue(cell)) },
  });
  const store = tableGrid.config.store;
  store.dispatch(s => ({...s, sort: {columns: [
    {index: sortIndex, direction: sortDirection, compare: compareCells},
  ]}}));
  if (prevGridHeight) {
    card.style.minHeight = `${prevGridHeight}px`;
    // Grid.js' UMD build never emits 'ready': watch the store status instead.
    const unsubscribe = store.subscribe(s => {
      if (s.status === 3) {  // Grid.js Status.Rendered
        card.style.minHeight = '';
        unsubscribe();
      }
    });
  }
  tableGrid.render(card);
  tableGridKey = gridKey;

  // Pill-shaped toggles to show/hide each column
  const columnsContainer = document.createElement("div");
  columnsContainer.className = "flex items-center flex-wrap px-4 pt-4";

  const columnsLabel = document.createElement("span");
  columnsLabel.innerText = "Columns:";
  columnsLabel.className = "mr-4 text-sm font-medium text-gray-700";
  columnsContainer.appendChild(columnsLabel);

  const setPillStyle = (pill, visible, name) => {
    const base = "inline-flex items-center px-3 py-1 mr-4 mt-1 rounded-full " +
      "text-sm font-medium cursor-pointer transition-all border ";
    if (visible) {
      pill.className = base +
        "border-transparent bg-blue-600 text-white hover:bg-blue-700";
      pill.innerText = `✓ ${name}`;
    } else {
      pill.className = base +
        "border-gray-300 bg-white text-gray-500 hover:bg-gray-100";
      pill.innerText = name;
    }
  };

  plotData.columns.forEach(name => {
    const label = document.createElement("label");
    const visible = !tableHiddenColumns.has(name);

    const checkbox = document.createElement("input");
    checkbox.type = "checkbox";
    checkbox.checked = visible;
    checkbox.className = "sr-only";

    const pill = document.createElement("span");
    setPillStyle(pill, visible, name);
    pill.title = "Show/hide column";

    checkbox.onchange = () => {
      if (checkbox.checked) {
        tableHiddenColumns.delete(name);
      } else if (tableHiddenColumns.size === plotData.columns.length - 1) {
        // Keep at least one column visible
        checkbox.checked = true;
        return;
      } else {
        tableHiddenColumns.add(name);
      }
      // Rebuild the grid from scratch: Grid.js' forceRender keeps the column
      // widths pinned during the first render
      tablePendingView = {order: getTableOrder(), hidden: [...tableHiddenColumns]};
      renderTable();
    };

    label.appendChild(checkbox);
    label.appendChild(pill);
    columnsContainer.appendChild(label);
  });

  // Footer with Precision Controls & Export
  const footerWrapper = document.createElement("div");
  footerWrapper.className = "w-full";

  const footer = document.createElement("div");
  footer.className = "flex justify-between items-center p-4";

  // Precision Controls (Left)
  const precisionContainer = document.createElement("div");
  precisionContainer.className = "flex items-center gap-2 text-sm text-gray-700";

  const createPrecBtn = (text) => {
    const btn = document.createElement("button");
    btn.innerText = text;
    btn.className = "px-3 py-1 border border-gray-300 bg-white rounded cursor-pointer hover:bg-gray-100";
    return btn;
  };

  const btnDec = createPrecBtn("-");
  const btnInc = createPrecBtn("+");
  const labelPrec = document.createElement("span");
  labelPrec.id = "table-precision-label";
  labelPrec.innerText = `Float Precision: ${tableFloatPrecision}`;
  labelPrec.className = "mx-2 px-4";

  btnDec.onclick = () => {
    if (tableFloatPrecision > 0) {
      tableFloatPrecision--;
      renderTable();
    }
  };

  btnInc.onclick = () => {
    tableFloatPrecision++;
    renderTable();
  };

  precisionContainer.appendChild(btnDec);
  precisionContainer.appendChild(labelPrec);
  precisionContainer.appendChild(btnInc);

  table_container.appendChild(card);

  footer.appendChild(precisionContainer);
  footerWrapper.appendChild(columnsContainer);
  footerWrapper.appendChild(footer);
  table_container.appendChild(footerWrapper);
}


/*
 * ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
 * MANAGE PLOT LEGEND
 *
 * We don't use the plotly legend to keep control
 * on the size of the plot.
 * ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
 */

/**
 * Creates the legend at the bottom of the plot.
 */
const renderLegend = () => {

  const container = document.getElementById('legend_container');
  const legend = document.getElementById('plot_legend');
  show(container);

  legend.innerHTML = '';
  // The legend follows the font of the figure, when one is picked.
  const font = state().style.font_family;
  legend.style.fontFamily = font === STYLE_DEFAULTS.font_family
    ? '' : FONT_FAMILIES[font] ?? font;

  // Labelled curves first, then the others, the dimmed and the hidden ones
  // last. Curves tagged 'all', e.g. reference lines, are not in the legend.
  const labelled = labelledCurves();
  const dimmed = dimmedCurves();
  const rank = curve => !isVisible(curve) ? 3 : dimmed.includes(curve) ? 2
    : labelled.includes(curve) ? 0 : 1;
  groupCurves().sort((a, b) => rank(a) - rank(b)).forEach(curve => {
    const item = createLegendItem(curve, curveStyle(curve));
    // The labelled curves are marked with a left border.
    if (labelled.includes(curve)) {
      item.style.borderLeft = '4px solid #2563eb';
    }
    legend.appendChild(item);
  });

  // The labelled curves in the legend header, a link to the groups tab.
  const summary = document.getElementById('legend_group_summary');
  summary.innerHTML = '';
  if (labelled.length) {
    const edit = document.createElement('a');
    edit.href = '#';
    edit.textContent = 'edit';
    edit.className = 'text-blue-600';
    edit.addEventListener('click', event => {
      event.preventDefault();
      stylePanelTab = 'groups';
      toggleStylePanel(true);
      stylePanel.scrollIntoView({block: 'nearest'});
    });
    // The same blue edge as the labelled legend items.
    const swatch = document.createElement('span');
    Object.assign(swatch.style, {
      display: 'inline-block', width: '4px', height: '1em', borderRadius: '2px',
      background: '#2563eb', verticalAlign: '-0.15em', marginRight: '0.4rem',
    });
    summary.append(swatch, `${labelled.length} labelled (`, edit, ')');
  }

  // Width drag handle (the height follows from how the items wrap). Appended
  // last since the loop above starts from an empty legend.
  legend.appendChild(makeResizeHandle(legend, clampLegendWidth));
  legend.style.width = legendWidth;
}

// The group whose box gets the focus back after a re-render, and the one
// whose suggestions are open: their index, null for none.
let groupInputRefocus = null;
let groupSuggestOpen = null;
// Closes the open suggestions.
let closeGroupSuggestions = () => {};

// A tap or click outside a group box closes its suggestions, once it has
// reached its target.
document.addEventListener('click', event => {
  const box = document.querySelectorAll(
    '#group-form-group .group-box'
  )[groupSuggestOpen];
  if (box && !box.contains(event.target)) closeGroupSuggestions();
});

const styled = (tag, style, text) => {
  const el = document.createElement(tag);
  Object.assign(el.style, style);
  if (text !== undefined) el.textContent = text;
  return el;
};

const pill = (text, onClick) => {
  const el = styled('button', {
    fontSize: '0.8rem', borderRadius: '9999px', padding: '0.1rem 0.6rem',
    border: '1px solid #2563eb', background: '#2563eb', color: 'white',
  }, text);
  el.type = 'button';
  el.addEventListener('click', onClick);
  return el;
};

// Whether the screen is small, with the style panel above the plot.
const isMobileLayout = () => !window.matchMedia('(min-width: 1024px)').matches;

// The "Groups" tab of the style panel: a button to add a group, and the
// groups sorted by priority.
const renderGroupSelector = () => {
  const container = document.getElementById('group-form-group');
  // Actions close the suggestions; only typing keeps them open.
  if (groupInputRefocus === null) groupSuggestOpen = null;
  // Only scatter charts apply the groups for now.
  if (!isChart('scatter')) return;
  const groups = getGroups();
  container.innerHTML = '';

  // A new group goes first, for its switches to apply to all its curves.
  const add = document.createElement('button');
  add.type = 'button';
  add.className = 'group-add';
  add.textContent = '+ Add group';
  add.addEventListener('click', event => {
    // Not an outside click: it would take the focus back from the new group.
    event.stopPropagation();
    groupInputRefocus = 0;
    setState({groups: [
      {terms: [], visible: true, labelled: false, dimmed: false,
       color: null, marker: null, dash: null, width: null}, ...groups
    ]});
  });
  const hint = document.createElement('p');
  hint.textContent = groups.length
    ? 'Each setting of a curve comes from the first group that sets it.'
    : 'Add a group to show, label or dim several curves at once.';
  container.append(add, hint, ...groups.map((_, i) => groupCard(groups, i)));

  container.querySelectorAll('.group-box input')[groupInputRefocus]?.focus();
  groupInputRefocus = null;
};

// A group: a box to type its terms, with suggestions, and its switches.
const groupCard = (groups, index) => {
  const group = groups[index];
  const terms = group.terms;
  const setGroups = groups => setState({groups});
  const setGroup = update => setGroups(
    groups.map((other, i) => i === index ? {...group, ...update} : other)
  );
  const setTerms = terms => setGroup({terms});
  // From the keyboard or the suggestions, keep typing after the re-render.
  const typeTerms = terms => { groupInputRefocus = index; setTerms(terms); };
  const card = document.createElement('div');
  card.className = 'group-card';

  // Title, with the buttons to move the group up or down, and to remove it.
  const button = (text, title, onClick) => {
    const el = document.createElement('button');
    el.type = 'button';
    el.textContent = text;
    el.title = title;
    el.addEventListener('click', onClick);
    return el;
  };
  const move = (step, text, title) => {
    const el = button(text, title, () => {
      const moved = [...groups];
      [moved[index], moved[index + step]] = [moved[index + step], group];
      setGroups(moved);
    });
    el.disabled = !groups[index + step];
    return el;
  };
  const tools = document.createElement('span');
  tools.className = 'group-tools';
  tools.append(
    move(-1, '↑', 'Higher priority'), move(1, '↓', 'Lower priority'),
    button('×', 'Remove this group', () => setGroups(
      groups.filter((_, i) => i !== index)
    ))
  );
  const header = styleRow(`Group ${index + 1}`, tools);
  // The number of curves of the group, and of those left by the groups above.
  const selected = selectedCurves(terms);
  const followed = selected.filter(curve => curveGroup(curve) === group);
  header.firstChild.dataset.hint = (
    followed.length < selected.length ? `${followed.length} of ` : ''
  ) + `${selected.length} curve${selected.length === 1 ? '' : 's'}`;
  if (followed.length < selected.length) {
    header.firstChild.title = 'The other curves follow a group above';
  }
  card.appendChild(header);

  // The terms as chips in the box, followed by the text input.
  const wrap = styled('div', {position: 'relative', margin: '0.25rem 0'});
  wrap.className = 'group-box';
  const box = styled('div', {
    display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: '0.2rem',
    background: 'white', borderRadius: '0.25rem', padding: '0.2rem 0.3rem',
    border: '1px solid #d1d5db',
  });
  terms.forEach(term => {
    box.appendChild(
      pill(`${term} ×`, () => setTerms(terms.filter(t => t !== term)))
    );
  });
  const input = styled('input', {
    flex: '1', minWidth: '6rem', border: 'none', outline: 'none',
    fontSize: '0.85rem', padding: '0.1rem',
  });
  input.type = 'text';
  input.placeholder = terms.length ? '' : "Tag, solver name or 'all'";
  box.appendChild(input);
  box.addEventListener('click', () => input.focus());
  wrap.appendChild(box);

  // Suggestions: 'all', the tags and the solvers matching the typed text.
  const suggest = styled('div', {
    position: 'absolute', zIndex: 50, left: 0, right: 0, background: 'white',
    borderRadius: '0.375rem', boxShadow: '0 4px 12px rgba(0,0,0,.25)',
    maxHeight: '16rem', overflowY: 'auto', marginTop: '0.2rem',
  });
  // On small screens, the list pushes the actions down instead of covering
  // them.
  if (isMobileLayout()) {
    Object.assign(suggest.style, {position: 'static', maxHeight: '12rem'});
  }
  // The suggestion picked by Enter, moved with the arrow keys (-1: none).
  let options = [];
  let active = -1;
  const renderSuggestions = () => {
    const typed = input.value.trim().toLowerCase();
    const curves = getCurves().filter(c => !(data(c).tags ?? []).includes('all'));
    options = ['all', ...getTags(), ...curves].filter(
      o => !terms.includes(o) && o.toLowerCase().includes(typed)
    );
    active = Math.min(active, options.length - 1);
    suggest.innerHTML = '';
    options.forEach((option, i) => {
      const item = styled('div', {
        padding: '0.2rem 0.6rem', fontSize: '0.85rem', cursor: 'pointer',
        background: i === active ? '#e5e7eb' : '',
      }, option);
      if (option === 'all' || getTags().includes(option)) {
        item.style.fontWeight = '600';
      }
      item.addEventListener('mouseenter', () => { item.style.background = '#e5e7eb'; });
      item.addEventListener('mouseleave', () => {
        item.style.background = i === active ? '#e5e7eb' : '';
      });
      // Keep the focus in the box, so that the suggestions stay open.
      item.addEventListener('mousedown', event => event.preventDefault());
      // On small screens, close the list to uncover the actions.
      item.addEventListener('click', () => {
        if (isMobileLayout()) {
          groupSuggestOpen = null;
          setTerms([...terms, option]);
        } else {
          typeTerms([...terms, option]);
        }
      });
      suggest.appendChild(item);
    });
    suggest.children[active]?.scrollIntoView({block: 'nearest'});
    (groupSuggestOpen === index && options.length ? show : hide)(suggest);
  };
  wrap.appendChild(suggest);
  card.appendChild(wrap);
  // Closing on a click rather than on blur keeps the layout still until the
  // tap reaches its target.
  const close = () => {
    groupSuggestOpen = null;
    input.blur();
    renderSuggestions();
  };
  const open = () => {
    // Only one list of suggestions at a time.
    if (groupSuggestOpen !== index) closeGroupSuggestions();
    groupSuggestOpen = index;
    closeGroupSuggestions = close;
    renderSuggestions();
  };

  // The legend items matching the typed text get a ring, as a preview.
  const preview = () => {
    const typed = input.value.trim();
    document.querySelectorAll('#plot_legend .curve').forEach(text => {
      const match = typed && inGroup(data(text.dataset.curve), [typed]);
      text.parentElement.style.boxShadow = match ? '0 0 0 2px #2563eb' : '';
    });
  };
  input.addEventListener('focus', open);
  input.addEventListener('input', () => { active = -1; renderSuggestions(); preview(); });
  input.addEventListener('keydown', event => {
    // Enter adds the selected suggestion, else the typed text.
    const term = active >= 0 ? options[active] : input.value.trim();
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault();
      const step = event.key === 'ArrowDown' ? 1 : -1;
      active = Math.max(-1, Math.min(options.length - 1, active + step));
      open();
    } else if (event.key === 'Enter' && term && !terms.includes(term)) {
      typeTerms([...terms, term]);
    } else if (event.key === 'Backspace' && !input.value && terms.length) {
      typeTerms(terms.slice(0, -1));
    } else if (event.key === 'Escape') {
      active = -1;
      if (input.value) {
        input.value = '';
        preview();
      } else {
        groupSuggestOpen = null;
      }
      renderSuggestions();
    }
  });

  ['visible', 'labelled', 'dimmed'].forEach(key => {
    const label = key[0].toUpperCase() + key.slice(1);
    const toggle = document.createElement('input');
    toggle.type = 'checkbox';
    toggle.checked = group[key] ?? false;
    // Unset, e.g. in a group of the legend: left to the next groups.
    toggle.indeterminate = group[key] == null;
    toggle.setAttribute('aria-label', label);
    toggle.addEventListener('change', () => setGroup({[key]: toggle.checked}));
    card.appendChild(styleRow(label, styleSwitch(toggle)));
  });

  // The look of the curves; 'default' (null) keeps each curve's own.
  const select = (key, label, options) => {
    const input = document.createElement('select');
    ['default', ...options].forEach(o => input.add(new Option(o)));
    input.value = group[key] ?? 'default';
    input.setAttribute('aria-label', label);
    input.addEventListener('change', () => setGroup({
      [key]: input.value === 'default' ? null : input.value
    }));
    card.appendChild(styleRow(label, input));
  };
  select('marker', 'Marker', ['none', ...Object.keys(SYMBOLDEFS)]);
  select('dash', 'Line style', Object.keys(DASHES));

  const width = document.createElement('input');
  width.type = 'number';
  Object.assign(width, {min: 0.5, step: 0.5, placeholder: 'default'});
  width.value = group.width ?? '';
  width.setAttribute('aria-label', 'Line width');
  width.addEventListener('change', () => setGroup({
    width: width.value === '' ? null : Number(width.value)
  }));
  card.appendChild(styleRow('Line width', width));

  const color = document.createElement('input');
  color.type = 'color';
  color.value = group.color ?? '#000000';
  color.setAttribute('aria-label', 'Color');
  color.addEventListener('change', () => setGroup({color: color.value}));
  const colorControl = styled('span', {display: 'flex', gap: '0.3rem'});
  colorControl.appendChild(color);
  if (group.color) {
    colorControl.appendChild(button('×', 'Back to the curve colors',
      () => setGroup({color: null})));
  } else {
    color.title = 'The curves keep their colors until one is picked';
    color.style.opacity = 0.4;
  }
  card.appendChild(styleRow('Color', colorControl));

  renderSuggestions();
  return card;
};

// Width the user dragged the legend to ('' until they do).
let legendWidth = '';

// The legend never gets wider than the column holding it.
const clampLegendWidth = (legend) => {
  const max = legend.parentElement.clientWidth;
  if (legend.offsetWidth > max) legend.style.width = `${max}px`;
  legendWidth = legend.style.width;
};

/**
 * Creates a legend item which contains the curve name,
 * the curve marker as an SVG and an horizontal bar with
 * the curve color.
 *
 * @param {String} curve
 * @param {Object} look, the color, symbol, dash and width of curveStyle()
 * @returns {HTMLElement}
 */
const createLegendItem = (curve, {color, symbol: symbolNumber, dash, width}) => {
  // Create item container
  const item = document.createElement('div');
  item.style.display = 'flex';
  item.style.flexDirection = 'row';
  item.style.alignItems = 'center';
  item.style.position = 'relative';
  item.style.cursor = 'pointer';
  item.className = 'bg-white py-1 px-4 shadow-sm mt-2 rounded'

  if (!isVisible(curve)) {
    item.style.opacity = 0.5;
  }

  // Click on a curve in the legend
  item.addEventListener('click', event => {
    curve = getCurveFromEvent(event);

    if (!getCurves().includes(curve)) {
      console.error('An invalid curve has been handled during the click event.');

      return;
    }

    // In javascript we must simulate double click.
    // So first click is handled and kept in memory (window.clickedCurve)
    // during 500ms, if nothing else happen timeout will execute
    // single click function. However, if an other click happen during this
    // 500ms, it clears the timeout and execute the double click function.
    if (!window.clickedCurve) {
      window.clickedCurve = curve;

      // Timeout will execute single click function after 500ms
      window.clickedTimeout = setTimeout(() => {
        window.clickedCurve = null;

        handleCurveClick(curve);
      }, 500);
    } else if (window.clickedCurve === curve) {
      clearTimeout(window.clickedTimeout);
      window.clickedCurve = null;
      handleCurveDoubleClick(curve);
    }
  });

  // Hovering a legend item brings its curve forward and dims the others.
  item.addEventListener('mouseenter', () => {
    const div = getPlotDiv();
    const opacity = trace => trace.legendgroup === curve ? 1 : 0.15;
    Plotly.restyle(div, {
      opacity: div.data.map(opacity),
      fillcolor: div.data.map(trace => trace.fill
        ? bandColor(trace.line.color, opacity(trace)) : null),
    });
  });
  item.addEventListener('mouseleave', () => {
    const traces = getScatterData();
    Plotly.restyle(getPlotDiv(), {
      opacity: traces.map(trace => trace.opacity ?? 1),
      fillcolor: traces.map(trace => trace.fillcolor ?? null),
    });
  });

  // Create the HTML text node for the curve name in the legend
  const textContainer = document.createElement('div');
  textContainer.style.marginLeft = '0.5rem';
  textContainer.style.flex = '1';
  textContainer.className = 'curve';
  textContainer.setAttribute('data-curve', curve);
  textContainer.appendChild(document.createTextNode(curve));

  const desc = data(curve).description;
  if (desc) {
    textContainer.insertAdjacentHTML('beforeend', descIconHTML(desc));
  }

  // The curve line, drawn as a top border. legendSVG() picks it out by that.
  // A dashed line is drawn with an SVG, which can render each plotly dash.
  const hBar = document.createElement('div');
  hBar.style.height = '0';
  hBar.style.width = '30px';
  hBar.style.borderTop = `${width}px solid ${dash === 'solid' ? color : 'transparent'}`;
  hBar.dataset.dash = dash;
  hBar.dataset.color = color;
  if (dash !== 'solid') {
    hBar.innerHTML = `<svg width="30" height="${width}" style="position:absolute;`
      + `top:-${width}px;left:0;overflow:visible"><line x1="0" x2="30" `
      + `y1="${width / 2}" y2="${width / 2}" stroke="${color}" `
      + `stroke-width="${width}" stroke-dasharray="${DASHES[dash]}"/></svg>`;
  }
  if (!state().style.lines) hBar.style.visibility = 'hidden';
  hBar.style.position = 'absolute';
  hBar.style.left = '1em';
  hBar.style.zIndex = 10;

  // Append elements to the legend item
  const symbol = createSymbol(symbolNumber ?? 0, color);
  if (!state().style.markers || symbolNumber === null) {
    symbol.style.visibility = 'hidden';
  }
  item.appendChild(symbol);
  item.appendChild(hBar);
  item.appendChild(textContainer);

  return item;
}


/**
 * Create the same svg symbol as plotly.
 * Returns an <svg> HTML Element
 *
 * @param {int} symbolNumber
 * @param {String} color
 * @returns {HTMLElement}
 */
const createSymbol = (symbolNumber, color) => {
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');

  svg.setAttribute('width', 30);
  svg.setAttribute('height', 30);
  svg.style.zIndex = 20;

  // createPathElement() come from the local file symbols.js
  svg.appendChild(createPathElement(symbolNumber, color));

  return svg;
}

/*
 * ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
 * STYLE PANEL
 *
 * Options to customize the figures, in foldable sections of a panel on the
 * right of the plot. They are kept in the `style` state and saved in the views.
 * ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
 */

// The foldable sections of the "Style" tab, with the `charts` they are shown
// for, some `collapsed` at first. Below them, a node with `children` is a title with its options indented, and can have a
// `toggle` option switching them off. The other nodes are options, with a
// `key` and a `default` whose type gives the input, or a list of `options`.
// An option with `state` instead of `key` is kept in the state itself.
const STYLE_TREE = [
  {label: 'Curves', charts: ['scatter'], children: [
    {key: 'quantiles', label: 'Quantiles', default: true},
    {label: 'Lines', toggle: 'lines', children: [
      {key: 'line_width', label: 'Width', default: 2, min: 0.5, step: 0.5},
    ]},
    {label: 'Markers', toggle: 'markers', children: [
      {key: 'marker_size', label: 'Size', default: 10, min: 1},
    ]},
  ]},
  {label: 'Bars', charts: ['bar_chart'], children: [
    {key: 'bar_width', label: 'Width', default: 0.8, min: 0.1, step: 0.1},
    {key: 'points', label: 'Points', default: true},
  ]},
  {label: 'Boxes', charts: ['boxplot'], children: [
    {key: 'box_width', label: 'Width', default: 0.6, min: 0.1, step: 0.1},
    {key: 'whiskers', label: 'Whiskers', default: true},
    {key: 'outliers', label: 'Outliers', default: false},
  ]},
  {label: 'Axes', children: [
    {state: 'scale', label: 'Scale',
     options: ['linear', 'semilog-y', 'semilog-x', 'loglog', 'log']},
    {label: 'Grid', toggle: 'grid', children: [
      {key: 'grid_style', label: 'Style', default: 'dot',
       options: ['dot', 'dash', 'solid']},
    ]},
    {key: 'frame', label: 'Frame', default: true},
  ]},
  {label: 'Text', collapsed: true, children: [
    {key: 'font_family', label: 'Font', default: 'DejaVu Sans',
     options: Object.keys(FONT_FAMILIES)},
    {label: 'Title', toggle: 'title', children: [
      {key: 'title_text', label: 'Text', default: '', placeholder: 'auto'},
      {key: 'title_size', label: 'Size', default: 17, min: 4},
    ]},
    {label: 'Axis labels', children: [
      {key: 'xlabel', label: 'X text', default: '', placeholder: 'auto'},
      {key: 'ylabel', label: 'Y text', default: '', placeholder: 'auto'},
      {key: 'label_size', label: 'Size', default: 15, min: 4},
    ]},
    {key: 'tick_size', label: 'Tick size', default: 12, min: 4},
  ]},
  {label: 'Figure', collapsed: true, children: [
    // Width over height. By default, the width of the page for a fixed height.
    {key: 'ratio', label: 'Ratio (w/h)', default: null, min: 0.2, step: 0.1,
     placeholder: 'auto'},
  ]},
];

const STYLE_DEFAULTS = {};
const setStyleDefaults = (nodes) => nodes.forEach(node => {
  if (node.toggle) STYLE_DEFAULTS[node.toggle] = true;
  if (node.key) STYLE_DEFAULTS[node.key] = node.default;
  setStyleDefaults(node.children ?? []);
});
setStyleDefaults(STYLE_TREE);

// The default style of the current plot: its `style` metadata over the
// defaults.
const plotDefaultStyle = () => ({...STYLE_DEFAULTS, ...Object.fromEntries(
  Object.entries(getPlotData()?.style ?? {}).filter(([key]) => key in STYLE_DEFAULTS)
)});
// The default scale of the current plot: the one of its `style` metadata,
// linear for bars and boxes, or else the scale of the page.
const plotDefaultScale = () => getPlotData()?.style?.scale
  ?? (isChart(['bar_chart', 'boxplot']) ? 'linear' : pageScale);

// The style and scale of each plot kind at its last visit.
const visitedStyles = {};
const visitedScales = {};
let pageScale;

// The style of a view: the default of the plot, updated with its options.
const viewStyle = (options) => {
  const style = plotDefaultStyle();
  for (const key in options) {
    if (key in STYLE_DEFAULTS) {
      style[key] = options[key];
    } else {
      console.warn("Unknown style option: '" + key + "'");
    }
  }
  return style;
};

// The same switch as the sidebar, around a checkbox.
const styleSwitch = (input) => {
  const toggle = document.createElement('label');
  toggle.className = 'switch';
  toggle.innerHTML = '<span class="slider round"></span>';
  toggle.prepend(input);
  return toggle;
};

// Input of an option.
const styleInput = ({key, label, ...option}) => {
  let input = document.createElement(option.options ? 'select' : 'input');
  if (option.options) {
    option.options.forEach(value => input.add(new Option(value)));
  } else {
    input.type = {boolean: 'checkbox', string: 'text'}[typeof option.default]
      ?? 'number';
    ['min', 'step', 'placeholder'].filter(attr => attr in option)
      .forEach(attr => input.setAttribute(attr, option[attr]));
  }
  if (option.state) {
    // With the id the rest of the page knows it by.
    input.id = config_mapping[option.state];
    input.dataset.state = option.state;
  } else {
    input.dataset.style = key;
  }
  input.setAttribute('aria-label', label);
  return input.type === 'checkbox' ? styleSwitch(input) : input;
};

// A line of the panel: a label and its control, if any.
const styleRow = (label, control = '') => {
  const row = document.createElement('div');
  row.className = 'style-row';
  row.append(
    Object.assign(document.createElement('span'), {textContent: label}),
    control
  );
  return row;
};

// The children of a node, indented.
const styleChildren = (node) => {
  const children = document.createElement('div');
  children.className = 'style-children';
  children.append(...node.children.map(styleNode));
  return children;
};

const styleNode = (node) => {
  if (!node.children) return styleRow(node.label, styleInput(node));

  // A title, with the switch of its options if they have one.
  const element = document.createElement('div');
  element.className = 'style-branch';
  const children = styleChildren(node);
  if (node.toggle) children.dataset.needs = node.toggle;
  element.append(styleRow(node.label, node.toggle && styleInput(
    {key: node.toggle, label: node.label, default: true}
  )), children);
  return element;
};

const styleSection = (section) => {
  const element = document.createElement('details');
  element.className = 'style-section';
  element.open = !section.collapsed;
  element.dataset.charts = (section.charts ?? []).join(' ');
  element.appendChild(
    Object.assign(document.createElement('summary'), {textContent: section.label})
  );
  element.appendChild(styleChildren(section));
  return element;
};

const stylePanel = document.getElementById('style_panel');
document.getElementById('style_tree').append(...STYLE_TREE.map(styleSection));

stylePanel.addEventListener('change', (event) => {
  const input = event.target;
  const {style: key, state: stateKey} = input.dataset;
  if (!key && !stateKey) return;  // an input of the groups

  let value = input.type === 'checkbox' ? input.checked : input.value;
  if (input.type === 'number') {
    // An empty input goes back to the default.
    value = value === '' ? STYLE_DEFAULTS[key]
      : Math.max(Number(input.min), Number(value));
  }
  setAllViewsToNonActive();
  setState(
    stateKey ? {[stateKey]: value} : {style: {...state().style, [key]: value}}
  );
});

let stylePanelOpen = false;
let stylePanelTab = 'style';  // or 'groups'

const setStyleTab = (tab) => {
  stylePanelTab = tab;
  renderStylePanel();
};

const toggleStylePanel = (open = !stylePanelOpen) => {
  stylePanelOpen = open;
  renderStylePanel();
  resizeFig(getPlotDiv());  // the panel takes its width from the figure
  return false;
};

// Sync the panel and its toggle buttons with the state.
const renderStylePanel = () => {
  const style = state().style;
  // Tables and images have nothing to style.
  const isPlot = !isChart(['table', 'image']);
  (isPlot && stylePanelOpen ? show : hide)(stylePanel);
  document.querySelectorAll('.style-panel-toggle').forEach(button => {
    (isPlot ? show : hide)(button);
    button.classList.toggle('active', stylePanelOpen);
  });

  // Only scatter charts have groups.
  if (!isChart('scatter')) stylePanelTab = 'style';
  stylePanel.querySelectorAll('#style_tabs button').forEach(button => {
    const tab = button.dataset.tab;
    (tab === 'style' || isChart('scatter') ? show : hide)(button);
    button.classList.toggle('active', tab === stylePanelTab);
    (tab === stylePanelTab ? show : hide)(document.getElementById(
      tab === 'style' ? 'style_tree' : 'group-form-group'
    ));
  });

  stylePanel.querySelectorAll('[data-style]').forEach(input => {
    const key = input.dataset.style;
    if (input.type === 'checkbox') {
      input.checked = style[key];
    } else {
      input.value = style[key] ?? '';
    }
    input.classList.toggle('modified', style[key] !== plotDefaultStyle()[key]);
  });

  stylePanel.querySelectorAll('.style-section').forEach(section => {
    const charts = section.dataset.charts;
    (!charts || isChart(charts.split(' ')) ? show : hide)(section);
  });
  // The quantiles switch is only there for curves that have some.
  (isChart('scatter') && hasQuantiles() ? show : hide)(
    stylePanel.querySelector('[data-style="quantiles"]').closest('.style-row')
  );
  // The options of what is switched off are greyed out.
  stylePanel.querySelectorAll('[data-needs]').forEach(children => {
    children.inert = !style[children.dataset.needs];
  });
};

/**
 * ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
 * EVENT REGISTRATIONS
 *
 * Some events are also registered in result.html.
 * ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
 */

document.getElementById('btn-plot-config').addEventListener('click', () => {
  const elmt = document.getElementById('mobile-plot-form');

  if (elmt.style.display === 'block') {
      elmt.style.display = 'none';

      return;
  }

  elmt.style.display = 'block';
});

document.getElementById('btn-main-menu').addEventListener('click', () => {
  const elmt = document.getElementById('mobile-menu');

  if (elmt.style.display === 'block') {
      elmt.style.display = 'none';

      return;
  }

  elmt.style.display = 'block';
});

// Refit the current figure to its container when the window is resized so it
// keeps the right dimensions. Debounced to avoid refitting on every event.
let resizeTimer;
window.addEventListener('resize', () => {
  clearTimeout(resizeTimer);
  resizeTimer = setTimeout(() => {
    resizeFig(getPlotDiv());
    // The group suggestions are laid out differently on small screens.
    renderGroupSelector();
  }, 150);
});
