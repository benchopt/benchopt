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
 *   - with_quantiles (boolean)
 *   - hidden_curves (array)
 *   - group (array of terms selecting curves)
 *   - labelled_curves, dimmed_curves (arrays, the plot's default if unset)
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

  window._state = {...state(), ...partialState};

  // When changing chart type, apply the default scale defined by the plot data
  if (plotKindChanged) {
    GROUP_KEYS.filter(k => !(k in partialState)).forEach(k => delete window._state[k]);
    const plotData = getPlotData();
    if (plotData && "scale" in plotData) {
      window._state.scale = plotData.scale;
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

  // Hide the size controls; renderPlot re-shows them for plot charts.
  hide(document.getElementById('figsize_controls'));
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
  'with_quantiles': 'change_shades',
  'hidden_curves': '',
  'group': '',
  'labelled_curves': '',
  'dimmed_curves': '',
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
    plot_container.style.width = '';
    plot_container.style.height = '';
    show(plot_with_legend_container);
    div = plot_with_legend_container;
    renderLegend();
  }

  // Render the plot with PlotlyJS
  const data = getChartData();
  const layout = getLayout();
  Plotly.react(div, data, layout);

  // Enable drag/typed resizing of this figure (works on touch too).
  const controls = document.getElementById('figsize_controls');
  controls.style.display = 'flex';
  div.appendChild(controls);  // anchor the size overlay to the current figure
  addResizeHandles(div);
  resizeFig(div);
};

/*
 * ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
 * FIGURE RESIZING
 *
 * Resize the current Plotly figure by dragging its edges/corner or by typing
 * a width/height into the overlay tucked in the figure's corner. resizeFig
 * refits Plotly to the box and keeps the overlay inputs in sync.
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

// Refit Plotly to the figure box and reflect the actual size in the inputs.
const resizeFig = (div) => {
  Plotly.Plots.resize(div).then(() => applyLogDtick(div));
  document.getElementById('figsize_width').value = Math.round(div.offsetWidth);
  document.getElementById('figsize_height').value = Math.round(div.offsetHeight);
};

const setFigSize = () => {
  const div = getPlotDiv();
  const w = parseInt(document.getElementById('figsize_width').value, 10);
  const h = parseInt(document.getElementById('figsize_height').value, 10);
  if (w > 0) div.style.width = `${w}px`;
  if (h > 0) div.style.height = `${h}px`;
  resizeFig(div);
};

// (Re)create the drag handles on the right ('x') and bottom ('y') edges.
// Plotly.purge leaves these children in place, so clear any stale ones first.
const addResizeHandles = (div) => {
  // Clear both figure divs so handles left on the other chart type's div are
  // removed too. Direct children only: the legend has its own handle.
  document.querySelectorAll(
    '#plot_container > .resize-handle, #plot_with_legend_container > .resize-handle'
  ).forEach(h => h.remove());
  ['x', 'y', 'xy'].forEach(axis => div.appendChild(makeResizeHandle(div, axis)));
};

const makeResizeHandle = (div, axis, onResize = resizeFig) => {
  const handle = document.createElement('div');
  handle.className = `resize-handle resize-handle-${axis}`;
  handle.addEventListener('pointerdown', (e) => {
    e.preventDefault();
    handle.setPointerCapture(e.pointerId);
    div.classList.add('resizing');  // keep the size overlay visible while dragging
    const startX = e.clientX, startY = e.clientY;
    const startW = div.offsetWidth, startH = div.offsetHeight;
    const onMove = (ev) => {
      if (axis !== 'y')
        div.style.width = `${Math.max(200, startW + ev.clientX - startX)}px`;
      if (axis !== 'x')
        div.style.height = `${Math.max(200, startH + ev.clientY - startY)}px`;
      onResize(div);
    };
    const onUp = () => {
      div.classList.remove('resizing');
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
    return getScatterChartLayout();
  } else if (isChart('bar_chart')) {
    return getBarChartLayout();
  } else if (isChart('boxplot')) {
    return getBoxplotChartLayout();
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
    text: texts,
    textposition: 'inside',
    insidetextanchor: 'middle',
    textangle: '-90',
  }];

  getPlotData().data.forEach(curveData => {
    // Add the individual times of bars with several values
    let nbTimes = curveData.y.length;
    if (nbTimes > 1) {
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


const getBoxplotData = () => {
  const boxplotData = [];

  getPlotData().data.forEach(plotData => {
    plotData.x.forEach((label, i) => {
      boxplotData.push({
        y: plotData.y[i],
        name: label,
        type: 'box',
        line: {color: plotData.color},
        fillcolor: plotData.color,
        boxpoints: false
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

  getPlotData().data.forEach(curveData => {
    label = curveData.label;
    y = curveData.y;
    // Labelled curves get their label next to their last point.
    const tagged = labelled.includes(label);
    if ("y_low" in curveData && "y_high" in curveData && state().with_quantiles) {
      y_low = curveData.y_low;
      y_high = curveData.y_high;
    }
    else if ("x_low" in curveData && "x_high" in curveData && state().with_quantiles) {
      x_low = curveData.x_low;
      x_high = curveData.x_high;
    }
    curves.push({
      type: 'scatter',
      name: label,
      mode: tagged ? 'lines+markers+text' : 'lines+markers',
      text: tagged ? curveData.x.map((_, i) => i === curveData.x.length - 1 ? label : '') : undefined,
      textposition: 'top right',
      opacity: dimmed.includes(label) ? 0.3 : 1,
      line: {
        color: curveData.color,
      },
      marker: {
        symbol: curveData.marker % N_SYMBOLS,
        size: curveData.marker_size ?? 10,
        color: curveData.color,
      },
      legendgroup: label,
      hovertemplate: label + ' <br> (%{x:.3e},%{y:.3e}) <extra></extra>',
      visible: isVisible(label) ? true : 'legendonly',
      x: curveData.x,
      y: y,
    });


    if ("y_low" in curveData && "y_high" in curveData && state().with_quantiles) {
      curves.push({
        type: 'scatter',
        mode: 'lines',
        showlegend: false,
        line: {
          width: 0,
          color: curveData.color,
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
        line: {
          width: 0,
          color: curveData.color,
        },
        legendgroup: label,
        hovertemplate: '(%{x:.3e},%{y:.3e}) <extra></extra>',
        visible: isVisible(label) ? true : 'legendonly',
        x: curveData.x,
        y: y_high,
      });
    }
    else if ("x_low" in curveData && "x_high" in curveData && state().with_quantiles) {
      curves.push({
        type: 'scatter',
        mode: 'lines',
        showlegend: false,
        line: {
          width: 0,
          color: curveData.color,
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
        line: {
          width: 0,
          color: curveData.color,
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
  "hidden_curves",
  "scale",
  "with_quantiles",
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
      if (key === 'table_order' || key === 'table_hidden_columns') {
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

    setState(update);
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
  if (isChart('scatter')) {
    Object.assign(config, {
      labelled_curves: labelledCurves(), dimmed_curves: dimmedCurves()
    });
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
  const ctx = document.createElement('canvas').getContext('2d');
  ctx.font = `17px "${EXPORT_FONT}"`;
  const lines = String((layout.title || {}).text || '')
    .split(/<br\s*\/?>/).map(line => line.replace(/<[^>]*>/g, ''));
  const widest = Math.max(...lines.map(line => ctx.measureText(line).width));
  const size = Math.min(17, Math.floor(17 * (width - 20) / widest));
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
    group.appendChild(svgNode('line', {
      x1: bar.x, x2: bar.x + bar.w,
      y1: bar.y + bar.h / 2, y2: bar.y + bar.h / 2,
      stroke: getComputedStyle(hBar).borderTopColor, 'stroke-width': 2,
    }));

    // Marker: the path is drawn around (15, 15) of its holder <svg>, so line
    // that point up with the middle of the box the <svg> actually occupies.
    const symbol = item.querySelector('svg');
    const marker = at(symbol);
    const holder = svgNode('g', {
      transform: `translate(${marker.x + marker.w / 2 - 15}, `
                 + `${marker.y + marker.h / 2 - 15})`,
    });
    Array.from(symbol.children).forEach(
      child => holder.appendChild(child.cloneNode(true)));
    group.appendChild(holder);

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

  loadDejaVu().catch(() => null)
    .then(() => {
      layout.font = {...layout.font, family: EXPORT_FONT};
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
  renderWithQuantilesToggle();
  mapSelectorsToState();
  renderPlotDropdowns();
  renderExportButtons();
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
  if (isChart(['table', 'image'])) {
    hide(document.querySelectorAll("#scale-form-group"));
  } else {
    show(document.querySelectorAll("#scale-form-group"), 'block');
  }

  if (isChart(['boxplot', 'bar_chart'])) {
    hide(document.querySelectorAll(".other_plot_option"));
    show(document.querySelectorAll(".boxplot_option"));
  } else {
    hide(document.querySelectorAll(".boxplot_option"));
    show(document.querySelectorAll(".other_plot_option"));
  }
};

/**
 * Render WithQuantile toggle
 */
const renderWithQuantilesToggle = () => {
  if (isChart('scatter') && hasQuantiles()) {
    show(document.querySelectorAll("#change-shades-form-group"), 'flex');
  } else {
    hide(document.querySelectorAll("#change-shades-form-group"));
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
  document.getElementById('change_shades').checked = currentState.with_quantiles;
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

const isVisible = curve => !state().hidden_curves.includes(curve);

// The selection: a list of terms, each a tag, a solver name or part of one.
// The actions stamp the selected curves as labelled, dimmed or hidden. By
// default, the curves matching the plot's `highlight` metadata, a term or a
// list of terms, are labelled and the others are dimmed.
const GROUP_KEYS = ['group', 'labelled_curves', 'dimmed_curves'];
const groupTerms = () => state().group ?? [];
// Curves tagged 'all', e.g. reference lines, are never selected nor stamped.
const groupCurves = () => getCurves().filter(c => !(data(c).tags ?? []).includes('all'));
const selectedCurves = (terms = groupTerms()) => groupCurves().filter(
  curve => !terms.length || inGroup(data(curve), terms)
);
const defaultLabelled = () => {
  const terms = [getPlotData().highlight ?? []].flat();
  return terms.length ? selectedCurves(terms) : [];
};
const labelledCurves = () => state().labelled_curves ?? defaultLabelled();
const dimmedCurves = () => state().dimmed_curves ?? (
  getPlotData().highlight ? groupCurves().filter(c => !defaultLabelled().includes(c)) : []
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

// Plotly draws 10^n tick labels 25% bigger than the others (formatLog), so a
// log axis has to ask for less to tick at the same size as a linear one.
const TICK_SIZE = 12;
const axisScale = (type) => ({
  type: type,
  tickfont: { size: type === 'log' ? TICK_SIZE / 1.25 : TICK_SIZE },
});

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
  tickfont: { size: TICK_SIZE },
  minor: { ticks: 'outside', ticklen: 4, tickcolor: 'black', showgrid: false },
};
const MPL_LAYOUT = {
  plot_bgcolor: 'white',
  paper_bgcolor: 'white',
  font: { family: 'DejaVu Sans, Arial, sans-serif', color: 'black' },
};

const TITLE_LINE_HEIGHT = 22;  // one title line at the default 17px font
const TITLE_GAP = 7;           // space left under the title

const axisTitle = (text) => ({ text, standoff: 10, font: { size: 15 } });

// Top margin sized from the title's line count; the title block is centered on
// half of it, hence the 2x. Left/right/bottom are grown by the axes' automargin.
const titleLayout = (text) => {
  const lines = String(text).split(/<br\s*\/?>/).length;
  return {
    title: { text },
    margin: {
      l: 5, r: 5, b: 5,
      t: 2 * (TITLE_LINE_HEIGHT * lines + TITLE_GAP) - 30,
    },
  };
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
      ...axisScale(getScale().yaxis),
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
    ...titleLayout(data["title"]),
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
      ...axisScale(getScale().yaxis),
      title: axisTitle(plot_info["ylabel"]),
    },
    xaxis: {
      ...MPL_AXIS,
      tickangle: (typeof plot_info.data[0].x[0] === "string") ? -60 : 0,
      showgrid: typeof plot_info.data[0].x[0] !== "string",  // hide vertical gridlines for text X axis
    },
    showlegend: false,
    ...titleLayout(plot_info["title"]),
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
      ...axisScale(getScale().xaxis),
      title: axisTitle(customData.xlabel),
      tickangle: 0,
    },
    yaxis: {
      ...MPL_AXIS,
      ...axisScale(getScale().yaxis),
      title: axisTitle(customData.ylabel),
    },
    ...titleLayout(`${customData.title}`),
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

const purgeHiddenCurves = () => setState({hidden_curves: []});

const hideAllCurvesExcept = curve => {setState({hidden_curves: getCurves().filter(elmt => elmt !== curve)})};

const hideCurve = curve => isVisible(curve) ? setState({hidden_curves: [...state().hidden_curves, curve]}) : null;

const showCurve = curve => setState({hidden_curves: state().hidden_curves.filter(hidden => hidden !== curve)});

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
  if (state().hidden_curves.length === getCurves().length - 1) {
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

  // Labelled curves first, then the others, the dimmed and the hidden ones
  // last. Curves tagged 'all', e.g. reference lines, are not in the legend.
  const labelled = labelledCurves();
  const dimmed = dimmedCurves();
  const rank = curve => !isVisible(curve) ? 3 : dimmed.includes(curve) ? 2
    : labelled.includes(curve) ? 0 : 1;
  groupCurves().sort((a, b) => rank(a) - rank(b)).forEach(curve => {
    const curve_data = data(curve);
    const item = createLegendItem(curve, curve_data.color, curve_data.marker % N_SYMBOLS);
    // The labelled curves are marked with a left border.
    if (labelled.includes(curve)) {
      item.style.borderLeft = '4px solid #2563eb';
    }
    legend.appendChild(item);
  });

  // The group in the legend header, a link to edit it in the sidebar.
  const summary = document.getElementById('legend_group_summary');
  summary.innerHTML = '';
  if (labelled.length) {
    const edit = document.createElement('a');
    edit.href = '#';
    edit.textContent = 'edit';
    edit.className = 'text-blue-600';
    edit.addEventListener('click', event => {
      event.preventDefault();
      groupMenuOpen = true;
      groupInputRefocus = true;
      if (isMobileLayout()) {
        document.getElementById('mobile-plot-form').style.display = 'block';
      }
      renderGroupSelector();
      document.getElementById('group-form-group').scrollIntoView({block: 'nearest'});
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
  legend.appendChild(makeResizeHandle(legend, 'x', clampLegendWidth));
  legend.style.width = legendWidth;
}

// Whether the group controls are unfolded, set once the user folds or
// unfolds them. By default, they are unfolded when the curves have tags.
let groupMenuOpen = null;

// Whether to give the focus back to the group box after a re-render, and
// whether its suggestions are open.
let groupInputRefocus = false;
let groupSuggestOpen = false;
// Closes the suggestions of the current group box.
let closeGroupSuggestions = () => {};

// A tap or click outside the group box closes its suggestions, once it has
// reached its target.
document.addEventListener('click', event => {
  const box = document.querySelector('#group-form-group .group-box');
  if (groupSuggestOpen && box && !box.contains(event.target)) {
    closeGroupSuggestions();
  }
});

const styled = (tag, style, text) => {
  const el = document.createElement(tag);
  Object.assign(el.style, style);
  if (text !== undefined) el.textContent = text;
  return el;
};

const pill = (text, onClick, active = false) => {
  const el = styled('button', {
    fontSize: '0.8rem', borderRadius: '9999px', padding: '0.1rem 0.6rem',
    border: '1px solid #2563eb', marginRight: '0.3rem',
    background: active ? '#2563eb' : 'white', color: active ? 'white' : '#1f2937',
  }, text);
  el.type = 'button';
  el.addEventListener('click', onClick);
  return el;
};

// Group controls in the sidebar: a box to type terms, with suggestions, and
// actions on the curves of the group.
// Whether the screen is small, with the sidebar replaced by the mobile menu.
const isMobileLayout = () => !window.matchMedia('(min-width: 1024px)').matches;

const renderGroupSelector = () => {
  const container = document.getElementById('group-form-group');
  const slot = document.getElementById(
    isMobileLayout() ? 'group-mobile-slot' : 'group-desktop-slot'
  );
  if (container.parentElement !== slot) slot.appendChild(container);
  // Actions close the suggestions; only typing keeps them open.
  if (!groupInputRefocus) groupSuggestOpen = false;
  // Only scatter charts apply the groups for now.
  (isChart('scatter') ? show : hide)(container);
  if (!isChart('scatter')) return;
  const terms = groupTerms();
  const setTerms = group => setState({group});
  // From the keyboard or the suggestions, keep typing after the re-render.
  const typeTerms = group => { groupInputRefocus = true; setTerms(group); };
  const selected = selectedCurves(terms);
  container.innerHTML = '';

  const menu = document.createElement('details');
  menu.open = groupMenuOpen ?? (getTags().length > 0 || Boolean(getPlotData().highlight));
  menu.addEventListener('toggle', () => { groupMenuOpen = menu.open; });
  const summary = styled('summary', {cursor: 'pointer'});
  summary.className = 'text-sm font-medium text-white';
  summary.textContent = 'Groups';
  summary.append(styled('span', {color: '#d1d5db', marginLeft: '0.5rem'},
                        terms.length ? `${selected.length} selected` : 'all selected'));
  menu.appendChild(summary);
  container.appendChild(menu);

  // The terms as chips in the box, followed by the text input.
  const wrap = styled('div', {position: 'relative', marginTop: '0.25rem'});
  wrap.className = 'group-box';
  const box = styled('div', {
    display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: '0.2rem',
    background: 'white', borderRadius: '0.375rem', padding: '0.2rem 0.3rem',
  });
  terms.forEach(term => {
    const chip = pill(`${term} ×`, () => setTerms(terms.filter(t => t !== term)), true);
    chip.style.marginRight = '0';
    box.appendChild(chip);
  });
  const input = styled('input', {
    flex: '1', minWidth: '6rem', border: 'none', outline: 'none',
    fontSize: '0.85rem', padding: '0.1rem',
  });
  input.type = 'text';
  input.placeholder = terms.length ? '' : 'Select: tag or solver name';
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
          groupSuggestOpen = false;
          setTerms([...terms, option]);
        } else {
          typeTerms([...terms, option]);
        }
      });
      suggest.appendChild(item);
    });
    suggest.children[active]?.scrollIntoView({block: 'nearest'});
    (groupSuggestOpen && options.length ? show : hide)(suggest);
  };
  wrap.appendChild(suggest);
  menu.appendChild(wrap);
  // Closing on a click rather than on blur keeps the layout still until the
  // tap reaches its target.
  closeGroupSuggestions = () => {
    groupSuggestOpen = false;
    input.blur();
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
  input.addEventListener('focus', () => { groupSuggestOpen = true; renderSuggestions(); });
  input.addEventListener('input', () => { active = -1; renderSuggestions(); preview(); });
  input.addEventListener('keydown', event => {
    // Enter adds the selected suggestion, else the typed text.
    const term = active >= 0 ? options[active] : input.value.trim();
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault();
      groupSuggestOpen = true;
      const step = event.key === 'ArrowDown' ? 1 : -1;
      active = Math.max(-1, Math.min(options.length - 1, active + step));
      renderSuggestions();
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
        groupSuggestOpen = false;
      }
      renderSuggestions();
    }
  });

  // Actions: stamp the selected curves, or remove the stamp.
  const stamp = (key, list, add) => {
    const rest = list.filter(c => !selected.includes(c));
    setState({[key]: add ? [...rest, ...selected] : rest});
  };
  const actions = styled('div', {
    display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.3rem', marginTop: '0.4rem',
  });
  [
    ['Show', 'Hide', 'hidden_curves', () => state().hidden_curves, false],
    ['Label', 'Unlabel', 'labelled_curves', labelledCurves, true],
    ['Dim', 'Undim', 'dimmed_curves', dimmedCurves, true],
  ].forEach(([on, off, key, list, onAdds]) => {
    [[on, onAdds], [off, !onAdds]].forEach(([text, add]) => {
      const button = pill(text, () => stamp(key, list(), add));
      button.style.marginRight = '0';
      actions.appendChild(button);
    });
  });
  const reset = pill('Reset', () => setState({
    hidden_curves: [], labelled_curves: undefined, dimmed_curves: undefined,
  }));
  reset.style.gridColumn = 'span 2';
  reset.style.marginRight = '0';
  reset.title = "Back to the plot's default labels, with no hidden curve";
  actions.appendChild(reset);
  menu.appendChild(actions);

  renderSuggestions();
  if (groupInputRefocus) input.focus();
  groupInputRefocus = false;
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
 * @param {String} color
 * @param {int} symbolNumber
 * @returns {HTMLElement}
 */
const createLegendItem = (curve, color, symbolNumber) => {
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
    Plotly.restyle(div, {
      opacity: div.data.map(trace => trace.legendgroup === curve ? 1 : 0.15)
    });
  });
  item.addEventListener('mouseleave', () => {
    Plotly.restyle(getPlotDiv(), {
      opacity: getScatterData().map(trace => trace.opacity ?? 1)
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
  const hBar = document.createElement('div');
  hBar.style.height = '0';
  hBar.style.width = '30px';
  hBar.style.borderTop = `2px solid ${color}`;
  hBar.style.position = 'absolute';
  hBar.style.left = '1em';
  hBar.style.zIndex = 10;

  // Append elements to the legend item
  item.appendChild(createSymbol(symbolNumber, color));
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
    // The group controls follow the sidebar or the mobile menu.
    renderGroupSelector();
  }, 150);
});
