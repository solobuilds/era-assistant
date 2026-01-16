from __future__ import annotations

import fnmatch
import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


class FileManagerError(RuntimeError):
    pass


@dataclass(frozen=True)
class FileEntry:
    path: str
    name: str
    is_dir: bool
    is_file: bool
    size_bytes: Optional[int]
    modified_epoch: Optional[float]
    created_epoch: Optional[float]


@dataclass(frozen=True)
class FileOpResult:
    ok: bool
    action: str
    message: str
    path: Optional[str] = None
    extra: Optional[Dict[str, Any]] = None


def _require_windows() -> None:
    if os.name != "nt":
        raise FileManagerError(
            "File manager operations are only supported on Windows 10/11."
        )


def _expand(p: str) -> Path:
    if p is None:
        raise FileManagerError("path is required")
    s = str(p).strip()
    if not s:
        raise FileManagerError("path is required")
    return Path(s).expanduser()


def _ensure_under_base(base_dir: str, target: Path) -> Path:
    """
    Enforce that `target` resolves under `base_dir` to prevent path traversal.
    """
    base = Path(base_dir).expanduser().resolve()
    tgt = target.expanduser().resolve()

    # Windows is case-insensitive; resolve() normalizes, but we still use relative_to guard.
    try:
        tgt.relative_to(base)
    except Exception as e:
        raise FileManagerError(
            f"Access denied: path must stay under base directory '{base}'. Requested: '{tgt}'"
        ) from e

    return tgt


def _stat_entry(p: Path) -> FileEntry:
    try:
        st = p.stat()
        size = int(st.st_size) if p.is_file() else None
        return FileEntry(
            path=str(p),
            name=p.name,
            is_dir=p.is_dir(),
            is_file=p.is_file(),
            size_bytes=size,
            modified_epoch=float(getattr(st, "st_mtime", 0.0)) if st else None,
            created_epoch=float(getattr(st, "st_ctime", 0.0)) if st else None,
        )
    except Exception:
        return FileEntry(
            path=str(p),
            name=p.name,
            is_dir=p.is_dir() if p.exists() else False,
            is_file=p.is_file() if p.exists() else False,
            size_bytes=None,
            modified_epoch=None,
            created_epoch=None,
        )


def list_dir(
    base_dir: str,
    path: str,
    include_hidden: bool = False,
    pattern: Optional[str] = None,
    recursive: bool = False,
    limit: int = 500,
) -> Dict[str, Any]:
    """
    List directory contents safely under `base_dir`.

    Args:
      base_dir: root directory allowed for file operations (e.g., current project path).
      path: directory to list (relative to base_dir OR absolute but must still be under base_dir).
      include_hidden: include hidden entries (starting with '.' or hidden attribute best-effort).
      pattern: optional glob-like pattern (fnmatch), e.g. "*.png"
      recursive: if True, walk subdirectories (bounded by limit)
      limit: max entries returned

    Returns:
      dict with { "ok": True, "directory": "...", "entries": [FileEntry as dict] }
    """
    _require_windows()
    limit = max(1, min(int(limit), 5000))

    raw = _expand(path)
    target = _ensure_under_base(
        base_dir, raw if raw.is_absolute() else (Path(base_dir) / raw)
    )

    if not target.exists():
        raise FileManagerError(f"Directory does not exist: {target}")
    if not target.is_dir():
        raise FileManagerError(f"Not a directory: {target}")

    entries: List[FileEntry] = []

    def should_include(p: Path) -> bool:
        name = p.name
        if not include_hidden and name.startswith("."):
            return False
        if pattern and not fnmatch.fnmatch(name, pattern):
            return False
        return True

    if recursive:
        for root, dirs, files in os.walk(target):
            # Optionally filter dot dirs
            if not include_hidden:
                dirs[:] = [d for d in dirs if not d.startswith(".")]
                files = [f for f in files if not f.startswith(".")]

            for name in dirs + files:
                p = Path(root) / name
                if not should_include(p):
                    continue
                entries.append(_stat_entry(p))
                if len(entries) >= limit:
                    break
            if len(entries) >= limit:
                break
    else:
        for p in target.iterdir():
            if not should_include(p):
                continue
            entries.append(_stat_entry(p))
            if len(entries) >= limit:
                break

    return {
        "ok": True,
        "directory": str(target),
        "entries": [e.__dict__ for e in entries],
        "count": len(entries),
        "limit": limit,
        "recursive": bool(recursive),
        "pattern": pattern,
        "include_hidden": bool(include_hidden),
    }


