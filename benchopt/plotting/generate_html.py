import io
import re
import os
import sys
import json
import shutil
import hashlib
import tarfile
import warnings
import functools
import webbrowser
from pathlib import Path
from datetime import datetime
from urllib.parse import quote
from urllib.request import Request, urlopen

import pandas as pd
from mako.template import Template

from ..results import read_results
from ..results.parquet import get_metadata as get_parquet_metadata
from ..utils.parametrized_name_mixin import sanitize

from benchopt.config import get_setting
from benchopt.benchmark import Benchmark
from benchopt.benchmark import PACKAGE_NAME
from .helpers import get_default_kinds
from .helpers import reset_solver_styles
from .helpers import update_plot_data_style

ROOT = Path(__file__).parent / "html"
DEFAULT_HTML_DIR = Path("html")
OUTPUTS = "outputs"

TEMPLATE_INDEX = ROOT / "templates" / "index.mako.html"
TEMPLATE_BENCHMARK = ROOT / "templates" / "benchmark.mako.html"
TEMPLATE_RESULT = ROOT / "templates" / "result.mako.html"

# Keys of the rendered pages of the result website, to only render the
# result files that changed.
BUILD_CACHE = "build_cache.json"
# Folders of a benchmark repo the result website needs for its custom plots.
CODE_DIRS = ("plots", PACKAGE_NAME)

SYS_INFO = {
    "main": [('system-cpus', 'cpu'),
             ('system-ram (GB)', 'ram (GB)'),
             ("version-cuda", 'cuda')
             ],
    "sub": [('platform', 'platform'),
            ('system-processor', 'processor'),
            ('env-OMP_NUM_THREADS', 'nb threads')
            ],
    "ter": [("version-numpy", "numpy"),
            ("version-scipy", "scipy")
            ]
}


# Populate static file dictionary
STATIC = {}
STATIC_DIR = ROOT / "static"

# List all assets in static dir.
for asset in STATIC_DIR.glob("**/*"):
    if not asset.is_file():
        continue
    STATIC[asset.relative_to(STATIC_DIR).name] = asset.read_text()


def get_results(fnames, html_root, benchmark, config=None, copy=False):
    """Generate figures from a list of result files.

    Parameters
    ----------
    fnames : list of Path
        list of result files containing the benchmark results.
    html_root : Path
        Directory where all the HTML files related to the benchmark are stored.
    benchmark : benchopt.Benchmark
        Object to represent the benchmark.
    config: dict (default: None)
        If given, allows to specify the plot options. If not given, it is
        retrieved from the metadata in the result files.
    copy : bool (default: False)
        If set to True, copy each file in the html_root / OUTPUTS
        directory, to make sure it can be downloaded.

    Returns
    -------
    results : dict
        Dictionary containing all the info on each run and the links to the
        generated figures.
    """
    results = []
    out_dir = html_root / OUTPUTS
    cache_file = html_root / BUILD_CACHE
    cache = {}
    if copy and cache_file.exists():
        cache = json.loads(cache_file.read_text())

    for fname in fnames:
        fname_short = f"{benchmark.name}_{fname.name}" if copy else fname.name
        page = quote(
            f"{benchmark.name}_{Path(fname_short).with_suffix('.html').name}"
        )
        config_ = get_parquet_metadata(fname) if config is None else config
        # The template set in the benchmark config, relative to its folder.
        template = config_.get('html_template')
        if template is not None:
            template = benchmark.benchmark_dir / template
        key = _render_key(fname, benchmark, template) if copy else None
        cached = cache.get(page, {})
        if key is not None and cached.get("key") == key and (
                html_root / page).exists():
            # The page is up to date: only list it in the benchmark page.
            results.append(cached["result"])
            continue

        print(f"\r   Processing {fname}", end="", flush=True)
        df = read_results(fname)

        # XXX: remove in future version of benchopt
        from . import _update_legacy_view
        for name, view in config_.get('plot_configs', {}).items():
            _update_legacy_view(name, view)
        # Sanitize the config for comparison with the plot names
        kinds = config_.get('plots')
        if kinds is None:
            hidden = [sanitize(k) for k in config_.get('hidden_plots') or []]
            kinds = [
                k for k in get_default_kinds(benchmark, df) if k not in hidden
            ]
        kinds = [f"{k.strip().lower().replace(' ', '_')}" for k in kinds]

        datasets = list(df['dataset_name'].unique())
        sysinfo = get_sysinfo(df)
        # Copy result file if necessary
        # and give a relative path for HTML page access
        if copy:
            fname_in_output = out_dir / fname_short
            shutil.copy(fname, fname_in_output)
            fname = fname_in_output
        fname = fname.absolute().relative_to(html_root.absolute())

        # Generate figures
        result = dict(
            fname=str(fname),
            fname_short=fname.name,
            page=page,
            template=template,
            datasets=datasets,
            sysinfo=sysinfo,
            dataset_names=df['dataset_name'].unique(),
            objective_names=df['objective_name'].unique(),
            obj_cols=[
                k for k in df.columns
                if k.startswith('objective_') and k != 'objective_name'
            ],
            kinds=kinds,
            metadata={'plot_configs': config_.get('plot_configs', {})},
        )

        # On the result website, a custom plot that fails is left out.
        data, options = benchmark.get_plot_data(
            df, result['kinds'], skip_failed=copy
        )
        result['kinds'] = [k for k in result['kinds'] if k in data]
        result['metadata']['plot_configs'] = {
            name: view
            for name, view in result['metadata']['plot_configs'].items()
            if view.get('plot_kind') is None or view['plot_kind'] in data
        }
        data = update_plot_data_style(data, plotly=True)
        result['json_plots'] = json.dumps(data)
        result['plot_options'] = options

        results.append(result)
        if key is not None:
            cache[page] = dict(key=key, result={
                k: result[k] for k in RUN_LIST_KEYS
            })
    print()

    if copy:
        cache_file.write_text(json.dumps(cache))
    return results


