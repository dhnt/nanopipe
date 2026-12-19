"""A stage's input and output folders: ``nanopipe files|open STAGE`` and the console's read-only file views (P8).

The Bash# launcher resolves the folders the same way the runner does (``pipeline_resolve_input``) and hands
them over as one JSON object. The console's loopback bridge serves views through ``resolve`` and ``render``
only, so a view can never leave its roots: real paths are compared, '..' and absolute paths are refused.
"""
from __future__ import annotations

import html
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

EXIT = {"ok": 0, "usage": 2, "missing": 3, "not_local": 4, "no_opener": 5}
LIST_CAP = 200            # files listed per folder; the rest are counted in "more"
TEXT_CAP = 256 * 1024     # bytes of a text file shown inline


class Forbidden(Exception):
    """A view path that is not plainly inside one of the roots (HTTP 403)."""


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def listing(path: Path) -> dict:
    """Files under a folder, relative path, size and modified time, sorted; symlinked folders are not followed."""
    out = {"path": str(path), "local": True, "exists": path.is_dir(), "files": [], "more": 0}
    if not out["exists"]:
        return out
    found = []
    for folder, dirs, names in os.walk(path):
        dirs.sort()
        for name in sorted(names):
            full = Path(folder) / name
            try:
                info = full.stat()
            except OSError:
                continue
            found.append({"path": full.relative_to(path).as_posix(), "size": info.st_size, "modified": _iso(info.st_mtime)})
    found.sort(key=lambda f: f["path"])
    out["files"], out["more"] = found[:LIST_CAP], max(0, len(found) - LIST_CAP)
    return out


def input_side(spec: str, folder: str) -> dict:
    if not spec:
        return {"spec": None, "path": None, "local": False, "exists": False, "files": [], "more": 0}
    if spec.startswith("hf:"):
        return {"spec": spec, "path": None, "local": False, "exists": False, "files": [], "more": 0}
    if spec.startswith("local:"):
        folder = spec.removeprefix("local:")
        if not folder or ".." in Path(folder).parts:
            raise ValueError("invalid local model path")
    return {"spec": spec, **listing(Path(folder))}


def files(name: str, options: dict) -> dict:
    return {"stage": name, "selected": bool(options.get("selected")),
            "input": input_side(options.get("input") or "", options.get("input_dir") or ""),
            "output": listing(Path(options["run_dir"]))}


def _size(n: int) -> str:
    for unit in ("B", "KiB", "MiB", "GiB"):
        if n < 1024 or unit == "GiB":
            return f"{n} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return str(n)


def files_text(report: dict) -> str:
    lines = []
    for side in ("input", "output"):
        item = report[side]
        if side == "input" and not item["local"]:
            lines.append(f"input: {item['spec'] or 'none'}" + (" (remote, not a local folder)" if item["spec"] else ""))
            continue
        lines.append(f"{side}: {item['path']}" + ("" if item["exists"] else " (not created yet)"))
        lines += [f"  {f['path']}  {_size(f['size'])}  {f['modified']}" for f in item["files"]]
        if item["more"]:
            lines.append(f"  … and {item['more']} more")
    return "\n".join(lines)


def opener() -> list[str] | None:
    """The OS file manager command; NANOPIPE_OPENER overrides it (tests use a recorder, never a real window)."""
    if os.environ.get("NANOPIPE_OPENER"):
        return shlex.split(os.environ["NANOPIPE_OPENER"])
    if sys.platform == "darwin":
        return ["open"]
    if os.name == "nt":
        return ["explorer"]
    return ["xdg-open"] if shutil.which("xdg-open") else None


def open_folder(name: str, options: dict) -> tuple[int, dict]:
    which = options.get("which") or "output"
    report = files(name, options)[which]
    reply = {"ok": False, "stage": name, "which": which, "path": report["path"], "message": ""}
    if not report["local"]:
        reply["message"] = f"{name}: the {which} is not a local folder: {report.get('spec') or 'none'}"
        return EXIT["not_local"], reply
    if not report["exists"]:
        reply["message"] = f"{name}: the {which} folder does not exist yet: {report['path']}"
        return EXIT["missing"], reply
    command = opener()
    if not command or not shutil.which(command[0]):
        reply["message"] = "no file manager found (set NANOPIPE_OPENER)"
        return EXIT["no_opener"], reply
    subprocess.Popen(command + [report["path"]], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, start_new_session=True)
    reply.update(ok=True, message=f"opened {which} folder of {name}: {report['path']}")
    return EXIT["ok"], reply


