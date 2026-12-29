#pragma once
#include <pgmspace.h>

const char WEB_UI_HTML[] PROGMEM = R"HTML(<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>Solar PMB Wi-Fi Dashboard</title>
<style>
  :root{--bg:#0b1016;--card:#131b24;--bd:#243347;--tx:#eef2f6;--mu:#8b9bb0;--ac:#38bdf8}
  *{box-sizing:border-box} body{margin:0;padding:12px;background:var(--bg);color:var(--tx);font-family:system-ui,-apple-system,sans-serif}
  .hdr{display:flex;justify-content:space-between;align-items:center;margin-bottom:10px}
  h1{margin:0;font-size:16px} .sub{font-size:11px;color:var(--mu)}
  .pill{padding:4px 9px;border-radius:999px;font-size:10.5px;font-weight:700;background:#361316;color:#fca5a5}
  .pill.ok{background:#14532d;color:#86efac}
  .grid{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:10px}
  .kpi{background:var(--card);border:1px solid var(--bd);border-radius:10px;padding:10px}
  .k{font-size:10px;color:var(--mu);text-transform:uppercase} .v{font-size:20px;font-weight:800;margin-top:2px}
  .s{font-size:11px;color:#94a3b8;margin-top:2px}
  .card{background:var(--card);border:1px solid var(--bd);border-radius:10px;padding:11px;margin-bottom:10px}
  .card h3{margin:0 0 8px;font-size:11px;color:var(--ac);text-transform:uppercase;letter-spacing:.04em}
  .leds{display:grid;grid-template-columns:repeat(4,1fr);gap:6px}
  .led{background:#091119;border:1px solid var(--bd);border-radius:8px;padding:7px 4px;text-align:center;font-size:10px;font-weight:700}
  .dot{width:12px;height:12px;border-radius:50%;background:#1e293b;margin:0 auto 4px;border:1px solid #334155}
  .row{display:flex;gap:6px;flex-wrap:wrap}
  button{background:#1e293b;color:var(--tx);border:1px solid #334155;border-radius:8px;padding:9px 10px;font-size:12px;font-weight:700;flex:1;cursor:pointer}
  button.pri{background:#0ea5e9;color:#06121e;border:0}
  button.warn{background:#78350f;color:#fde68a;border-color:#a16207}
  input[type=number]{background:#091119;border:1px solid #334155;color:var(--tx);border-radius:7px;padding:7px;width:100%;font-size:13px}
  .fld{flex:1} .fld label{display:block;font-size:10px;color:var(--mu);margin-bottom:3px}
  #msg{font-size:11px;color:#7dd3fc;min-height:15px;margin-top:6px}
</style>
</head>
<body>
  <div class="hdr">
    <div><h1>STM32 Solar PMB</h1><div class="sub" id="brd">Connecting...</div></div>
    <span class="pill" id="lnk">OFFLINE</span>
  </div>
  <div class="grid">
    <div class="kpi"><div class="k">PV Input (24–60V)</div><div class="v" style="color:#facc15" id="pvW">0 W</div><div class="s" id="pvVI">0.0 V • 0.0 A</div></div>
    <div class="kpi"><div class="k">Battery (25.6V 8S)</div><div class="v" style="color:#22c55e" id="soc">0%</div><div class="s" id="batVI">0.0 V • 0.0 A</div></div>
    <div class="kpi"><div class="k">Reg Out (≤26V)</div><div class="v" style="color:#38bdf8" id="outV">0.0 V</div><div class="s" id="outI">0.0 A • 0 W</div></div>
    <div class="kpi"><div class="k">Pack / Temp</div><div class="v" id="ahV">12 Ah</div><div class="s" id="tmpLim">25 °C • 6.0A 0.5C</div></div>
  </div>
  <div class="card">
    <h3>Tracer Status LEDs</h3>
    <div class="leds">
      <div class="led"><div class="dot" id="d0"></div>CHG</div>
      <div class="led"><div class="dot" id="d3"></div>ALERT</div>
      <div class="led"><div class="dot" id="d4"></div>ALARM</div>
      <div class="led"><div class="dot" id="d5"></div>FAULT</div>
    </div>
  </div>
  <div class="card">
    <h3>Load Control</h3>
    <div class="row">
      <button class="pri" onclick="cmd('load 1 on')">LOAD 1 ON</button>
      <button onclick="cmd('load 1 off')">LOAD 1 OFF</button>
      <button class="warn" onclick="cmd('clear')">CLEAR FLT</button>
    </div>
    <div class="row" style="margin-top:6px" id="v2Row">
      <button onclick="cmd('load 2 on')">CH2 ON (v2)</button>
      <button onclick="cmd('load 2 off')">CH2 OFF (v2)</button>
    </div>
  </div>
  <div class="card">
    <h3>Battery Capacity (0.5C Auto Limit)</h3>
    <div class="row">
      <button onclick="cmd('ah 6')">6 Ah<br><small>3A</small></button>
      <button onclick="cmd('ah 12')">12 Ah<br><small>6A</small></button>
      <button onclick="cmd('ah 18')">18 Ah<br><small>9A</small></button>
      <button onclick="cmd('ah 24')">24 Ah<br><small>10A</small></button>
    </div>
  </div>
  <div class="card">
    <h3>SoC Load Cut / Reconnect</h3>
    <div class="row" style="align-items:end">
      <div class="fld"><label>SoC OFF %</label><input type="number" id="sOff" min="5" max="80" value="15"/></div>
      <div class="fld"><label>SoC ON %</label><input type="number" id="sOn" min="10" max="95" value="25"/></div>
      <button class="pri" style="flex:0.8" onclick="saveSoc()">Apply</button>
    </div>
    <div id="msg"></div>
  </div>
<script>
const LCOL = {d0:'#22c55e', d3:'#facc15', d4:'#f97316', d5:'#ef4444'};
function setLed(id, on){
  const el = document.getElementById(id);
  el.style.background = on ? LCOL[id] : '#1e293b';
  el.style.boxShadow = on ? '0 0 8px ' + LCOL[id] : 'none';
}
async function cmd(c){
  try{
    const r = await fetch('/api/cmd?c=' + encodeURIComponent(c), {method:'POST'});
    document.getElementById('msg').textContent = await r.text();
    poll();
  }catch(e){ document.getElementById('msg').textContent = 'ERR: ' + e; }
}
async function saveSoc(){
  await cmd('socoff ' + document.getElementById('sOff').value);
  await cmd('socon ' + document.getElementById('sOn').value);
}
async function poll(){
  try{
    const d = await (await fetch('/api/status')).json();
    document.getElementById('brd').textContent = d.board;
    const lk = document.getElementById('lnk');
    lk.textContent = d.link ? 'ONLINE' : 'NO LINK';
    lk.className = 'pill' + (d.link ? ' ok' : '');
    document.getElementById('pvW').textContent = Math.round(d.vpv * d.ipv) + ' W';
    document.getElementById('pvVI').textContent = d.vpv.toFixed(1) + ' V • ' + d.ipv.toFixed(2) + ' A';
    document.getElementById('soc').textContent = d.soc + '%';
    document.getElementById('batVI').textContent = d.vbat.toFixed(1) + ' V • ' + d.ibat.toFixed(2) + ' A';
    document.getElementById('outV').textContent = d.vload.toFixed(1) + ' V';
    document.getElementById('outI').textContent = d.iload.toFixed(2) + ' A • ' + Math.round(d.vload * d.iload) + ' W';
    document.getElementById('ahV').textContent = d.ah + ' Ah';
    document.getElementById('tmpLim').textContent = d.temp.toFixed(0) + ' °C • ' + (d.chgLim/1000).toFixed(1) + 'A 0.5C';
    setLed('d0', (d.leds & 1) !== 0);
    setLed('d3', (d.leds & 8) !== 0);
    setLed('d4', (d.leds & 16) !== 0);
    setLed('d5', (d.leds & 32) !== 0);
    document.getElementById('v2Row').style.display = d.board.includes('v2') ? 'flex' : 'none';
  }catch(e){}
}
poll();
setInterval(poll, 1500);
</script>
</body>
</html>)HTML";