# The keys of a result that the benchmark page lists.
RUN_LIST_KEYS = ('fname', 'fname_short', 'sysinfo', 'page', 'datasets')


@functools.cache
def _hash_files(*paths):
    """MD5 of the files in ``paths``, files or folders, ignoring caches."""
    hasher = hashlib.md5()
    for path in map(Path, paths):
        files = sorted(path.rglob("*")) if path.is_dir() else [path]
        for f in files:
            if f.is_file() and "__pycache__" not in f.parts:
                hasher.update(f.name.encode())
                hasher.update(f.read_bytes())
    return hasher.hexdigest()


def _render_key(fname, benchmark, template=None):
    """Key of a result page: its file, benchopt's rendering code and the
    benchmark's plot code and template, the inputs of the page."""
    benchopt_dir = Path(__file__).parents[1]
    code = [benchmark.benchmark_dir / d for d in CODE_DIRS] + [template]
    return "-".join([
        _hash_files(fname),
        _hash_files(benchopt_dir / "plotting", benchopt_dir / "results",
                    benchopt_dir / "benchmark.py"),
        _hash_files(*[d for d in code if d is not None and d.exists()]),
    ])


def get_sysinfo(df):
    """Get a dictionnary of the recorded system informations.

    System informations are sorted in 3 levels: main, sub and ter.
        - Main : cpu - ram - cuda.
            Displayed directly in the benchmark and result pages
            and can be filtered on.
        - Sub : platform - processor - number of threads.
            Displayed on click in the benchmark and results pages.
        - Ter : numpy - scipy.
            Displayed on click in the result page.

    Parameters
    ----------
    df : pandas.DataFrame
        recorded data from the Benchmark

    Returns
    -------
    sysinfo : dict
        Contains the three-level sytem informations.
    """

    def get_val(df, key):
        if key in df:
            if key == 'platform':
                return (
                    str(df["platform"].unique()[0]) +
                    str(df["platform-release"].unique()[0]) + "-" +
                    str(df["platform-architecture"].unique()[0])
                )
            else:
                df['version-numpy'] = df['version-numpy'].astype(str)
                val = df[key].unique()[0]
                if not pd.isnull(val):
                    return str(val)
                return ''
        else:
            return ''
    sysinfo = {
        level: {name: get_val(df, key) for key, name in keys}
        for level, keys in SYS_INFO.items()
    }
    return sysinfo


def render_index(benchmarks):
    """Render a result index home page for all rendered benchmarks.

    Parameters
    ----------
    benchmark : list of benchopt.Benchmark
        A list of all benchmarks that have been rendered.

    Returns
    -------
    rendered : str
        A str with the HTML code for the index page.
    """

    benchmarks.sort(key=lambda x: x.pretty_name)

    return Template(
        filename=str(TEMPLATE_INDEX), input_encoding="utf-8"
    ).render(
        benchmarks=benchmarks,
        nb_total_benchs=len(benchmarks),
        max_rows=15, static=STATIC,
        last_updated=datetime.now(),
    )


def render_benchmark(results, benchmark, home='index.html'):
    """Render a page indexing all runs for one benchmark.

    Parameters
    ----------
    results : list of Path
        List of all the run available for this benchmark.
    benchmark : benchopt.Benchmark
        Object to represent the benchmark.
    home : str
        URL of the home page.

    Returns
    -------
    rendered : str
        A str with the HTML code for the benchmark page.
    """

    return Template(
        filename=str(TEMPLATE_BENCHMARK), input_encoding="utf-8"
    ).render(
        results=results,
        benchmark=benchmark,
        max_rows=15,
        last_updated=datetime.now(),
        static=STATIC, home=home
    )


