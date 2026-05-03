"""Render profile variants into a self-contained HTML comparison page."""

from __future__ import annotations

import json
from typing import Any

from careeros.config import load as load_careeros_config

_TEMPLATE = """\
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>%%OWNER_NAME%% — Profile Variants</title>
<style>
:root{--bg:#0f0f0f;--surface:#1a1a1a;--surface-2:#242424;--border:#333;--text:#e0e0e0;--text-dim:#888;--highlight:#ffd60a}
*{margin:0;padding:0;box-sizing:border-box}
body{font-family:'Inter',-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;background:var(--bg);color:var(--text);line-height:1.6}
.header{text-align:center;padding:2rem 1rem 1rem;border-bottom:1px solid var(--border);background:var(--surface)}
.header h1{font-size:1.6rem;font-weight:700;margin-bottom:.3rem}
.header p{color:var(--text-dim);font-size:.9rem;margin-bottom:.8rem}
.controls{display:flex;justify-content:center;flex-wrap:wrap;gap:.5rem;padding:1rem;background:var(--surface);border-bottom:1px solid var(--border);position:sticky;top:0;z-index:10}
.controls button{padding:.45rem 1rem;border:1px solid var(--border);border-radius:6px;background:var(--surface-2);color:var(--text);cursor:pointer;font-size:.82rem;font-weight:500;transition:all .2s}
.controls button:hover{border-color:var(--text-dim)}
.controls button.active{font-weight:700}
.controls .sep{width:1px;background:var(--border);align-self:stretch;margin:0 .3rem}
.dl-btn{font-size:.78rem;padding:.4rem .8rem;border-radius:6px;cursor:pointer;border:none;font-weight:600;transition:opacity .2s}
.dl-btn:hover{opacity:.85}
.container{max-width:1600px;margin:0 auto;padding:1.5rem}
.grid{display:grid;gap:1.5rem}
.grid[data-cols="1"]{grid-template-columns:1fr;max-width:720px;margin:0 auto}
.grid[data-cols="2"]{grid-template-columns:1fr 1fr}
.grid[data-cols="3"]{grid-template-columns:1fr 1fr 1fr}
.grid[data-cols="4"]{grid-template-columns:1fr 1fr 1fr 1fr}
.profile-col{min-width:0}
.col-header{font-size:.72rem;font-weight:700;text-transform:uppercase;letter-spacing:.1em;padding:.5rem 0;margin-bottom:1rem;border-bottom:2px solid;display:flex;justify-content:space-between;align-items:center}
.section{background:var(--surface);border:1px solid var(--border);border-radius:8px;padding:1.1rem;margin-bottom:.9rem}
.section h2{font-size:.68rem;text-transform:uppercase;letter-spacing:.08em;color:var(--text-dim);margin-bottom:.7rem}
.headline{font-size:1.15rem;font-weight:700;margin-bottom:.2rem}
.subhead{font-size:.9rem;color:var(--text-dim);margin-bottom:.6rem}
.summary{font-size:.85rem;line-height:1.7}
.job{border-left:3px solid var(--border);padding-left:.9rem;margin-bottom:1rem}
.job-title{font-weight:700;font-size:.9rem}
.job-company{color:var(--text-dim);font-size:.8rem;margin-bottom:.35rem}
.job ul{padding-left:1.1rem;font-size:.8rem}
.job li{margin-bottom:.25rem}
.skills{display:flex;flex-wrap:wrap;gap:.35rem}
.skill-tag{padding:.2rem .5rem;border-radius:4px;font-size:.72rem;border:1px solid var(--border);background:var(--surface-2)}
.skill-tag.emphasized{font-weight:600}
.metric-grid{display:grid;grid-template-columns:1fr 1fr;gap:.5rem}
.metric{background:var(--surface-2);border-radius:6px;padding:.6rem;text-align:center}
.metric .num{font-size:1.2rem;font-weight:700}
.metric .label{font-size:.65rem;color:var(--text-dim);text-transform:uppercase}
.edu{font-size:.85rem}
.edu-school{font-weight:600}
.edu-detail{color:var(--text-dim);font-size:.8rem}
@media(max-width:1100px){.grid[data-cols="3"],.grid[data-cols="4"]{grid-template-columns:1fr 1fr}}
@media(max-width:750px){.grid{grid-template-columns:1fr!important}}
@media print{
body{background:#fff;color:#111;font-size:9.5pt;line-height:1.45}
.header,.controls,[data-no-print]{display:none!important}
.container{padding:0;max-width:100%}
.grid{display:block!important}
.profile-col{display:none!important}
.profile-col.print-target{display:block!important}
.col-header{color:#222;border-color:#222}
.section{border:1px solid #ddd;background:#fff;page-break-inside:avoid}
.section h2{color:#666}
.headline{font-size:15pt;color:#111}
.subhead{color:#555}
.summary{color:#222}
.job{border-color:#bbb}
.job-title{color:#111}
.job-company{color:#555}
.job li{color:#222}
.skill-tag{border-color:#ccc;background:#f5f5f5;color:#222}
.skill-tag.emphasized{border-color:#333;color:#111}
.metric{background:#f5f5f5}
.metric .num{color:#111!important}
.metric .label{color:#555}
.dl-btn{display:none!important}
}
</style>
</head>
<body>
<div class="header">
<h1>%%OWNER_NAME%% — Profile Variants</h1>
<p>Same career. Multiple framings. Generated from career database.</p>
</div>
<div class="controls" id="controls"></div>
<div class="container"><div class="grid" id="grid"></div></div>
<script>
const PROFILES = %%PROFILES_JSON%%;

let selected = new Set(PROFILES.map(p => p.id));

function renderControls() {
  const el = document.getElementById('controls');
  let h = '<button onclick="selectAll()">All</button>';
  if (PROFILES.length >= 4) {
    h += '<button onclick="selectPair(\\''+PROFILES[0].id+'\\',\\''+PROFILES[1].id+'\\')">'+PROFILES[0].name+' vs '+PROFILES[1].name+'</button>';
    h += '<button onclick="selectPair(\\''+PROFILES[2].id+'\\',\\''+PROFILES[3].id+'\\')">'+PROFILES[2].name+' vs '+PROFILES[3].name+'</button>';
  }
  h += '<div class="sep"></div>';
  PROFILES.forEach(p => { h += '<button id="btn-'+p.id+'" onclick="toggle(\\''+p.id+'\\')" style="border-color:'+p.color+'">'+p.name+'</button>'; });
  h += '<div class="sep"></div>';
  PROFILES.forEach(p => { h += '<button class="dl-btn" onclick="downloadPDF(\\''+p.id+'\\')" style="background:'+p.color+';color:#000">\\u2B73 '+p.name+' PDF</button>'; });
  el.innerHTML = h;
}

function renderGrid() {
  const grid = document.getElementById('grid');
  const active = PROFILES.filter(p => selected.has(p.id));
  grid.setAttribute('data-cols', Math.min(active.length, 4));
  grid.innerHTML = active.map(renderProfile).join('');
  PROFILES.forEach(p => {
    const btn = document.getElementById('btn-' + p.id);
    if (!btn) return;
    if (selected.has(p.id)) { btn.classList.add('active'); btn.style.color = p.color; btn.style.background = p.color + '14'; }
    else { btn.classList.remove('active'); btn.style.color = ''; btn.style.background = ''; }
  });
}

function renderProfile(p) {
  const c = p.color;
  return '<div class="profile-col" data-profile="'+p.id+'">' +
    '<div class="col-header" style="color:'+c+';border-color:'+c+'"><span>'+p.name+'</span><span style="font-size:.6rem;font-weight:400;color:var(--text-dim);text-transform:none;letter-spacing:0">Best for: '+p.bestFor+'</span></div>' +
    '<div class="section"><h2>Headline</h2><div class="headline">'+p.headline+'</div><div class="subhead">'+p.location+'</div><div class="summary">'+p.summary+'</div></div>' +
    '<div class="section"><h2>Key Metrics</h2><div class="metric-grid">'+p.metrics.map(m => '<div class="metric"><div class="num" style="color:'+c+'">'+m.num+'</div><div class="label">'+m.label+'</div></div>').join('')+'</div></div>' +
    '<div class="section"><h2>Experience</h2>'+p.experience.map(j => '<div class="job" style="border-color:'+c+'"><div class="job-title">'+j.title+'</div><div class="job-company">'+j.company+'</div><ul>'+j.bullets.map(b => '<li>'+b+'</li>').join('')+'</ul></div>').join('')+'</div>' +
    '<div class="section"><h2>Skills</h2><div class="skills">'+p.skills.emphasized.map(s => '<span class="skill-tag emphasized" style="border-color:'+c+';color:'+c+'">'+s+'</span>').join('')+p.skills.other.map(s => '<span class="skill-tag">'+s+'</span>').join('')+'</div></div>' +
    '<div class="section"><h2>Education</h2><div class="edu"><div class="edu-school">'+p.education.school+'</div><div class="edu-detail">'+p.education.detail+'</div></div></div>' +
    '</div>';
}

function toggle(id) { if (selected.has(id)) { if (selected.size > 1) selected.delete(id); } else selected.add(id); renderGrid(); }
function selectAll() { selected = new Set(PROFILES.map(p => p.id)); renderGrid(); }
function selectPair(a, b) { selected = new Set([a, b]); renderGrid(); }
function downloadPDF(id) {
  document.querySelectorAll('.profile-col').forEach(el => el.classList.remove('print-target'));
  const t = document.querySelector('[data-profile="'+id+'"]');
  if (t) t.classList.add('print-target');
  const p = PROFILES.find(x => x.id === id);
  const orig = document.title;
  document.title = p ? p.filename : 'Resume';
  window.print();
  document.title = orig;
  if (t) t.classList.remove('print-target');
}

renderControls();
renderGrid();
</script>
</body>
</html>
"""


def render_comparison_html(
    profiles: list[dict[str, Any]],
    *,
    owner_name: str | None = None,
) -> str:
    """Render profile data into the self-contained comparison HTML."""

    if owner_name is None:
        owner_name = load_careeros_config().owner.name
    profiles_json = json.dumps(profiles, indent=2, ensure_ascii=False)
    return _TEMPLATE.replace("%%PROFILES_JSON%%", profiles_json).replace(
        "%%OWNER_NAME%%", owner_name or "Profile"
    )
