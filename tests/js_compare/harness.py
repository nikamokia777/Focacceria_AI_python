"""Calls the old JavaScript code (tests/reference_js: the Cloudflare Worker's files) through Node, to compare its answers with the Python port."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

OLD_SRC = Path(__file__).resolve().parents[1] / "reference_js"
RUNNER = Path(__file__).resolve().parent / "run.mjs"
NODE = shutil.which("node")

needs_node = pytest.mark.skipif(not NODE or not OLD_SRC.is_dir(), reason="needs Node (the old code is in tests/reference_js)")


def run_js(module: str, calls: list, store: dict | None = None, env: dict | None = None) -> list:
    job = {"module": module, "calls": [{"fn": fn, "args": args} for fn, args in calls], "store": store or {}, "env": env or {}}
    p = subprocess.run([NODE, str(RUNNER), str(OLD_SRC)], input=json.dumps(job, ensure_ascii=False), capture_output=True,
                       text=True, encoding="utf-8", timeout=60)
    if p.returncode != 0:
        raise AssertionError("old code failed: " + p.stderr[-2000:])
    return json.loads(p.stdout)


def same(a, b) -> bool:
    """Equal as JSON (1 and 1.0 count as the same number)."""
    return json.loads(json.dumps(a)) == json.loads(json.dumps(b))
