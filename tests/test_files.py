"""P8 (6fefe8b5f8a5): a stage's input and output folders: `nanopipe files|open`, the bridge's read-only views
and the console's file links. No test opens a real file manager window: NANOPIPE_OPENER is a recorder."""
import json
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from nanopipe import files as F  # noqa: E402


# ---------------------------------------------------------------- path safety

@pytest.fixture
def roots(tmp_path):
    home = tmp_path / "home"
    (home / "runs/tiny/03-pretrain/ckpt").mkdir(parents=True)
    (home / "runs/tiny/03-pretrain/DONE").write_text("ok\n")
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.txt").write_text("secret\n")
    (home / "escape").symlink_to(outside, target_is_directory=True)
    (home / "escape-file").symlink_to(outside / "secret.txt")
    (home / "inside").symlink_to(home / "runs", target_is_directory=True)
    return {"home": home}


@pytest.mark.parametrize("rel, reason", [
    ("../outside/secret.txt", "'..'"),
    ("runs/../../outside/secret.txt", "'..'"),
    ("runs/tiny/..", "'..'"),
    ("runs\\..\\..\\outside", "'..'"),
    ("/etc/hosts", "absolute"),
    ("\\etc\\hosts", "absolute"),
    ("C:/Windows", "absolute"),
    ("escape/secret.txt", "leaves its root"),
    ("escape-file", "leaves its root"),
])
def test_resolve_refuses_paths_that_leave_the_root(roots, rel, reason):
    with pytest.raises(F.Forbidden, match=reason):
        F.resolve(roots, "home", rel)


def test_resolve_allows_paths_inside_and_reports_missing(roots):
    home = roots["home"]
    assert F.resolve(roots, "home", "") == Path(os.path.realpath(home))
    assert F.resolve(roots, "home", "runs/tiny/03-pretrain/DONE").read_text() == "ok\n"
    assert F.resolve(roots, "home", "inside/tiny/03-pretrain/DONE").name == "DONE"     # a link that stays inside
    with pytest.raises(FileNotFoundError):
        F.resolve(roots, "home", "runs/nothing")
    with pytest.raises(F.Forbidden, match="unknown root"):
        F.resolve(roots, "etc", "hosts")


def test_view_url_only_inside_a_root(roots, tmp_path):
    home = roots["home"]
    assert F.view_url(roots, str(home / "runs/tiny/03-pretrain")) == "view/home/runs/tiny/03-pretrain/"
    assert F.view_url(roots, str(home / "runs/tiny/03-pretrain/DONE")) == "view/home/runs/tiny/03-pretrain/DONE"
    assert F.view_url(roots, str(tmp_path / "outside")) is None
    assert F.view_url(roots, str(home / "escape")) is None                             # real path is outside
    assert F.view_url(roots, None) is None


# ---------------------------------------------------------------- views

def test_render_listing_text_cap_and_download(tmp_path):
    folder = tmp_path / "run"
    (folder / "ckpt").mkdir(parents=True)
    (folder / "metrics.json").write_text('{"loss": 1}\n')
    code, mime, body, _ = F.render(folder, "home/run", at_root=False)
    assert code == 200 and mime.startswith("text/html")
    assert b'href="ckpt/"' in body and b'href="metrics.json"' in body and b'href="../"' in body
    assert b'href="../"' not in F.render(folder, "home", at_root=True)[2]

    small = folder / "metrics.json"
    code, mime, body, headers = F.render(small, "home/run/metrics.json", at_root=False)
    assert mime.startswith("text/html") and b"{&quot;loss&quot;: 1}" in body and b"truncated" not in body and not headers

    big = folder / "log.txt"
    big.write_bytes("é".encode() * (200 * 1024))                    # 400 KiB, the cap splits a 2-byte character
    code, mime, body, _ = F.render(big, "home/run/log.txt", at_root=False)
    assert mime.startswith("text/html") and b"truncated: showing the first 256 KiB of 400.0 KiB" in body
    assert F.TEXT_CAP - 4 <= body.count("é".encode()) * 2 <= F.TEXT_CAP

    binary = folder / "ckpt/model.pt"
    binary.write_bytes(b"PK\x00\x01" * 10)
    code, mime, body, headers = F.render(binary, "home/run/ckpt/model.pt", at_root=False)
    assert mime == "application/octet-stream" and headers == {"Content-Disposition": 'attachment; filename="model.pt"'}
    latin = folder / "latin.txt"
    latin.write_bytes(b"caf\xe9\n")                                  # not UTF-8: offered as a download
    assert F.render(latin, "home/run/latin.txt", at_root=False)[1] == "application/octet-stream"