def render_all_results(results, benchmark, home='index.html',
                       template=None):
    """Create an html file containing the plots from a benchmark run.

    Parameters
    ----------
    results : list of dict
        List of all the run that have been rendered for this benchmark.
    benchmark : benchopt.Benchmark
        Object to represent the benchmark.
    home : str
        URL of the home page.
    template : str or Path, optional
        Mako template used to render each run, instead of the one of the
        benchmark config, ``result['template']``, or the default result page.
        It is rendered with the same variables as the default one:
        ``result``, ``benchmark``, ``static`` and ``home``.

    Returns
    -------
    htmls : list of str
        A List of str contraining the HTML code for each benchmark run.
    """
    htmls = []
    for result in results:
        # The template of the call, else the one of the benchmark config, which
        # falls back on the default one if it fails.
        page_template = template or result.get('template') or TEMPLATE_RESULT
        try:
            html = _render_result(page_template, result, benchmark, home)
        except Exception as e:
            if template is not None or page_template == TEMPLATE_RESULT:
                raise
            warnings.warn(f"Template {page_template} of {benchmark.name} "
                          f"failed, using the default one: {e}")
            html = _render_result(TEMPLATE_RESULT, result, benchmark, home)
        htmls.append(html)
    return htmls


def _render_result(template, result, benchmark, home):
    return Template(
        filename=str(template), input_encoding="utf-8", strict_undefined=True
    ).render(result=result, benchmark=benchmark, static=STATIC, home=home)


def _fetch_cached_run_list(new_results, benchmark_html):
    # Load/update and dump a cache of the previous new_results to maintain
    # an up to date list of runs.
    benchmark_html_cache = benchmark_html / 'cache_run_list.json'
    new_results = {
        str(r['fname']): {k: r[k] for k in RUN_LIST_KEYS}
        for r in new_results
    }
    if benchmark_html_cache.exists():
        results = json.loads(benchmark_html_cache.read_text())
    else:
        results = {}
    results.update(new_results)
    benchmark_html_cache.write_text(json.dumps(results))

    return list(results.values())


def plot_benchmark_html(
        fnames, benchmark, config=None, display=True, html_home=None,
        template=None
):
    """Plot a given benchmark as an HTML report. This function can either plot
    a single run or multiple ones.

    Parameters
    ----------
    fnames : list of Path or Path
        Name of the file in which the results are saved.
    benchmark : benchopt.Benchmark
        Object to represent the benchmark.
    config: dict (default: None)
        Configuration for the different kind of plots.
    display : bool
        If set to True, display the curves by opening
        the default browser.
    html_home : str
        Index of the HTML website. This default to the benchmark index. This
        argument can be used to pass the index file when generating the full
        result website.
    template : str or Path, optional
        Mako template for the result page, instead of the default one. See
        :func:`render_all_results`.
    """
    if isinstance(fnames, Path):
        fnames = [fnames]

    # Get HTML root folder for the benchmark and setup the different path.
    if html_home is None:
        html_root = benchmark.get_output_folder()
        bench_index = (html_root / benchmark.name).with_suffix('.html')
        html_home = bench_index
        copy = False
    else:
        html_root = html_home.parent
        bench_index = (html_root / benchmark.name).with_suffix('.html')
        copy = True

    # Make the link relative
    html_home = quote(str(html_home.relative_to(html_root)))

    # Create the figures and render the page as a html.
    print("Rendering benchmark results...")
    results = get_results(fnames, html_root, benchmark, config, copy=copy)
    # Pages up to date on the result website have no plot data to render.
    rendered = [r for r in results if 'json_plots' in r]
    htmls = render_all_results(
        rendered, benchmark, home=html_home, template=template
    )
    print("done")

    # Save the resulting page in the HTML folder
    for result, html in zip(rendered, htmls):
        result_filename = html_root / result['page']
        result_filename.parent.mkdir(exist_ok=True)
        print(f"Writing results to {result_filename}")
        with open(result_filename, "w", encoding="utf-8") as f:
            f.write(html)

    if copy:
        run_list = results
    else:
        run_list = _fetch_cached_run_list(results, html_root)

    # Fetch run list from the benchmark and update the benchmark front page.
    rendered = render_benchmark(run_list, benchmark, home=html_home)
    print(f"Writing {benchmark.name} index to {bench_index}")
    with open(bench_index, "w", encoding="utf-8") as f:
        f.write(rendered)

    # Display the file in the default browser
    if display:
        result_filename = (html_root / results[-1]['page']).absolute()
        webbrowser.open_new_tab(result_filename.as_uri())


