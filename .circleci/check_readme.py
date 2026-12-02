"""Check that the README is consistent with the doc built in doc/_build/html.

The README must contain the agent prompt of the landing page, and each of its
links to https://benchopt.github.io/dev/ must point to an existing page and
anchor.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).parents[1]
HTML = ROOT / "doc" / "_build" / "html"

readme = (ROOT / "README.rst").read_text()
prompt = (ROOT / "doc" / "start_project_prompt.txt").read_text()
errors = [
    f"README is missing the prompt line: {line}"
    for line in prompt.splitlines() if line.strip() and line not in readme
]
DEV_LINK = r"https://benchopt\.github\.io/dev/([^\s>`]*)"
for url in sorted(set(re.findall(DEV_LINK, readme))):
    page, _, anchor = url.partition("#")
    path = HTML / (page or "index.html")
    if path.is_dir():
        path = path / "index.html"
    if not path.exists():
        errors.append(f"README links to a missing page: {url}")
    elif anchor and f'id="{anchor}"' not in path.read_text():
        errors.append(f"README links to a missing anchor: {url}")

print("\n".join(errors) or "README is consistent with the doc.")
sys.exit(bool(errors))
