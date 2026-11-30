"""CLI parity and accessible inventory of the one-file pipeline console."""
import json
import os
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / 'ui/index.html').read_text()
DOC = (ROOT / 'docs/ui.md').read_text()


def cli(tmp_path, verb, *args):
    env = os.environ.copy()
    env.update(NANOPIPE_HOME=str(tmp_path / 'home'), PIPELINE='minimal', BASHY_HINTS='off')
    result = subprocess.run([str(ROOT / 'nanopipe'), verb, '--profile', 'tiny', '--json', '--all', *args], cwd=ROOT, env=env, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def test_page_fields_have_cli_json_keys(tmp_path):
    stages, status = cli(tmp_path, 'stages'), cli(tmp_path, 'status')
    stage_keys = {'name', 'number', 'order', 'selected', 'description', 'impl', 'file', 'kind', 'input'}
    status_keys = {'name', 'number', 'selected', 'state', 'started', 'finished', 'wall_s', 'device', 'input', 'run_dir'}
    assert stage_keys <= stages['stages'][0].keys()
    assert stages['selection'] == {'mode':'pipeline','value':'minimal'}
    assert status_keys <= status['stages'][0].keys()
    assert {'profile','home','stages'} <= status.keys()
    assert {s['name'] for s in stages['stages'] if s['selected']} == {'data','tokenizer','pretrain'}
    assert all(s['state'] == 'skipped' for s in status['stages'] if not s['selected'])
    assert sum(s['selected'] for s in stages['stages']) == 3
    assert '05a' in [s['number'] for s in stages['stages']]
    script = PAGE.split('<script>')[1].split('</script>')[0]
    assert set(re.findall(r'\bstage\.([A-Za-z_]\w*)', script)) == stage_keys - {'order'} | {'full_name', 'explain'}   # P7 glossary, from stages --json --all
    assert set(re.findall(r'\brun\.([A-Za-z_]\w*)', script)) == (status_keys - {'name','number','selected'}) | {'metrics'}
    assert set(re.findall(r'\bchoice\.([A-Za-z_]\w*)', script)) == {'mode','value'}
    assert set(re.findall(r'\bdata\.status\.([A-Za-z_]\w*)', script)) == {'profile','stages'}
    assert set(re.findall(r'\bdata\.stages\.([A-Za-z_]\w*)', script)) == {'selection','stages'}
    assert "row['metrics'] = json.loads(metric_file.read_text()).get('metrics')" in (ROOT / 'stages/ui.bsh').read_text()
    for field in ('Stage order and selection','Pipeline or STAGES label','Circle number, name and side branch','Description','Implementation and checkpoint eligibility','Resolved input before a run','Profile and run home','Circle state and completed count','Current stage and elapsed time','Started, finished, wall time','Device and actual input','Key metrics','Run directory for checkpoint evaluation'):
        assert f'| {field} |' in DOC


def test_page_actions_are_cli_paths_and_accessible():
    assert '<button' in PAGE or "createElement('button')" in PAGE
    assert 'aria-label' in PAGE and 'aria-pressed' in PAGE and 'focus-visible' in PAGE
    assert 'role="status"' in PAGE and 'role="alert"' in PAGE
    assert "setInterval(poll,2000)" in PAGE
    assert 'fetch(\'api/state\'' in PAGE
    for command in (' run ', ' status ', ' eval ', ' --json --all'):
        assert command in PAGE
    for action in ('Select a circle / inspect details','Refresh every two seconds','Run a selected stage (shown for copying)','Show stage status (shown for copying)','Evaluate a checkpoint (shown for copying)','Start and stop UI'):
        assert f'| {action} |' in DOC
    assert 'app add nanopipe' in (ROOT / 'stages/ui.bsh').read_text()
    assert 'app rm nanopipe' in (ROOT / 'stages/ui.bsh').read_text()


def test_rendered_accessible_inventory(tmp_path):
    payload = {'stages': cli(tmp_path, 'stages'), 'status': cli(tmp_path, 'status')}
    result = subprocess.run(['node', str(ROOT / 'tests/ui_dom.cjs')], input=json.dumps(payload), text=True, capture_output=True, cwd=ROOT)
    assert result.returncode == 0, result.stderr
    dom = json.loads(result.stdout)
    assert dom['buttons'] == len(payload['stages']['stages'])
    assert dom['selected'] == 3
    assert all(row['label'].startswith(payload['stages']['stages'][i]['number'] + ' ') for i,row in enumerate(dom['actual']))
    assert all(row['state'] == 'skipped' for row in dom['actual'] if not row['selected'])
    assert 'side' in dom['side']
    assert {'Run status','Started','Finished','Wall time','Device','Implementation','Input read'} <= set(dom['fields'])
    assert any(' run ' in command for command in dom['codes'])
    assert any(' status ' in command for command in dom['codes'])
    assert any(' eval ' in command for command in dom['codes'])
    assert dom['clicked']['heading'] == '01 · data'
    assert not any(' eval ' in command for command in dom['clicked']['commands'])


def test_stages_override_is_named_by_cli(tmp_path):
    env = os.environ.copy()
    env.update(NANOPIPE_HOME=str(tmp_path / 'home'), STAGES='data,tokenizer,pretrain', PIPELINE='full', BASHY_HINTS='off')
    result = subprocess.run([str(ROOT / 'nanopipe'), 'stages', '--profile', 'tiny', '--json', '--all'], cwd=ROOT, env=env, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    data = json.loads(result.stdout)
    assert data['selection'] == {'mode':'stages','value':'data,tokenizer,pretrain'}
    assert sum(row['selected'] for row in data['stages']) == 3
