"""Strict request boundary for bounded, cancellable host-file reads."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path
from typing import Literal

from ricky.tools.base import ToolContext, ToolResult
from ricky.tools.builtin import _file_worker
from ricky.tools.builtin._file_worker import FileReadRequest, FileReadResponse
from ricky.tools.builtin._process import run_captured


async def read_operation(
    ctx: ToolContext,
    operation: Literal["read", "list", "glob", "grep"],
    root: Path,
    **arguments: object,
) -> ToolResult:
    settings = ctx.settings.file_tools
    request = FileReadRequest.model_validate(
        {
            "operation": operation,
            "root": str(root),
            "cwd": str(ctx.cwd.resolve()),
            "scan_entry_limit": settings.scan_entry_limit,
            "scan_byte_limit": settings.scan_byte_limit,
            "result_char_limit": settings.result_char_limit,
            **arguments,
        }
    )
    captured = await run_captured(
        asyncio.create_subprocess_exec(
            sys.executable,
            "-I",
            # The packaged script is self-contained: importing it via -m would
            # initialize the whole tools package in every disposable process.
            str(Path(_file_worker.__file__).resolve()),
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            start_new_session=True,
        ),
        timeout=settings.timeout_seconds,
        # UTF-8 plus JSON escaping can expand a bounded character result. The
        # capture splits its budget between stdout and stderr.
        byte_limit=settings.result_char_limit * 12 + 16_384,
        stdin=request.model_dump_json().encode(),
    )
    if captured.timed_out:
        return ToolResult(
            content=(
                f"File operation timed out after {settings.timeout_seconds:g}s; "
                "the scan is incomplete. Narrow the path or simplify the regex."
            ),
            is_error=True,
        )
    if captured.returncode or captured.stdout_omitted:
        return ToolResult(
            content="File operation failed; scan results are incomplete.", is_error=True
        )
    result = FileReadResponse.model_validate_json(captured.stdout)
    return ToolResult(content=result.content, is_error=result.is_error)
