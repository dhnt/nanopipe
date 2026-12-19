"""Portable, checksummed offline kit for the current lockfile and platform."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from . import core, source


def _target():
    return {"os": sys.platform, "machine": platform.machine(), "python": list(sys.version_info[:2])}


def _hash(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _inventory(root):
    """uv links wheel entries to archive directories. Hash links without following them."""
    files = {}
    for path in root.rglob("*"):
        key = path.relative_to(root).as_posix()
        if path.is_symlink():
            target = path.readlink()
            if (not key.startswith("cache/") or target.is_absolute()
                    or not path.resolve(strict=True).is_relative_to(root.resolve() / "cache")):
                raise ValueError(f"unsafe bundle link: {key}")
            files[key] = "link:" + str(target)
        elif path.is_file():
            if key != "manifest.json":
                files[key] = _hash(path)
        elif not path.is_dir():
            raise ValueError(f"unsupported bundle entry: {key}")
    return files


def create(args):
    if not args.tiny and not (args.models and args.teacher and args.image):
        raise ValueError("provide --models, --teacher and --image or use --tiny for synthetic training")
    target = args.directory.resolve()
    checkout = source.ensure_source()
    if target.exists() or any(target.is_relative_to(p.resolve()) for p in (args.cache, args.models, checkout) if p):
        raise ValueError("bundle destination must be new and outside input directories")
    target.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=target.parent) as scratch:
        root = Path(scratch) / "kit"
        root.mkdir()
        shutil.copy2(core.ROOT / "uv.lock", root / "uv.lock")
        shutil.copytree(args.cache, root / "cache", symlinks=True)
        # The loader needs the pinned revision, never the sender's Git config or remotes.
        shutil.copytree(checkout, root / "nanochat", symlinks=True,
                        ignore=shutil.ignore_patterns(".git", "__pycache__", "*.pyc"))
        head = root / "nanochat/.git/HEAD"
        head.parent.mkdir()
        head.write_text(source.PIN + "\n")
        if args.models:
            shutil.copytree(args.models, root / "models", symlinks=True)
        if args.teacher:
            shutil.copyfile(args.teacher, root / "teacher.gguf")
        if args.image:
            subprocess.run(["podman", "save", "-o", str(root / "eval.tar"), "--", args.image], check=True)
        manifest = {"version": 1, "target": _target(), "extras": args.extra, "tiny": args.tiny,
                    "image": args.image, "files": _inventory(root)}
        _validate(root, manifest)
        (root / "manifest.json").write_text(json.dumps(manifest, sort_keys=True) + "\n")
        root.rename(target)


def _validate(root, manifest):
    if not isinstance(manifest, dict) or manifest.get("version") != 1 or manifest.get("target") != _target():
        raise ValueError("unsupported bundle format or incompatible platform/Python")
    if not isinstance(manifest.get("extras"), list) or not all(isinstance(s, str) for s in manifest["extras"]):
        raise ValueError("invalid bundle extras")
    files = manifest["files"]
    if not any(k.startswith("cache/wheels-") for k in files):
        raise ValueError("missing locked uv wheel cache")
    if _hash(root / "uv.lock") != _hash(core.ROOT / "uv.lock"):
        raise ValueError("bundle uv.lock differs from this checkout")
    if (root / "nanochat/.git/HEAD").read_text().strip() != source.PIN:
        raise ValueError("nanochat revision differs from repository pin")
    if not (root / "nanochat/nanochat/gpt.py").is_file():
        raise ValueError("missing nanochat model code")
    if not manifest.get("tiny"):
        if not any(k.startswith("models/") for k in files) or not {"teacher.gguf", "eval.tar"} <= files.keys():
            raise ValueError("missing model, teacher GGUF or evaluation image")


def verify(root):
    index = root / "manifest.json"
    if index.is_symlink():
        raise ValueError("unsafe manifest link")
    manifest = json.loads(index.read_text())
    files = _inventory(root)
    if not isinstance(manifest, dict) or not isinstance(manifest.get("files"), dict):
        raise ValueError("invalid bundle manifest")
    expected = manifest["files"]
    for key in files.keys() | expected.keys():
        if files.get(key) != expected.get(key) or key not in files:
            raise ValueError(f"checksum mismatch: {key}")
    _validate(root, manifest)
    return manifest


def install(root, defer_image):
    manifest = verify(root)
    home = core.home().resolve()
    home.mkdir(parents=True, exist_ok=True)
    if source.SOURCE.exists():
        source.ensure_source()
    else:
        shutil.copytree(root / "nanochat", source.SOURCE)
    # uv mutates its cache even in offline mode. Keep the transport directory read-only.
    with TemporaryDirectory(dir=home) as scratch:
        cache = Path(scratch) / "cache"
        shutil.copytree(root / "cache", cache, symlinks=True)
        args = ["uv", "sync", "--offline", "--frozen", "--python", sys.executable, "--cache-dir", str(cache)]
        for extra in manifest["extras"]:
            args.extend(["--extra", extra])
        subprocess.run(args, cwd=core.ROOT, check=True,
                       env={**os.environ, "UV_PYTHON_DOWNLOADS": "never", "UV_OFFLINE": "1"})
    for name in ("models", "teacher.gguf", "eval.tar"):
        src, dest = root / name, home / name
        if not src.exists():
            continue
        if dest.exists() or dest.is_symlink():
            raise ValueError(f"refusing to overwrite installed {name} in NANOPIPE_HOME")
        if src.is_dir():
            shutil.copytree(src, dest)
        else:
            shutil.copyfile(src, dest)
    if (root / "eval.tar").exists() and not defer_image:
        subprocess.run(["podman", "load", "-i", str(home / "eval.tar")], check=True)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="nanopipe bundle")
    commands = parser.add_subparsers(required=True, dest="action")
    for name in ("create", "verify", "install"):
        command = commands.add_parser(name)
        command.add_argument("directory", type=Path)
        if name == "create":
            command.add_argument("--cache", type=Path, required=True)
            command.add_argument("--models", type=Path)
            command.add_argument("--teacher", type=Path)
            command.add_argument("--image")
            command.add_argument("--extra", action="append", default=[])
            command.add_argument("--tiny", action="store_true")
        if name == "install":
            command.add_argument("--defer-image", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.action == "create":
            create(args)
        elif args.action == "install":
            install(args.directory, args.defer_image)
        else:
            verify(args.directory)
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as exc:
        core.report_error(exc)
        return 2
    print(f"bundle {args.action} OK: {args.directory}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
