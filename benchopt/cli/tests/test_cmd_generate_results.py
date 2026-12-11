import io
import json
import shutil
import tarfile
from textwrap import dedent
from contextlib import contextmanager
from pathlib import Path

import pytest

from benchopt.plotting import generate_html
from benchopt.results.parquet import update_metadata
from benchopt.utils.temp_benchmark import temp_benchmark

from benchopt.tests.utils import CaptureCmdOutput

from benchopt.cli.main import run
from benchopt.cli.helpers import clean
from benchopt.cli.process_results import generate_results


class TestGenerateResultCmd:

    @classmethod
    def setup_class(cls):
        "Make sure at least one result file is available"
        cls.ctx = temp_benchmark()
        cls.bench = cls.ctx.__enter__()
        cmd = f"{cls.bench.benchmark_dir} -d test-dataset -n 2 -r 1 --no-plot"
        with CaptureCmdOutput(delete_result_files=False) as out:
            clean([str(cls.bench.benchmark_dir)], standalone_mode=False)
            run(f"{cmd} --output out1".split(), standalone_mode=False)
            run(f"{cmd} --output out2".split(),
                standalone_mode=False)
        assert len(out.result_files) == 2, out
        cls.result_files = out.result_files

    @classmethod
    def teardown_class(cls):
        "Delete the result files created in setup_class."
        for f in cls.result_files:
            Path(f).unlink()

    def test_call(self):

        with CaptureCmdOutput() as out:
            generate_results([
                '--root', str(self.bench.benchmark_dir.parent), '--no-display'
            ], 'benchopt', standalone_mode=False)

        assert len(out.result_files) == 2 + len(self.result_files), \
            out.raw_output
        html_index = [f for f in out.result_files if 'index' in f]
        html_benchmark = [
            f for f in out.result_files
            if f"{self.bench.benchmark_dir.name}.html" in f
        ]
        html_results = [f for f in out.result_files if 'out' in f]
        assert len(html_index) == 1, out.raw_output
        assert len(html_benchmark) == 1, out.raw_output
        assert len(html_results) == len(self.result_files), out.raw_output
        for f in self.result_files:
            basename = Path(f).stem
            assert any(basename in res for res in html_results)

    def test_published_benchmark(self, tmp_path, monkeypatch):
        # A published benchmark only has its results: the custom plots, the
        # benchmark_utils they import and the template come from its repo.
        bench_dir = tmp_path / "published"
        (bench_dir / "outputs").mkdir(parents=True)
        url = "https://github.com/o/published"
        (bench_dir / "benchmark_meta.json").write_text(json.dumps(
            {"pretty_name": "Published", "url": url}
        ))
        result_file = bench_dir / "outputs" / "run.parquet"
        shutil.copy(self.result_files[0], result_file)
        update_metadata(result_file, {
            "plots": ["objective_curve", "good", "bad"],
            "html_template": "templates/page.mako.html",
        })

        plot = dedent("""
            from benchopt import BasePlot
            from benchmark_utils import LABEL

            class Plot(BasePlot):
                name = "{name}"
                type = "table"
                options = {{}}

                def plot(self, df):
                    {body}

                def get_metadata(self, df):
                    return {{"title": "t", "columns": ["c"]}}
        """)
        files = {
            "plots/good.py": plot.format(
                name="good", body="return [[LABEL]]"
            ),
            "plots/bad.py": plot.format(name="bad", body="raise ValueError"),
            "benchmark_utils/__init__.py": "LABEL = 'from-utils'",
            "templates/page.mako.html": "custom ${result['kinds']}",
            "solvers/s.py": "not fetched",
        }
        archive = io.BytesIO()
        with tarfile.open(fileobj=archive, mode="w:gz") as tar:
            for name, content in files.items():
                info = tarfile.TarInfo(f"o-r-sha/{name}")
                info.size = len(content.encode())
                tar.addfile(info, io.BytesIO(content.encode()))

        @contextmanager
        def urlopen(request, timeout):
            assert request.full_url.endswith("/repos/o/published/tarball")
            yield io.BytesIO(archive.getvalue())

        monkeypatch.setattr(generate_html, "urlopen", urlopen)
        monkeypatch.chdir(tmp_path)
        cmd = ['--root', str(tmp_path), '--no-display']
        with CaptureCmdOutput(delete_result_files=False) as out:
            with pytest.warns(UserWarning, match="Skipping plot 'bad'"):
                generate_results(cmd, 'benchopt', standalone_mode=False)

        assert not (bench_dir / "solvers").exists()
        page = tmp_path / "html" / "published_published_run.html"
        assert page.read_text() == "custom ['objective_curve', 'good']"

        # Unchanged results are not rendered again, but still listed.
        with CaptureCmdOutput() as out:
            generate_results(cmd, 'benchopt', standalone_mode=False)
            index = tmp_path / "html" / "published.html"
            assert "published_run" in index.read_text()
        assert not any("published_run" in f for f in out.result_files)