def main(command: str, name: str, options: dict) -> int:
    as_json = bool(options.get("json"))
    if command == "files":
        report = files(name, options)
        print(json.dumps(report, separators=(",", ":")) if as_json else files_text(report))
        return EXIT["ok"] if report["output"]["exists"] else EXIT["missing"]
    code, reply = open_folder(name, options)
    if as_json:
        print(json.dumps(reply, separators=(",", ":")))
    if code:
        print(f"nanopipe: {reply['message']}", file=sys.stderr)
    elif not as_json:
        print(reply["message"])
    return code


# ---------------------------------------------------------------- read-only views for the console bridge

def resolve(roots: dict[str, Path], key: str, rel: str) -> Path:
    """The real path of ROOT/REL, refusing an unknown root, an absolute path, any '..' and anything whose
    real path (symlinks resolved) is not inside the root's real path. A missing path raises FileNotFoundError."""
    if key not in roots:
        raise Forbidden(f"unknown root: {key}")
    rel = rel.replace("\\", "/")
    if rel.startswith("/") or re.match(r"^[A-Za-z]:", rel) or "\0" in rel:
        raise Forbidden("absolute path")
    if ".." in rel.split("/"):
        raise Forbidden("'..' in path")
    base = Path(os.path.realpath(roots[key]))
    target = Path(os.path.realpath(base / rel))
    if target != base and base not in target.parents:
        raise Forbidden("path leaves its root")
    if not target.exists():
        raise FileNotFoundError(rel)
    return target


def view_url(roots: dict[str, Path], path: str | None) -> str | None:
    """The bridge URL of a local folder or file inside a root, or None (outside the roots, remote or absent)."""
    if not path:
        return None
    real = Path(os.path.realpath(path))
    for key, root in roots.items():
        base = Path(os.path.realpath(root))
        if real == base or base in real.parents:
            rel = real.relative_to(base).as_posix()
            url = f"view/{key}/" + quote("" if rel == "." else rel)
            return url + "/" if real.is_dir() and not url.endswith("/") else url
    return None


def _page(title: str, body: str) -> bytes:
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>{html.escape(title)}</title>'
            '<style>:root{color-scheme:light dark;font-family:system-ui,sans-serif}body{max-width:1100px;margin:2rem auto;padding:0 1rem}'
            'pre{white-space:pre-wrap;word-break:break-word}td{padding:.15rem .8rem .15rem 0}.note{font-style:italic}</style>'
            f'</head><body><h1>{html.escape(title)}</h1>{body}</body></html>').encode()


def render(target: Path, label: str, at_root: bool) -> tuple[int, str, bytes, dict]:
    """(status, content type, body, extra headers) for a resolved path: a folder listing, a text file inline
    (UTF-8, the first TEXT_CAP bytes, with a truncated note) or any other file as a download. Read only.
    A folder is served at a URL ending in '/', so its links are relative."""
    if target.is_dir():
        rows = [] if at_root else ['<tr><td><a href="../">../</a></td><td></td><td></td></tr>']
        for child in sorted(target.iterdir(), key=lambda p: p.name):
            info = child.stat() if child.exists() else None
            link = quote(child.name) + ("/" if child.is_dir() else "")
            rows.append(f'<tr><td><a href="{link}">{html.escape(child.name)}{"/" if child.is_dir() else ""}</a></td>'
                        f'<td>{_size(info.st_size) if info and child.is_file() else ""}</td><td>{_iso(info.st_mtime) if info else ""}</td></tr>')
        return 200, "text/html; charset=utf-8", _page(label, f"<table>{''.join(rows)}</table>"), {}
    size = target.stat().st_size
    with open(target, "rb") as handle:
        head = handle.read(TEXT_CAP)
    text = None
    if b"\0" not in head:
        for cut in range(4):       # a cap may split a multi-byte character
            try:
                text = head[:len(head) - cut].decode("utf-8")
                break
            except UnicodeDecodeError:
                if size <= TEXT_CAP:
                    break
    if text is None:
        name = target.name.replace('"', "")
        return 200, "application/octet-stream", target.read_bytes(), {"Content-Disposition": f'attachment; filename="{name}"'}
    note = f'<p class="note">truncated: showing the first 256 KiB of {_size(size)}</p>' if size > TEXT_CAP else ""
    return 200, "text/html; charset=utf-8", _page(label, f"{note}<pre>{html.escape(text)}</pre>"), {}
