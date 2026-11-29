"""One disposable worker for bounded host-file reads and Python regex execution."""

from __future__ import annotations

import fnmatch
import os
import re
import sys
from collections.abc import Iterator
from functools import cache
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class FileReadRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    operation: Literal["read", "list", "glob", "grep"]
    root: str
    cwd: str
    include_hidden: bool = False
    pattern: str = ""
    regex: str = ""
    offset: int = Field(default=1, ge=1)
    limit: int = Field(default=200, ge=1, le=1000)
    max_results: int = Field(default=200, ge=1, le=1000)
    scan_entry_limit: int = Field(ge=1)
    scan_byte_limit: int = Field(ge=1)
    result_char_limit: int = Field(ge=1000)


class FileReadResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    content: str
    is_error: bool = False


class _LimitReached(Exception):
    pass


class _Scan:
    def __init__(self, request: FileReadRequest) -> None:
        self.request = request
        self.entries = 0
        self.bytes = 0
        self.lines: list[str] = []
        self.characters = 0
        self.skipped = 0
        self.binary = 0

    def add(self, line: str) -> None:
        if self.characters + len(line) + 1 > self.request.result_char_limit:
            raise _LimitReached("result character ceiling reached; narrow the requested range")
        self.lines.append(line)
        self.characters += len(line) + 1

    def children(self, root: Path) -> list[os.DirEntry[str]]:
        entries: list[os.DirEntry[str]] = []
        with os.scandir(root) as directory:
            for item in directory:
                self.entries += 1
                if self.entries > self.request.scan_entry_limit:
                    raise _LimitReached("scan entry ceiling reached; narrow the directory")
                if not self.request.include_hidden and item.name.startswith("."):
                    continue
                entries.append(item)
        return sorted(entries, key=lambda item: item.name)

    def walk(self, root: Path, *, depth: int | None = None) -> Iterator[Path]:
        stack: list[tuple[Path, int]] = [(root, 0)]
        while stack:
            directory, level = stack.pop()
            try:
                children = self.children(directory)
            except OSError:
                self.skipped += 1
                continue
            descend: list[tuple[Path, int]] = []
            for entry in children:
                path = Path(entry.path)
                yield path
                try:
                    if (depth is None or level + 1 < depth) and entry.is_dir(follow_symlinks=False):
                        descend.append((path, level + 1))
                except OSError:
                    self.skipped += 1
            stack.extend(reversed(descend))

    def file_lines(self, path: Path) -> Iterator[tuple[int, str]]:
        with path.open("rb") as source:
            number = 0
            while True:
                remaining = self.request.scan_byte_limit - self.bytes
                # Bound even a single newline-free binary/log line before decode.
                chunk_limit = min(remaining + 1, self.request.result_char_limit * 4 + 1)
                raw = source.readline(chunk_limit)
                if not raw:
                    break
                self.bytes += len(raw)
                if self.bytes > self.request.scan_byte_limit:
                    raise _LimitReached("scan byte ceiling reached; narrow the file range or path")
                if len(raw) == chunk_limit and not raw.endswith(b"\n"):
                    raise _LimitReached("a line exceeds the bounded read capacity")
                if self.request.operation == "grep" and b"\x00" in raw:
                    self.binary += 1
                    break
                number += 1
                yield number, raw.decode("utf-8", errors="replace").rstrip("\r\n")

    def result(self, notice: str | None = None, *, error: bool = False) -> FileReadResponse:
        empty = "[no matches]" if self.request.operation in {"grep", "glob"} else "[empty]"
        content = "\n".join(self.lines) or empty
        if notice:
            content += f"\n[Incomplete: {notice}.]"
        if self.skipped:
            content += f"\n[Incomplete: {self.skipped} unreadable entries were skipped.]"
        if self.binary:
            content += f"\n[Skipped {self.binary} binary file(s); only text files were searched.]"
        return FileReadResponse(content=content, is_error=error)


def _display(request: FileReadRequest, path: Path) -> str:
    cwd = Path(request.cwd)
    return str(path.relative_to(cwd)) if path.is_relative_to(cwd) else str(path)


def _matches(path: Path, pattern: str) -> bool:
    parts, glob = path.parts, Path(pattern).parts

    @cache
    def match(i: int, j: int) -> bool:
        if j == len(glob):
            return i == len(parts)
        if glob[j] == "**":
            return match(i, j + 1) or (i < len(parts) and match(i + 1, j))
        return i < len(parts) and fnmatch.fnmatchcase(parts[i], glob[j]) and match(i + 1, j + 1)

    return match(0, 0)


def execute(request: FileReadRequest) -> FileReadResponse:
    scan = _Scan(request)
    root = Path(request.root)
    try:
        if request.operation == "read":
            for number, line in scan.file_lines(root):
                if number >= request.offset:
                    scan.add(f"{number}: {line}")
                    if number >= request.offset + request.limit - 1:
                        break
        elif request.operation == "list":
            for entry in scan.children(root):
                scan.add(entry.name + ("/" if entry.is_dir() else ""))
        elif request.operation == "glob":
            parts = Path(request.pattern).parts
            depth = None if "**" in parts else len(parts)
            for path in scan.walk(root, depth=depth):
                if not _matches(path.relative_to(root), request.pattern):
                    continue
                resolved = path.resolve()
                if not resolved.is_relative_to(root):
                    continue
                if not request.include_hidden and any(
                    part.startswith(".") for part in resolved.relative_to(root).parts
                ):
                    continue
                if len(scan.lines) >= request.max_results:
                    raise _LimitReached("match limit reached; more paths exist, narrow the pattern")
                scan.add(_display(request, resolved))
        else:
            pattern = re.compile(request.regex)
            root_is_file = root.is_file()
            if not root_is_file and not root.is_dir():
                raise FileNotFoundError
            paths = iter([root]) if root_is_file else scan.walk(root)
            for path in paths:
                try:
                    resolved = path.resolve()
                    if not root_is_file and not resolved.is_relative_to(root):
                        continue
                    scoped = Path(resolved.name) if root_is_file else resolved.relative_to(root)
                    if not request.include_hidden and any(p.startswith(".") for p in scoped.parts):
                        continue
                    if not resolved.is_file():
                        continue
                    for number, line in scan.file_lines(resolved):
                        if pattern.search(line):
                            if len(scan.lines) >= request.max_results:
                                raise _LimitReached(
                                    "match limit reached; more matches exist, narrow the query"
                                )
                            scan.add(f"{_display(request, resolved)}:{number}: {line}")
                except OSError:
                    scan.skipped += 1
    except _LimitReached as exc:
        return scan.result(str(exc))
    except re.error as exc:
        return scan.result(f"invalid regex: {exc.msg} at position {exc.pos}", error=True)
    except (OSError, ValueError) as exc:
        return scan.result(f"file operation failed ({type(exc).__name__})", error=True)
    return scan.result()


if __name__ == "__main__":
    request = FileReadRequest.model_validate_json(sys.stdin.buffer.read())
    sys.stdout.write(execute(request).model_dump_json())