def mkdir(
    base_dir: str, path: str, parents: bool = True, exist_ok: bool = True
) -> FileOpResult:
    """
    Create a directory under base_dir.
    """
    _require_windows()
    raw = _expand(path)
    target = _ensure_under_base(
        base_dir, raw if raw.is_absolute() else (Path(base_dir) / raw)
    )

    try:
        target.mkdir(parents=bool(parents), exist_ok=bool(exist_ok))
        return FileOpResult(True, "mkdir", "Directory created.", path=str(target))
    except Exception as e:
        raise FileManagerError(f"Failed to create directory '{target}': {e}") from e


def delete_path(base_dir: str, path: str, recursive: bool = True) -> FileOpResult:
    """
    Delete a file or directory under base_dir.
    """
    _require_windows()
    raw = _expand(path)
    target = _ensure_under_base(
        base_dir, raw if raw.is_absolute() else (Path(base_dir) / raw)
    )

    if not target.exists():
        raise FileManagerError(f"Path does not exist: {target}")

    try:
        if target.is_dir():
            if recursive:
                shutil.rmtree(target)
            else:
                target.rmdir()
        else:
            target.unlink()
        return FileOpResult(True, "delete", "Deleted successfully.", path=str(target))
    except Exception as e:
        raise FileManagerError(f"Failed to delete '{target}': {e}") from e


def copy_path(
    base_dir: str,
    src: str,
    dst: str,
    overwrite: bool = False,
) -> FileOpResult:
    """
    Copy file or directory under base_dir.
    """
    _require_windows()

    src_raw = _expand(src)
    dst_raw = _expand(dst)

    src_p = _ensure_under_base(
        base_dir, src_raw if src_raw.is_absolute() else (Path(base_dir) / src_raw)
    )
    dst_p = _ensure_under_base(
        base_dir, dst_raw if dst_raw.is_absolute() else (Path(base_dir) / dst_raw)
    )

    if not src_p.exists():
        raise FileManagerError(f"Source does not exist: {src_p}")

    if dst_p.exists():
        if not overwrite:
            raise FileManagerError(f"Destination already exists: {dst_p}")
        # If overwrite, remove existing destination
        if dst_p.is_dir():
            shutil.rmtree(dst_p)
        else:
            dst_p.unlink()

    try:
        if src_p.is_dir():
            shutil.copytree(src_p, dst_p)
        else:
            dst_p.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src_p, dst_p)
        return FileOpResult(
            True,
            "copy",
            "Copied successfully.",
            path=str(dst_p),
            extra={"src": str(src_p), "dst": str(dst_p)},
        )
    except Exception as e:
        raise FileManagerError(f"Failed to copy '{src_p}' -> '{dst_p}': {e}") from e


def move_path(
    base_dir: str,
    src: str,
    dst: str,
    overwrite: bool = False,
) -> FileOpResult:
    """
    Move/rename file or directory under base_dir.
    """
    _require_windows()

    src_raw = _expand(src)
    dst_raw = _expand(dst)

    src_p = _ensure_under_base(
        base_dir, src_raw if src_raw.is_absolute() else (Path(base_dir) / src_raw)
    )
    dst_p = _ensure_under_base(
        base_dir, dst_raw if dst_raw.is_absolute() else (Path(base_dir) / dst_raw)
    )

    if not src_p.exists():
        raise FileManagerError(f"Source does not exist: {src_p}")

    if dst_p.exists():
        if not overwrite:
            raise FileManagerError(f"Destination already exists: {dst_p}")
        if dst_p.is_dir():
            shutil.rmtree(dst_p)
        else:
            dst_p.unlink()

    try:
        dst_p.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src_p), str(dst_p))
        return FileOpResult(
            True,
            "move",
            "Moved successfully.",
            path=str(dst_p),
            extra={"src": str(src_p), "dst": str(dst_p)},
        )
    except Exception as e:
        raise FileManagerError(f"Failed to move '{src_p}' -> '{dst_p}': {e}") from e


