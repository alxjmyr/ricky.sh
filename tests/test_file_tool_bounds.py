"""Bounded scans and real ownership of cancellable native file reads."""

from __future__ import annotations

import asyncio
import subprocess
import sys
from contextlib import suppress
from pathlib import Path

import pytest

from ricky.agent import AgentSession
from ricky.config import RickySettings
from ricky.tools.base import ToolContext
from ricky.tools.builtin import _file_worker
from ricky.tools.builtin._file_worker import FileReadRequest, FileReadResponse, execute
from ricky.tools.builtin.files import GrepSearchParams, GrepSearchTool, ReadFileParams, ReadFileTool


def request(root: Path, **kwargs) -> FileReadRequest:
    return FileReadRequest.model_validate(
        {
            "operation": "grep",
            "root": str(root),
            "cwd": str(root),
            "scan_entry_limit": 100,
            "scan_byte_limit": 10_000,
            "result_char_limit": 1_000,
            **kwargs,
        }
    )


@pytest.mark.parametrize("operation", ["grep", "glob"])
def test_search_reports_actual_omission_but_not_an_exact_limit(tmp_path: Path, operation: str):
    (tmp_path / "a.txt").write_text("match\n")
    args = request(tmp_path, operation=operation, pattern="*.txt", regex="match", max_results=1)
    assert "Incomplete" not in execute(args).content
    (tmp_path / "b.txt").write_text("match\n")
    result = execute(args)
    assert "a.txt" in result.content
    assert "Incomplete: match limit reached" in result.content


def test_hidden_directories_are_pruned_before_descent(tmp_path: Path):
    hidden = tmp_path / ".cache"
    hidden.mkdir()
    for index in range(20):
        (hidden / f"{index}.txt").write_text("match\n")
    (tmp_path / "visible.txt").write_text("match\n")
    result = execute(request(tmp_path, regex="match", scan_entry_limit=2))
    assert result.content == "visible.txt:1: match"


def test_line_reads_stop_at_requested_range_and_report_scan_limits(tmp_path: Path):
    source = tmp_path / "large.txt"
    source.write_bytes(b"first\n" + b"x" * 2_000_000)
    first = execute(request(source, operation="read", limit=1, scan_byte_limit=10))
    assert first.content == "1: first"
    later = execute(request(source, operation="read", offset=2, scan_byte_limit=10))
    assert "Incomplete" in later.content
    assert len(later.content) < 1_000


def test_binary_and_unreadable_scans_do_not_claim_complete_text_results(tmp_path: Path):
    (tmp_path / "binary").write_bytes(b"\x00match")
    (tmp_path / "text").write_text("match\n")
    result = execute(request(tmp_path, regex="match"))
    assert "text:1: match" in result.content
    assert "Skipped 1 binary" in result.content
    limited = execute(request(tmp_path, regex="match", scan_entry_limit=1))
    assert "Incomplete: scan entry ceiling" in limited.content


def context(tmp_path: Path) -> ToolContext:
    settings = RickySettings()
    return ToolContext(
        cwd=tmp_path,
        settings=settings,
        session=AgentSession.create(settings, profile_scope=settings.resolve_profile_scope()),
    )


async def test_read_worker_ignores_project_python_package_and_pythonpath(tmp_path, monkeypatch):
    launches = []
    original = asyncio.create_subprocess_exec

    async def capture(*args, **kwargs):
        launches.append(args)
        return await original(*args, **kwargs)

    monkeypatch.setattr(asyncio, "create_subprocess_exec", capture)
    hostile = tmp_path / "ricky"
    hostile.mkdir()
    marker = tmp_path / "executed"
    (hostile / "__init__.py").write_text(
        f"from pathlib import Path\nPath({str(marker)!r}).write_text('unsafe')\n"
    )
    (tmp_path / "safe.txt").write_text("safe")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PYTHONPATH", str(tmp_path))
    result = await ReadFileTool().run(ReadFileParams(path="safe.txt"), context(tmp_path))
    assert result.content == "1: safe"
    assert not marker.exists()
    assert launches == [(sys.executable, "-I", str(Path(_file_worker.__file__).resolve()))]


def test_standalone_worker_never_imports_the_harness(tmp_path: Path):
    source = tmp_path / "tiny.txt"
    source.write_text("evidence\n")
    # Catch expensive package initialization deterministically instead of using
    # a wall-clock threshold that varies with the host's parallel test load.
    bootstrap = """
import runpy
import sys
class BlockHarness:
    def find_spec(self, fullname, path=None, target=None):
        if fullname == 'ricky' or fullname.startswith('ricky.'):
            raise AssertionError('worker imported the harness: ' + fullname)
sys.meta_path.insert(0, BlockHarness())
runpy.run_path(sys.argv[1], run_name='__main__')
"""
    result = subprocess.run(
        [sys.executable, "-I", "-c", bootstrap, str(Path(_file_worker.__file__).resolve())],
        input=request(source, operation="read").model_dump_json(),
        capture_output=True,
        text=True,
        check=True,
        timeout=10,
        cwd=tmp_path,
    )
    response = FileReadResponse.model_validate_json(result.stdout)
    assert response.content == "1: evidence"
    assert not response.is_error


@pytest.mark.parametrize("interrupt", ["timeout", "cancel"])
async def test_pathological_regex_is_owned_outside_event_loop(tmp_path, monkeypatch, interrupt):
    (tmp_path / "adversarial.txt").write_text("a" * 200 + "!\n")
    ctx = context(tmp_path)
    ctx.settings.file_tools.timeout_seconds = 1 if interrupt == "timeout" else 15
    started = asyncio.Event()
    processes = []
    original = asyncio.create_subprocess_exec

    async def capture(*args, **kwargs):
        process = await original(*args, **kwargs)
        processes.append(process)
        started.set()
        return process

    monkeypatch.setattr(asyncio, "create_subprocess_exec", capture)
    task = asyncio.create_task(
        GrepSearchTool().run(GrepSearchParams(regex="(a+)+$", path="adversarial.txt"), ctx)
    )
    try:
        await asyncio.wait_for(started.wait(), 5)
        responsive = asyncio.Event()
        asyncio.get_running_loop().call_soon(responsive.set)
        await asyncio.wait_for(responsive.wait(), 1)
        if interrupt == "cancel":
            task.cancel()
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await asyncio.wait_for(asyncio.shield(task), 5)
        else:
            result = await asyncio.wait_for(asyncio.shield(task), 5)
            assert result.is_error
            assert "timed out" in result.content and "incomplete" in result.content
        assert processes[0].returncode is not None
    finally:
        if not task.done():
            task.cancel()
        with suppress(asyncio.CancelledError):
            await asyncio.wait_for(task, 5)
