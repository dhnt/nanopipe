"""Local increment view and its actual page renderer, without a server or training."""
import json
from pathlib import Path
import subprocess

from nanopipe import control, lineage

ROOT = Path(__file__).resolve().parents[1]


def test_increment_ui(tmp_path, monkeypatch):
    monkeypatch.setenv("NANOPIPE_HOME", str(tmp_path))
    bridge = (ROOT / "stages/ui.bsh").read_text().split("~~~py as py")[1].split("~~~")[0]
    scope = {}
    exec(bridge, scope)
    view = scope["increment_view"]
    assert view("tiny") is None
    with lineage.writer("tiny") as journal:
        journal.update(champion=0, training=dict(id=2, parent=0, generations=[3]),
                       versions=[dict(id=0, status="base", generations=[], source="private"),
                                 dict(id=1, status="rejected", generations=[1, 2], pruned=True,
                                      gate=dict(passed=False, suites=dict(recent=dict(passed=False, delta=.07))))])
        lineage.write("tiny", journal)
    monkeypatch.setattr(control, "state", lambda name, profile, selected=True: "running" if selected else "skipped")
    monkeypatch.setattr(control, "progress", lambda *args: dict(step=3, total=4, eta_s=12, loss=.4))
    info = view("tiny")
    assert "source" not in info["versions"][0]
    script = (ROOT / "ui/index.html").read_text().split("<script>")[1].split("</script>")[0]
    script = script.replace("poll();setInterval(poll,2000);", "")
    subprocess.run(["node", "--check"], input=script, text=True, check=True)
    driver = """
    const panel={lines:[],append(e){this.lines.push(e.textContent)},replaceChildren(){this.lines=[]}};
    const document={querySelector:()=>panel, createElement:()=>({})};
    """ + script + """
    const data={increment:JSON.parse(require('fs').readFileSync(0,'utf8')),status:{profile:'tiny'}};
    renderIncrements(data);
    if(panel.hidden)throw Error('missing increment');
    console.log(panel.lines.join(' '));
    renderIncrements({...data,cloud:{}});
    if(!panel.hidden)throw Error('cloud view');
    renderIncrements({});
    if(!panel.hidden)throw Error('dormant view');
    """
    text = subprocess.check_output(["node", "-e", driver], input=json.dumps(info), text=True)
    for label in ("Champion v0", "v1 rejected", "Gate failed", "recent +0.0700", "75%", "ETA 12 s", "v2 from v0"):
        assert label in text
