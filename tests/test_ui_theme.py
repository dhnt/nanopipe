"""P6 (71cc57ad): console dark/light mode, and progress/ETA only on the active stage."""
import json
import os
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "ui/index.html").read_text()


def _blocks():
    light = re.search(r":root\{(--[^}]*)\}", HTML).group(1)
    dark = re.search(r":root\[data-theme=dark\]\{([^}]*)\}", HTML).group(1)
    media = re.search(r"@media \(prefers-color-scheme:dark\)\{:root:not\(\[data-theme=light\]\)\{([^}]*)\}\}", HTML).group(1)
    names = lambda block: {d.split(":")[0] for d in block.split(";") if d}
    return names(light), names(dark), names(media), dark, media


def test_both_themes_define_every_colour_the_page_uses():
    light, dark, media, dark_block, media_block = _blocks()
    used = set(re.findall(r"var\((--[a-z-]+)\)", HTML)) - {"--dot"}
    assert used and used <= light and light == dark == media
    assert dark_block == media_block                      # auto-dark and chosen-dark look the same
    style = HTML.split("<style>")[1].split("</style>")[0]
    rules = re.sub(r":root(\[data-theme=dark\])?\{--[^}]*\}|@media[^{]*\{:root[^{]*\{[^}]*\}\}", "", style)
    assert not re.findall(r"#[0-9a-fA-F]{3,8}\b", rules.replace("#error", "").replace("#theme", ""))
    assert "--dot:#" not in HTML                          # the legend follows the theme too


def _run_theme(stored, clicks):
    script = HTML.split('<script id="theme-script">')[1].split("</script>")[0]
    probe = r"""
const vm=require('vm');const input=JSON.parse(require('fs').readFileSync(0,'utf8'));
const attrs={},store=input.stored==null?{}:{'nanopipe-theme':input.stored};let handler=null;
const button={textContent:'',attributes:{},setAttribute(k,v){this.attributes[k]=v},addEventListener(e,f){handler=f}};
const document={documentElement:{setAttribute(k,v){attrs[k]=v},removeAttribute(k){delete attrs[k]}},getElementById:()=>button};
const localStorage={getItem:k=>k in store?store[k]:null,setItem:(k,v)=>{store[k]=v}};
const seen=[];const snap=()=>seen.push({theme:attrs['data-theme']??null,text:button.textContent,label:button.attributes['aria-label'],stored:store['nanopipe-theme']??null});
vm.runInNewContext(input.script,{document,localStorage});snap();for(let i=0;i<input.clicks;i++){handler();snap()}
console.log(JSON.stringify(seen));"""
    out = subprocess.run(["node", "-e", probe], input=json.dumps({"script": script, "stored": stored, "clicks": clicks}),
                         text=True, capture_output=True)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def test_theme_toggle_cycles_auto_light_dark_and_is_remembered():
    seen = _run_theme(None, 3)
    assert [(s["theme"], s["text"], s["stored"]) for s in seen] == [
        (None, "◐ Auto", None), ("light", "☀ Light", "light"), ("dark", "☾ Dark", "dark"), (None, "◐ Auto", "auto")]
    assert seen[0]["label"] == "Colour theme: auto (follows the system)"
    assert _run_theme("dark", 0)[0]["theme"] == "dark"      # a stored choice applies at load
    assert _run_theme("purple", 0)[0]["theme"] is None      # an unknown value falls back to auto


def test_only_the_active_stage_carries_progress_and_eta(tmp_path):
    env = {**os.environ, "NANOPIPE_HOME": str(tmp_path), "BASHY_HINTS": "off", "PIPELINE": "minimal"}
    nanopipe = lambda *a: json.loads(subprocess.run([str(ROOT / "nanopipe"), *a, "--profile", "tiny", "--json", "--all"],
                                                    cwd=ROOT, text=True, capture_output=True, env=env).stdout)
    payload, status = nanopipe("stages"), nanopipe("status")
    status.pop("eta", None)
    rows = {r["name"]: r for r in status["stages"]}
    rows["data"].update(state="running", progress={"step": 2, "total": 8, "loss": 4.0, "rate": 1.0, "eta_s": 6, "updated": "x"})
    rows["tokenizer"].update(state="paused", progress={"step": 3, "total": 8, "loss": 4.0, "rate": 1.0, "eta_s": 5, "updated": "x"})
    rows["pretrain"].update(state="pending")
    eta = {"likely": "2026-11-30T20:00:00Z", "latest": "2026-11-30T21:30:00Z", "unknown": [],
           "remaining_s": {"likely": 60, "latest": 600},
           "stages": [{"stage": "data", "likely_s": 6, "latest_s": 6, "basis": "measured"},
                      {"stage": "tokenizer", "likely_s": 5, "latest_s": 5, "basis": "measured"},
                      {"stage": "pretrain", "likely_s": 90, "latest_s": 300, "basis": "history"}]}
    out = subprocess.run(["node", str(ROOT / "tests/ui_dom.cjs")], cwd=ROOT, text=True, capture_output=True,
                         input=json.dumps({"stages": payload, "status": status, "eta": eta}))
    assert out.returncode == 0, out.stderr
    circle = {c["name"]: c for c in json.loads(out.stdout)["circles"]}
    assert (circle["data"]["progress"], circle["data"]["eta"]) == (None, "6 s left")          # running: ETA; the bar is common (P7)
    assert (circle["tokenizer"]["progress"], circle["tokenizer"]["eta"]) == (None, "")         # paused: steady ring, no bar (P7)
    assert (circle["pretrain"]["progress"], circle["pretrain"]["eta"]) == (None, "")          # pending: neither


def test_hidden_progress_bars_are_not_drawn():
    # Owner report 2026-11-30: every stage showed an empty, animated progress track. `.stage progress{display:block}`
    # beat the browser's default [hidden]{display:none}, so each hidden bar was still drawn.
    style = HTML.split("<style>")[1].split("</style>")[0]
    assert "[hidden]{display:none!important}" in style