def open_path_in_explorer(
    base_dir: str, path: str, select: bool = True
) -> FileOpResult:
    """
    Open a file or folder in Windows Explorer.
    If select=True and path is a file, Explorer will highlight it.
    """
    _require_windows()

    raw = _expand(path)
    target = _ensure_under_base(
        base_dir, raw if raw.is_absolute() else (Path(base_dir) / raw)
    )

    if not target.exists():
        raise FileManagerError(f"Path does not exist: {target}")

    try:
        if target.is_file() and select:
            subprocess.run(["explorer", "/select,", str(target)], check=False)
        else:
            subprocess.run(["explorer", str(target)], check=False)
        return FileOpResult(True, "open", "Opened in File Explorer.", path=str(target))
    except Exception as e:
        raise FileManagerError(f"Failed to open Explorer for '{target}': {e}") from e


def read_text_file(
    base_dir: str,
    path: str,
    max_bytes: int = 200_000,
    encoding: str = "utf-8",
) -> Dict[str, Any]:
    """
    Read a text file under base_dir with a max size guard.
    """
    _require_windows()
    max_bytes = max(1_000, min(int(max_bytes), 5_000_000))

    raw = _expand(path)
    target = _ensure_under_base(
        base_dir, raw if raw.is_absolute() else (Path(base_dir) / raw)
    )

    if not target.exists():
        raise FileManagerError(f"File does not exist: {target}")
    if not target.is_file():
        raise FileManagerError(f"Not a file: {target}")

    size = target.stat().st_size
    if size > max_bytes:
        raise FileManagerError(f"File too large to read ({size} bytes > {max_bytes}).")

    try:
        content = target.read_text(encoding=encoding, errors="replace")
    except Exception as e:
        raise FileManagerError(f"Failed to read '{target}': {e}") from e

    return {
        "ok": True,
        "path": str(target),
        "size_bytes": int(size),
        "content": content,
    }


def write_text_file(
    base_dir: str,
    path: str,
    content: str,
    overwrite: bool = True,
    encoding: str = "utf-8",
) -> FileOpResult:
    """
    Write a text file under base_dir. Creates parent directories.
    """
    _require_windows()

    raw = _expand(path)
    target = _ensure_under_base(
        base_dir, raw if raw.is_absolute() else (Path(base_dir) / raw)
    )

    if target.exists() and not overwrite:
        raise FileManagerError(f"File already exists: {target}")

    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content or "", encoding=encoding, errors="replace")
        return FileOpResult(True, "write", "File written.", path=str(target))
    except Exception as e:
        raise FileManagerError(f"Failed to write '{target}': {e}") from e


def find_files(
    base_dir: str,
    start_path: str,
    pattern: str = "*",
    limit: int = 200,
) -> Dict[str, Any]:
    """
    Find files/dirs under base_dir starting at start_path by fnmatch pattern.
    """
    _require_windows()
    limit = max(1, min(int(limit), 5000))

    raw = _expand(start_path)
    root = _ensure_under_base(
        base_dir, raw if raw.is_absolute() else (Path(base_dir) / raw)
    )

    if not root.exists():
        raise FileManagerError(f"Start path does not exist: {root}")
    if not root.is_dir():
        raise FileManagerError(f"Start path is not a directory: {root}")

    matches: List[FileEntry] = []

    for r, dirs, files in os.walk(root):
        for name in dirs + files:
            if fnmatch.fnmatch(name, pattern):
                p = Path(r) / name
                matches.append(_stat_entry(p))
                if len(matches) >= limit:
                    break
        if len(matches) >= limit:
            break

    return {
        "ok": True,
        "start": str(root),
        "pattern": pattern,
        "matches": [m.__dict__ for m in matches],
        "count": len(matches),
        "limit": limit,
    }
