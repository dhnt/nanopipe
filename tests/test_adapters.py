"""Exercise the actual Bash# file/JSON boundary, without model/container services."""
import json
import os
from pathlib import Path
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from nanopipe.adapters import AdapterError, call, run


def test_process_protocol_preserves_argv_env_cwd_and_byte_limit(tmp_path):
    value = 'spaces " quotes $() \n snowman: ☃'
    result = run([sys.executable, '-c',
                  'import os,sys; print(sys.argv[1]); print(os.getcwd()); print(os.environ["ONLY"])', value],
                 timeout=5, cwd=tmp_path, env={**os.environ, 'ONLY': 'sentinel'})
    assert result['exit_code'] == 0
    assert result['stdout'].splitlines()[-2:] == [str(tmp_path), 'sentinel']
    assert result['stdout'].startswith(value)
    result = run([sys.executable, '-c', 'print("☃abc")'], timeout=5, cut=2)
    assert result['stdout'] == '�'
    assert not result['timed_out']


def test_timeout_and_exit_are_distinct():
    assert run([sys.executable, '-c', 'raise SystemExit(124)'], timeout=5)['timed_out'] is False
    result = run([sys.executable, '-c', 'import time; print("ready", flush=True); time.sleep(30)'], timeout=2)
    assert result['exit_code'] == 124 and result['timed_out']
    assert result['stdout'] == 'ready\n'


def test_missing_executable_and_invalid_operation():
    with pytest.raises(FileNotFoundError):
        run(['nanopipe-no-such-program'], timeout=1)
    with pytest.raises(AdapterError, match='unknown sandbox operation'):
        call('sandbox', operation='invalid')


def test_oci_timeout_removes_named_container(tmp_path, monkeypatch):
    if os.name == 'nt':
        pytest.skip('POSIX fake executable; Windows named-volume argv covered separately')
    executable = tmp_path / 'podman'
    log = tmp_path / 'calls'
    executable.write_text(f'#!{sys.executable}\nimport json,sys,time\n'
                          f'with open({str(log)!r}, "a") as f: f.write(json.dumps(sys.argv[1:]) + "\\n")\n'
                          'if sys.argv[1] == "run": time.sleep(30)\n')
    executable.chmod(0o755)
    monkeypatch.setenv('PATH', str(tmp_path) + os.pathsep + os.environ['PATH'])
    result = run(['podman', 'run', '--rm', 'fake-image', 'true'], timeout=2)
    assert result['timed_out']
    start, cleanup = map(json.loads, log.read_text().splitlines())
    assert cleanup == ['rm', '-f', start[start.index('--name') + 1]]


def test_agent_named_volume_argv():
    from nanopipe.agent_rl.sandbox import SandboxConfig
    from dataclasses import asdict
    argv = call('sandbox', operation='agent_argv', config=asdict(SandboxConfig(image='test')),
                work='named-work', home='named-home', sandbox_env={}, seed_mounts=[], command='true')
    assert 'named-work:/work' in argv and 'named-home:/sandbox-home' in argv
    assert '--read-only' in argv and '--pids-limit' in argv and '--memory' in argv
    assert argv[argv.index('--network') + 1] == 'none'


def test_http_adapters_and_teacher_retry():
    from nanopipe.trajectories.teacher import OpenAITeacher
    from nanopipe.rm.judge import LocalJudge
    requests = []
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass
        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'{"data": [{"id": "test"}]}')
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            requests.append((self.path, self.headers.get('Authorization'), body))
            self.send_response(503 if len(requests) == 1 else 200)
            self.end_headers()
            self.wfile.write(b'{"choices": [{"message": {"content": "A"}}]}')
    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        url = f'http://127.0.0.1:{server.server_port}'
        teacher = OpenAITeacher('qwen2.5-coder-1.5b-instruct', url + '/v1', 'test', api_key='secret')
        teacher.check()
        assert teacher.identity['server_models'] == ['test']
        assert teacher.complete([{'role': 'user', 'content': 'hi'}], 7) == 'A'
        assert len(requests) == 2
        assert requests[-1][1] == 'Bearer secret'
        assert requests[-1][2]['seed'] == 7
        assert LocalJudge(url, 'test').rank('constitution', 'prompt', 'one', 'two') == 'a'
        assert requests[-1][0] == '/v1/chat/completions'
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def test_text_mode_preserves_original_universal_newlines():
    argv = [sys.executable, '-c', 'import os; os.write(1, b"a\\r\\nb\\rc\\n")']
    assert run(argv, timeout=5)['stdout'] == 'a\r\nb\rc\n'
    assert run(argv, timeout=5, text=True)['stdout'] == 'a\nb\nc\n'


def test_named_volume_lifecycle_uses_adapter(monkeypatch):
    from nanopipe.agent_rl import sandbox as module
    calls = []
    def fake_run(argv, **kwargs):
        calls.append((argv, kwargs))
        return {'exit_code': 0, 'stdout': '', 'stderr': '', 'timed_out': False, 'wall_s': 0.0}
    monkeypatch.setenv('AGENT_RL_OCI_VOLUMES', '1')
    monkeypatch.setattr(module, 'adapter_run', fake_run)
    with module.OciSandbox(module.SandboxConfig(backend='oci', image='fake')) as sandbox:
        volumes = sandbox._volumes
        assert len(volumes) == 2 and volumes[0] != volumes[1]
        argv = sandbox.argv('true')
        assert volumes[0] + ':/work' in argv
        assert volumes[1] + ':/sandbox-home' in argv
    assert [args[:4] for args, _ in calls] == [
        ['bashy', 'oci', 'volume', 'create'], ['bashy', 'oci', 'volume', 'create'],
        ['bashy', 'oci', 'volume', 'rm']]
    assert calls[-1][0][4:] == ['-f', *volumes]
    assert all(options['timeout'] == 60 and options['discard'] for _, options in calls)


def test_stage_sources_have_no_container_or_http_transport():
    import ast
    root = Path(__file__).resolve().parents[1] / 'src/nanopipe'
    scoped = ['trajectories/sandbox.py', 'agent_rl/sandbox.py', 'stages/rlvr.py',
              'eval/judges.py', 'trajectories/teacher.py', 'rm/judge.py']
    for name in scoped:
        tree = ast.parse((root / name).read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                assert not any(alias.name.split('.')[0] in ('subprocess', 'requests', 'httpx')
                               or alias.name == 'urllib.request' for alias in node.names), name
            elif isinstance(node, ast.ImportFrom):
                assert node.module not in ('subprocess', 'requests', 'httpx', 'urllib.request'), name
