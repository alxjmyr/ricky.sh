"""Owned subprocess capture with bounded memory and joined process-group cleanup."""

from __future__ import annotations

import asyncio
import os
import signal
from collections.abc import Coroutine
from contextlib import suppress
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class CapturedProcess:
    returncode: int
    stdout: bytes
    stderr: bytes
    stdout_omitted: int
    stderr_omitted: int
    timed_out: bool = False


class _Capture:
    def __init__(self, limit: int) -> None:
        self.head_limit = (limit + 1) // 2
        self.tail_limit = limit // 2
        self.head = bytearray()
        self.tail = bytearray()
        self.total = 0

    def add(self, chunk: bytes) -> None:
        self.total += len(chunk)
        head_count = min(len(chunk), self.head_limit - len(self.head))
        self.head.extend(chunk[:head_count])
        self.tail.extend(chunk[head_count:])
        if len(self.tail) > self.tail_limit:
            del self.tail[: len(self.tail) - self.tail_limit]

    @property
    def omitted(self) -> int:
        return self.total - len(self.head) - len(self.tail)

    def bytes(self) -> bytes:
        marker = (
            f"\n[output limit: {self.omitted} bytes omitted between head and tail]\n".encode()
            if self.omitted
            else b""
        )
        return bytes(self.head) + marker + bytes(self.tail)


async def _drain(reader: asyncio.StreamReader, capture: _Capture) -> None:
    while chunk := await reader.read(64 * 1024):
        capture.add(chunk)


async def _capture(process: asyncio.subprocess.Process, byte_limit: int) -> CapturedProcess:
    assert process.stdout is not None and process.stderr is not None
    stdout = _Capture((byte_limit + 1) // 2)
    stderr = _Capture(byte_limit // 2)
    async with asyncio.TaskGroup() as group:
        group.create_task(_drain(process.stdout, stdout))
        group.create_task(_drain(process.stderr, stderr))
        group.create_task(process.wait())
    assert process.returncode is not None
    return CapturedProcess(
        returncode=process.returncode,
        stdout=stdout.bytes(),
        stderr=stderr.bytes(),
        stdout_omitted=stdout.omitted,
        stderr_omitted=stderr.omitted,
    )


async def _settle[T](task: asyncio.Task[T]) -> tuple[T, bool]:
    interrupted = False
    while not task.done():
        try:
            await asyncio.shield(task)
        except asyncio.CancelledError:
            interrupted = True
    return task.result(), interrupted


def _kill(process: asyncio.subprocess.Process) -> None:
    with suppress(ProcessLookupError):
        os.killpg(process.pid, signal.SIGKILL)


async def run_captured(
    launch: Coroutine[Any, Any, asyncio.subprocess.Process],
    *,
    timeout: float,
    byte_limit: int,
    stdin: bytes | None = None,
) -> CapturedProcess:
    """Drain both pipes, preserving bounded head/tail output even during cleanup.

    The launch must use ``start_new_session=True`` and captured stdout/stderr.
    Cancellation never releases an owned process or its pipe readers early.
    """
    startup = asyncio.create_task(launch)
    try:
        process = await asyncio.shield(startup)
    except asyncio.CancelledError:
        try:
            process, _ = await _settle(startup)
        except OSError:
            raise asyncio.CancelledError from None
        _kill(process)
        await _settle(asyncio.create_task(_capture(process, byte_limit)))
        raise

    operation = asyncio.create_task(_capture(process, byte_limit))
    try:
        async with asyncio.timeout(timeout):
            if stdin is not None:
                assert process.stdin is not None
                process.stdin.write(stdin)
                await process.stdin.drain()
                process.stdin.close()
            return await asyncio.shield(operation)
    except (TimeoutError, asyncio.CancelledError) as exc:
        _kill(process)
        result, interrupted = await _settle(operation)
        if isinstance(exc, asyncio.CancelledError) or interrupted:
            raise asyncio.CancelledError from None
        return CapturedProcess(
            returncode=result.returncode,
            stdout=result.stdout,
            stderr=result.stderr,
            stdout_omitted=result.stdout_omitted,
            stderr_omitted=result.stderr_omitted,
            timed_out=True,
        )
    except BaseException:
        _kill(process)
        with suppress(Exception):
            await _settle(operation)
        await _settle(asyncio.create_task(process.wait()))
        raise