def test_listing_caps_and_does_not_follow_linked_folders(tmp_path, monkeypatch):
    folder = tmp_path / "run"
    folder.mkdir()
    for i in range(5):
        (folder / f"f{i}.txt").write_text("x" * i)
    (folder / "away").symlink_to(tmp_path, target_is_directory=True)
    monkeypatch.setattr(F, "LIST_CAP", 3)
    out = F.listing(folder)
    assert [f["path"] for f in out["files"]] == ["f0.txt", "f1.txt", "f2.txt"] and out["more"] == 2
    assert out["files"][2]["size"] == 2 and out["files"][0]["modified"].endswith("Z")
    assert F.listing(tmp_path / "none") == {"path": str(tmp_path / "none"), "local": True, "exists": False, "files": [], "more": 0}
    assert F.input_side("hf:org/m@abc", "hf:org/m@abc")["local"] is False
    assert F.input_side("", "")["spec"] is None


# ---------------------------------------------------------------- CLI

def nanopipe(*args, home, **env):
    full = {**os.environ, "NANOPIPE_HOME": str(home), "BASHY_HINTS": "off", "PIPELINE": "minimal", **env}
    return subprocess.run([str(ROOT / "nanopipe"), *args], cwd=ROOT, text=True, capture_output=True, env=full)


@pytest.fixture
def home(tmp_path):
    home = tmp_path / "home"
    (home / "tokenizer/tiny").mkdir(parents=True)
    (home / "tokenizer/tiny/tokenizer.pkl").write_bytes(b"\x80tok")
    (home / "runs/tiny/03-pretrain/ckpt").mkdir(parents=True)
    (home / "runs/tiny/03-pretrain/DONE").write_text("ok\n")
    (home / "runs/tiny/03-pretrain/ckpt/model_000000.pt").write_bytes(b"\0" * 10)
    return home


def test_files_lists_input_and_run_directory(home):
    out = nanopipe("files", "pretrain", "--json", home=home)
    assert out.returncode == 0, out.stderr
    report = json.loads(out.stdout)
    assert report["input"]["spec"] == "tokenizer" and report["input"]["path"] == str(home / "tokenizer/tiny")
    assert [f["path"] for f in report["input"]["files"]] == ["tokenizer.pkl"]
    assert [(f["path"], f["size"]) for f in report["output"]["files"]] == [("DONE", 3), ("ckpt/model_000000.pt", 10)]
    text = nanopipe("files", "pretrain", home=home).stdout
    assert f"output: {home}/runs/tiny/03-pretrain\n  DONE  3 B  " in text


def test_files_exit_codes_and_remote_input(home):
    out = nanopipe("files", "tokenizer", "--json", home=home)
    assert out.returncode == 3 and json.loads(out.stdout)["output"]["exists"] is False
    assert nanopipe("files", home=home).returncode == 2
    assert nanopipe("files", "nope", home=home).returncode == 2
    assert nanopipe("files", "pretrain", "--input", home=home).returncode == 2          # --input is for open
    out = nanopipe("files", "decide", "--json", home=home, PIPELINE="", STAGES="decide", INIT_FROM="hf:org/m@abc")
    report = json.loads(out.stdout)
    assert (report["input"]["spec"], report["input"]["local"], report["input"]["path"]) == ("hf:org/m@abc", False, None)


def test_open_runs_the_file_manager_command_and_refuses(home, tmp_path):
    record = tmp_path / "opened.txt"
    opener = tmp_path / "opener.sh"
    opener.write_text(f'#!/bin/sh\nprintf %s "$1" > "{record}"\n')
    opener.chmod(0o755)
    out = nanopipe("open", "pretrain", "--input", "--json", home=home, NANOPIPE_OPENER=str(opener))
    assert out.returncode == 0 and json.loads(out.stdout)["ok"] is True
    for _ in range(50):
        if record.exists():
            break
        time.sleep(.1)
    assert record.read_text() == str(home / "tokenizer/tiny")
    missing = nanopipe("open", "midtrain", "--json", home=home, NANOPIPE_OPENER=str(opener), PIPELINE="full")
    assert missing.returncode == 3 and "does not exist yet" in json.loads(missing.stdout)["message"]
    none = nanopipe("open", "data", "--input", home=home, NANOPIPE_OPENER=str(opener))
    assert none.returncode == 4 and none.stderr.strip() == "nanopipe: data: the input is not a local folder: none"
    absent = nanopipe("open", "pretrain", home=home, NANOPIPE_OPENER=str(tmp_path / "no-such-opener"))
    assert absent.returncode == 5


# ---------------------------------------------------------------- the bridge