def _fetch_benchmark_code(benchmark_dir):
    """Download the folders in ``CODE_DIRS`` and the templates named by the
    results from the GitHub repo of a benchmark, at the HEAD of its default
    branch, in ``benchmark_dir``.

    The repo is the ``url`` of ``benchmark_meta.json``. The ``github_token``
    setting, else ``GITHUB_TOKEN``, raises GitHub's API rate limit. On failure,
    warn and keep the folders as they are.
    """
    meta = json.loads((benchmark_dir / "benchmark_meta.json").read_text())
    match = re.match(
        r"https://github\.com/([^/]+)/([^/#?]+?)(\.git)?/?$",
        meta.get("url") or ""
    )
    if match is None:
        return
    owner, repo = match.group(1, 2)
    headers = {"Accept": "application/vnd.github+json"}
    # The token of `benchopt publish`, else the one of GitHub Actions.
    token = get_setting("github_token") or os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = Request(
        f"https://api.github.com/repos/{owner}/{repo}/tarball", headers=headers
    )
    try:
        with urlopen(request, timeout=60) as response:
            archive = tarfile.open(fileobj=io.BytesIO(response.read()))
    except OSError as e:
        warnings.warn(f"Could not fetch the code of {owner}/{repo}: {e}")
        return

    # The templates named in the metadata of the results, as path parts to
    # compare with the archive members.
    templates = set()
    for f in (benchmark_dir / 'outputs').glob('*.parquet'):
        template = get_parquet_metadata(f).get('html_template')
        if template is not None:
            templates.add(Path(template).parts)
    for folder in CODE_DIRS:
        shutil.rmtree(benchmark_dir / folder, ignore_errors=True)
    with archive:
        for member in archive.getmembers():
            # Drop the top folder, named after the repo and the commit.
            parts = Path(member.name).parts[1:]
            in_code = len(parts) > 1 and parts[0] in CODE_DIRS
            if (member.isfile() and (in_code or parts in templates)
                    and ".." not in parts):
                target = benchmark_dir.joinpath(*parts)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(archive.extractfile(member).read())


def plot_benchmark_html_all(patterns=(), benchmark_paths=(), root=None,
                            display=True):
    """Generate a HTML report for multiple benchmarks.

    This utility is the one used to create https://benchopt.github.io/results.
    It will open all benchmarks in `root` and create a website to browse them.

    Parameters
    ----------
    patterns : tuple of str
        Only include result files that match the provided patterns.
    benchmark_paths : tuple of Path
        Explicitly provides the benchmarks that should be display in the
        report.
    root : Path | None
        If no benchmarks is provided, list all directory in root that have
        a `outputs` folder and generate the report.
    display : bool
        If set to True, open the HTML report in default browser.

    Returns
    -------
    None
    """
    # Parse the arguments and get the list of benchmarks and patterns.
    if not benchmark_paths:
        benchmark_paths = [
            f for f in Path(root).iterdir()
            if f.is_dir() and (f / 'outputs').is_dir()
        ]
    benchmark_paths = [
        Path(b).resolve() for b in benchmark_paths if Path(b).name != 'html'
    ]
    if not patterns:
        patterns = ['*']

    if len(benchmark_paths) == 0:
        raise ValueError(
            "Could not find any benchmark to render. Check that the provided "
            "root folder contains at least one benchmark."
        )

    # Published benchmarks only have their results: fetch their plot code.
    for path in benchmark_paths:
        if not (path / "objective.py").exists():
            _fetch_benchmark_code(path)

    benchmarks = [
        Benchmark(p, allow_meta_from_json=True)
        for p in benchmark_paths
    ]

    # make sure the `html` folder exists
    html_root = DEFAULT_HTML_DIR
    index_filename = html_root / 'index.html'
    (html_root / OUTPUTS).mkdir(exist_ok=True, parents=True)

    # Loop over all benchmark paths to create the associated result pages
    for benchmark_path, benchmark in zip(benchmark_paths, benchmarks):
        print(f'Rendering benchmark: {benchmark}')
        result_files = list(filter(
            lambda path: any(path.match(p) for p in patterns),
            benchmark.get_result_files('all')
        ))
        # Store the number of rendered results so we can easily generate the
        # index page with the number of available result files.
        benchmark.n_runs = len(result_files)
        # Each benchmark has its own `benchmark_utils`, imported by its plots.
        for name in list(sys.modules):
            if name.split('.')[0] == PACKAGE_NAME:
                del sys.modules[name]
        benchmark.set_benchmark_module()
        if len(result_files) > 0:
            plot_benchmark_html(
                result_files, benchmark, config=None, display=False,
                html_home=index_filename
            )

        reset_solver_styles()

    # Create an index that lists all benchmarks.
    rendered = render_index(benchmarks)
    print(f"Writing index to {index_filename}")
    with open(index_filename, "w", encoding="utf-8") as f:
        f.write(rendered)

    # Display the file in the default browser
    if display:
        webbrowser.open_new_tab(index_filename.absolute().as_uri())
