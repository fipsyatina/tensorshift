"""Record real CLI output in asciicast v2 with a self-contained offline viewer."""

import json
import os
import shlex
import subprocess
import time
from pathlib import Path

events = []
start = time.monotonic()
env = {k: v for k, v in os.environ.items() if not k.startswith("TS_")}
root = Path("reports/release")
root.mkdir(parents=True, exist_ok=True)


def add(line):
    events.append([round(time.monotonic() - start, 3), "o", line + "\r\n"])


for cmd in (
    "tensorshift --version",
    "tensorshift doctor",
    "tensorshift demo",
    "tensorshift bench --suite predictive",
    "python scripts/brief.py",
):
    add("$ " + cmd)
    with subprocess.Popen(
        shlex.split(cmd), stdout=subprocess.PIPE, text=True, env=env
    ) as live:
        for line in live.stdout:
            add(line.rstrip())
        assert live.wait() == 0
    add("")
    time.sleep(2.4 if cmd == "tensorshift demo" else 1.15)
cast = dict(
    version=2,
    width=105,
    height=28,
    duration=events[-1][0],
    title="TensorShift | Offline routing study",
    env={"TERM": "xterm-256color"},
)
(root / "demo.cast").write_text(
    "".join(json.dumps(row) + "\n" for row in [cast, *events])
)
viewer = """<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'">
<title>TensorShift · Local CLI recording</title>
<style>
*{box-sizing:border-box}body{margin:0;color:#e5e9f1;background:#10151d;font:16px system-ui}
main{width:min(100%,1080px);padding:clamp(16px,4vw,48px);margin:auto}header,footer{display:flex;align-items:center;gap:16px}
header{margin-bottom:20px;justify-content:space-between}h1{font-size:clamp(19px,3vw,26px);font-weight:550;margin:0}
header span{font-size:13px;color:#7adcca}pre{height:65vh;white-space:pre-wrap;overflow:auto;overflow-wrap:anywhere;border-radius:10px;
border:1px solid #334053;background:#080e15;padding:18px;line-height:1.55;font:14px/1.55 ui-monospace,monospace}
b{color:#7adcca}button{background:#96ebd5;border:0;border-radius:6px;color:#0b211f;font:inherit;padding:9px 16px;cursor:pointer}
input{flex:1;min-width:40px;accent-color:#7adcca}p{color:#abb7ca;font-size:14px;line-height:1.5}output{font-variant-numeric:tabular-nums;font-size:14px}
</style><main><header><h1>TensorShift / Terminal</h1><span>RECORDED LOCALLY</span></header>
<pre tabindex="0" aria-label="Recorded terminal" id="screenOut"></pre><footer><button id="play">Play</button>
<input aria-label="Recording time" type="range" min="0" value="0" step="0.001" id="pos"><output id="clock"></output></footer>
<p>Recorded from the installed CLI. Each order has an independent verdict. The last two lines show the paired cost difference and the policy that remains active. All amounts are simulated.</p>
</main><script>
const data=EVENTS, end=data.at(-1)[0], log=document.querySelector('pre'), slider=document.querySelector('input'), btn=document.querySelector('button');
slider.max=end;let playing=false,stamp=0,t=0,last=-1;
function render(x){
 t=Math.min(x,end);slider.value=t;clock.textContent=t.toFixed(1)+' / '+end.toFixed(1)+' s';
 let visible=data.filter(row=>row[0]<=t); if(visible.length!==last){last=visible.length;log.replaceChildren();
 for(const [,kind,line] of visible){let el=document.createElement(line.startsWith('$ ')?'b':'span');el.textContent=line;log.append(el)}
 log.scrollTop=log.scrollHeight}
 if(t>=end)playing=false;btn.textContent=playing?'Pause':t>=end?'Replay':'Play'
}
function tick(now){if(playing){render((now-stamp)/1000);if(playing)requestAnimationFrame(tick)}}
slider.oninput=()=>{playing=false;render(+slider.value)};
btn.onclick=()=>{playing=!playing;if(t>=end)t=0;stamp=performance.now()-t*1000;render(t);if(playing)requestAnimationFrame(tick)};
render(0);
</script></html>"""
(root / "demo.html").write_text(
    viewer.replace("EVENTS", json.dumps(events).replace("</", "<\\/"))
)
print(f"Captured {len(events)} output events in {events[-1][0]} s")