@pytest.fixture
def bridge(home, tmp_path):
    (home / "escape").symlink_to(tmp_path, target_is_directory=True)
    (home / "runs/tiny/03-pretrain/big.txt").write_bytes(b"a" * (300 * 1024))
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    python = ROOT / ".venv/bin/python"
    env = {**os.environ, "BASHY_HINTS": "off", "BASHPP_PYTHON": str(python if python.exists() else sys.executable),
           "NANOPIPE_OPENER": "true"}
    server = subprocess.Popen(["bashy", "--bashsharp", str(ROOT / "stages/ui.bsh"), "serve", "tiny", str(port), str(ROOT),
                               str(home), "minimal", "", "", "test"], cwd=ROOT, env=env, start_new_session=True,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    base = f"http://127.0.0.1:{port}/"
    for _ in range(100):
        try:
            urllib.request.urlopen(base + "health", timeout=1).close()
            break
        except OSError:
            time.sleep(.1)
    yield base
    os.killpg(server.pid, 15)


def _get(url, method="GET", host=None):
    request = urllib.request.Request(url, method=method)
    if host:
        request.add_header("Host", host)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()


def test_bridge_serves_views_and_refuses_escapes(bridge):
    assert _get(bridge + "view/home/runs/tiny/03-pretrain/")[0] == 200
    code, body = _get(bridge + "view/home/runs/tiny/03-pretrain/big.txt")
    assert code == 200 and b"truncated: showing the first 256 KiB of 300.0 KiB" in body
    for path in ("view/home/../escape", "view/home/runs/%2e%2e/%2e%2e/escape", "view/home//etc/hosts",
                 "view/home/escape/", "view/elsewhere/x"):
        assert _get(bridge + path)[0] == 403, path
    assert _get(bridge + "view/home/", host="attacker.example")[0] == 403
    assert _get(bridge + "view/home/", method="PUT")[0] == 501
    assert _get(bridge + "view/home/", method="DELETE")[0] == 501
    report = json.loads(_get(bridge + "api/files?stage=pretrain")[1])
    assert (report["input"]["view"], report["output"]["view"]) == ("view/home/tokenizer/tiny/", "view/home/runs/tiny/03-pretrain/")
    assert _get(bridge + "api/files?stage=..%2Fx")[0] == 400


# ---------------------------------------------------------------- the page

def _render(tmp_path, files):
    env = {**os.environ, "NANOPIPE_HOME": str(tmp_path / "h"), "BASHY_HINTS": "off", "PIPELINE": "minimal"}
    cli = lambda *a: json.loads(subprocess.run([str(ROOT / "nanopipe"), *a, "--profile", "tiny", "--json", "--all"],
                                               cwd=ROOT, text=True, capture_output=True, env=env).stdout)
    status = cli("status")
    status.pop("eta", None)
    out = subprocess.run(["node", str(ROOT / "tests/ui_dom.cjs")], cwd=ROOT, text=True, capture_output=True,
                         input=json.dumps({"stages": cli("stages"), "status": status, "eta": None, "files": {"pretrain": files}}))
    assert out.returncode == 0, out.stderr
    return {g["side"]: g for g in json.loads(out.stdout)["files"]}


def side(spec, path, exists, files=(), view=None, more=0):
    return {"spec": spec, "path": path, "local": path is not None, "exists": exists, "more": more, "view": view,
            "files": [{"path": f, "size": 2048, "modified": "2026-11-30T00:00:00Z"} for f in files]}


def test_page_links_folders_and_files_and_caps_the_list(tmp_path):
    names = [f"shard_{i:02d}.parquet" for i in range(10)]
    groups = _render(tmp_path, {"stage": "pretrain", "input": side("tokenizer", "/h/tokenizer/tiny", True, names, "view/home/tokenizer/tiny/", more=5),
                                "output": side(None, "/h/runs/tiny/03-pretrain", True, ["ckpt/a b.pt"], "view/home/runs/tiny/03-pretrain/")})
    assert groups["input"]["folder"] == {"href": "view/home/tokenizer/tiny/", "text": "/h/tokenizer/tiny", "target": "_blank"}
    assert len(groups["input"]["files"]) == 8 and groups["input"]["more"] == "and 7 more in the folder"
    assert groups["output"]["files"] == [{"href": "view/home/runs/tiny/03-pretrain/ckpt/a%20b.pt", "text": "ckpt/a b.pt"}]
    assert groups["output"]["open"] == "nanopipe open pretrain --output --profile tiny --json"


def test_page_shows_remote_missing_and_unserved_folders_as_text(tmp_path):
    groups = _render(tmp_path, {"stage": "pretrain", "input": side("hf:org/m@abc", None, False),
                                "output": side(None, "/h/runs/tiny/03-pretrain", False)})
    assert groups["input"]["folder"] is None and groups["input"]["open"] is None
    assert groups["input"]["text"] == "hf:org/m@abc (a remote model, not a local folder)"
    assert groups["output"]["text"] == "/h/runs/tiny/03-pretrain (not created yet)" and groups["output"]["open"] is None
    groups = _render(tmp_path, {"stage": "pretrain", "input": side(None, None, False),
                                "output": side(None, "/elsewhere/run", True, ["DONE"])})
    assert groups["input"]["text"] == "none; this stage reads no earlier stage"
    assert groups["output"]["text"] == "/elsewhere/run (outside the folders the console serves)"
    assert groups["output"]["files"] == [{"href": None, "text": "DONE"}] and groups["output"]["open"]
