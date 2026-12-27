"""Per-case checkpoints for the local Windows runner only."""
import ast
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]


def fingerprint():
    digest = hashlib.sha256()
    digest.update(repr((sys.executable, sys.version, sys.platform)).encode())
    for dep in sorted((d.name or "", d.version or "") for d in importlib.metadata.distributions()):
        digest.update(repr(dep).encode())
    for base, dirs, files in os.walk(ROOT):
        dirs[:] = sorted(d for d in dirs if d not in {
            ".git", ".venv", "venv", "__pycache__", ".pytest_cache", "test-sonuclari",
            ".validation", ".mypy_cache", ".ruff_cache", ".tox", ".nox"})
        for file in sorted(files):
            path = Path(base) / file
            if path.suffix in {".pyc", ".pyo"}:
                continue
            data = path.read_bytes()
            if path.suffix == ".py":
                ast.parse(data, filename=str(path))
            digest.update(path.relative_to(ROOT).as_posix().encode() + b"\0")
            digest.update(hashlib.sha256(data).digest())
    return digest.hexdigest()


def pytest_addoption(parser):
    parser.addoption("--pp-state")
    parser.addoption("--pp-mode", default="new")
    parser.addoption("--pp-suite")


def pytest_configure(config):
    if config.getoption("--pp-state"):
        config.pluginmanager.register(Checkpoint(config))


class Checkpoint:
    def __init__(self, config):
        self.path = Path(config.getoption("--pp-state"))
        self.mode = config.getoption("--pp-mode")
        self.suite = config.getoption("--pp-suite")
        self.previous_signature = None
        self.results = {}
        self.pending = {}
        self.signature = fingerprint()
        self.header = {"suite": self.suite, "signature": self.signature,
                       "options": os.environ.get("PYTEST_ADDOPTS", "")}
        if self.mode != "new":
            lines = self.path.read_text("utf8").splitlines()
            old = json.loads(lines[0])
            self.previous_signature = old["signature"] if old == self.header else None
            if old["suite"] != self.suite:
                raise pytest.UsageError("Session suite mismatch")
            if self.mode == "failed" or old == self.header:
                for line in lines[1:]:
                    node, status = json.loads(line)
                    self.results[node] = status
            else:
                print("Kaynak veya ortam degisti. Profil bastan calisacak.")
        if not config.option.collectonly and (self.mode == "new" or (self.mode == "resume" and old != self.header)):
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.header) + "\n", "utf8")
            tmp.replace(self.path)

    @pytest.hookimpl(trylast=True)
    def pytest_collection_modifyitems(self, config, items):
        ids = {i.nodeid for i in items}
        if config.option.collectonly:
            return
        if self.mode == "failed":
            failed = {n for n, s in self.results.items() if s == "failed"}
            cached = config.cache.get("cache/lastfailed", {})
            if not failed or not failed <= ids:
                raise pytest.UsageError("Kayitli basarisiz test yok veya test kimligi degisti.")
            # A crashed pytest process may not have flushed lastfailed.
            selected = [i for i in items if i.nodeid in failed]
            selected.sort(key=lambda i: i.nodeid not in cached)
        else:
            selected = [i for i in items if self.results.get(i.nodeid) not in ("passed", "skipped")]
        if self.mode == "resume" and not selected:
            raise pytest.UsageError("Devam edilecek test kalmadi.")
        chosen = set(selected)
        config.hook.pytest_deselected(items=[i for i in items if i not in chosen])
        items[:] = selected
        self.total = len(selected) if self.mode == "failed" else len(ids)
        self.counts = {s: 0 for s in ("passed", "failed", "skipped")}
        if self.mode == "resume":
            for node in ids:
                status = self.results.get(node)
                if status in ("passed", "skipped"):
                    self.counts[status] += 1
        self.progress()

    def progress(self):
        done = sum(self.counts.values())
        print(f"\nPP_STAGE {self.suite} {done}/{self.total} {100*done/max(1,self.total):.2f}% "
              f"gecen={self.counts['passed']} basarisiz={self.counts['failed']} "
              f"atlanan={self.counts['skipped']}", flush=True)

    def pytest_runtest_logreport(self, report):
        node = report.nodeid
        if report.failed:
            self.pending[node] = "failed"
        elif report.skipped:
            self.pending.setdefault(node, "skipped")
        elif report.when == "call" and report.passed:
            self.pending.setdefault(node, "passed")
        if report.when == "teardown":
            status = self.pending.pop(node, None)
            if status is None:
                return
            self.counts[status] += 1
            if self.mode != "failed" or self.signature == self.previous_signature:
                with self.path.open("a", encoding="utf8") as stream:
                    stream.write(json.dumps([node, status]) + "\n")
            self.progress()

