<!DOCTYPE html>
<html lang="zh-Hant">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>Holo 直播存檔播放器</title>
<style>
:root{--bg:#0f1117;--card:#181b24;--line:#272b38;--fg:#e8eaf0;--mute:#8a90a2;--acc:#5aa9ff}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.5 system-ui,-apple-system,"Noto Sans TC",sans-serif;padding-bottom:env(safe-area-inset-bottom)}
header{padding:12px 14px;display:flex;gap:8px;align-items:center;justify-content:space-between;border-bottom:1px solid var(--line)}
h1{font-size:16px;margin:0}
button,select,input{font:inherit;color:var(--fg);background:var(--card);border:1px solid var(--line);border-radius:8px;padding:7px 11px}
button{cursor:pointer}button:active{background:#222736}
button.on{border-color:var(--acc);color:var(--acc)}
main{max-width:900px;margin:0 auto}
#stage{position:relative;width:100%;aspect-ratio:16/9;background:#000;display:grid;place-items:center;color:var(--mute);font-size:13px}
#box{position:absolute;inset:0;background:#000}
#box iframe,#box #yt{width:100%;height:100%;border:0}
#box.mini{position:fixed;inset:auto;right:12px;bottom:calc(12px + env(safe-area-inset-bottom));width:min(62vw,340px);height:auto;aspect-ratio:16/9;z-index:50;border-radius:10px;overflow:hidden;box-shadow:0 8px 30px #000a;border:1px solid var(--line)}
.mbar{display:none;position:absolute;top:0;left:0;right:0;height:30px;z-index:2;background:linear-gradient(#000c,#0000);touch-action:none;cursor:grab;justify-content:flex-end;gap:2px;padding:2px}
#box.mini .mbar{display:flex}
.mbar button{background:#0008;border:0;padding:2px 9px;border-radius:6px}
#now{padding:10px 14px;font-weight:600}
#ctrl{display:flex;flex-wrap:wrap;gap:8px;padding:0 14px 12px}
#tools{display:flex;flex-wrap:wrap;gap:8px;padding:10px 14px;border-top:1px solid var(--line);position:sticky;top:0;background:var(--bg);z-index:5}
#q{flex:1 1 140px;min-width:0}
#chSel{max-width:100%}
ul{list-style:none;margin:0;padding:0}
#grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(210px,1fr));gap:12px;padding:12px 14px 110px}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;overflow:hidden;cursor:pointer}
.card:active{background:#222736}
.card.cur{border-color:var(--acc)}
.thumb{position:relative;aspect-ratio:16/9;background:#000}
.thumb img{width:100%;height:100%;object-fit:cover;display:block}
.dur{position:absolute;right:6px;bottom:6px;background:#000c;font-size:11px;padding:1px 5px;border-radius:4px}
.tag{position:absolute;left:6px;top:6px;background:var(--acc);color:#001;font-size:11px;font-weight:600;padding:1px 6px;border-radius:4px}
.card .info{padding:8px 10px 10px}
.card .info b{font-weight:500;font-size:14px;line-height:1.4;overflow:hidden;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical}
.card .info .m{color:var(--mute);font-size:12px;margin-top:3px}
.card.w .info b{color:var(--mute)}
.pg{height:3px;background:var(--line)}.pg i{display:block;height:100%;background:var(--acc)}
.empty{padding:28px 18px;color:var(--mute);grid-column:1/-1}
#btnBack{display:none}
body.v-watch #btnBack{display:inline-block}
body.v-watch #btnImport,body.v-watch #tools,body.v-watch #grid,body.v-watch #tabs,body.v-watch #nowPage{display:none}
body.v-list #now,body.v-list #err,body.v-list #ctrl,body.v-list #subs,body.v-list #stage>span{display:none!important}
body.v-list #stage{aspect-ratio:auto;height:0;overflow:visible}
body.v-list #box:not(.mini){display:none}
#today{font-size:12px;color:var(--mute);margin-top:1px}
#tabs{display:flex;border-bottom:1px solid var(--line)}
#tabs .tab{flex:1;border:0;border-bottom:3px solid transparent;border-radius:0;background:none;padding:11px 0;color:var(--mute)}
#tabs .tab.on{color:var(--fg);border-bottom-color:var(--acc);font-weight:600}
.sec{padding:14px 14px 8px;font-weight:600;display:flex;align-items:center;gap:8px}
.dot{width:9px;height:9px;border-radius:50%;background:#ff4d5e;animation:pl 1.4s infinite}
@keyframes pl{50%{opacity:.3}}
.cgrid{display:grid;grid-template-columns:repeat(auto-fill,minmax(210px,1fr));gap:12px;padding:0 14px}
#nowPage{padding-bottom:110px}
#liveMsg{color:#ff8a8a;font-size:13px;padding:10px 14px}
.tag.live{background:#ff4d5e;color:#fff}.tag.up{background:#e6a23c}
body.p-now #tools,body.p-now #grid{display:none}
body.p-past #nowPage{display:none}
.empty code{background:var(--card);padding:1px 6px;border-radius:4px}
dialog{background:var(--card);color:var(--fg);border:1px solid var(--line);border-radius:12px;width:min(92vw,520px)}
dialog::backdrop{background:#000a}
textarea{width:100%;height:160px;background:var(--bg);color:var(--fg);border:1px solid var(--line);border-radius:8px;padding:8px;font:13px monospace}
#err{color:#ff8a8a;padding:0 14px 8px;font-size:13px}
#subs{margin:0 14px 12px;border:1px solid var(--line);border-radius:10px;background:var(--card)}
#subHead{display:flex;justify-content:space-between;align-items:center;padding:8px 12px;border-bottom:1px solid var(--line);font-size:13px}
#subHead label{margin-left:10px;color:var(--mute)}
#subBody{max-height:240px;overflow-y:auto;position:relative;overscroll-behavior:contain}
.cue{padding:7px 12px;cursor:pointer;border-left:3px solid transparent}
.cue.act{background:#1a2234;border-left-color:var(--acc)}
.cue .ja{color:var(--fg)}
.cue .zh{color:#9fd0ff;margin-top:1px}
.cue small{color:var(--mute);font-size:11px;margin-right:6px}
.nosub{padding:14px;color:var(--mute);font-size:13px}
#subs.hja .ja,#subs.hzh .zh{display:none}
@media (prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}}
</style>
</head>
<body>
<header>
  <button id="btnBack">← 清單</button>
  <div style="flex:1;min-width:0"><h1>Holo 直播存檔播放器</h1><div id="today"></div></div>
  <button id="btnImport">匯入清單</button>
</header>
<main>
  <div id="stage">
    <span>選一支影片開始播放</span>
    <div id="box">
      <div class="mbar" id="mbar"><button id="mbExpand" title="回到大畫面">⤢</button><button id="mbClose" title="關閉子母畫面">✕</button></div>
      <div id="yt"></div>
    </div>
  </div>
  <div id="now">—</div>
  <div id="err"></div>
  <div id="ctrl">
    <button id="prev">⏮ 上一支</button>
    <button id="next">下一支 ⏭</button>
    <button id="btnMini">子母畫面</button>
    <button id="btnAuto" class="on" title="捲到播放器之外時自動縮成小視窗">自動縮小</button>
    <select id="rate"><option>0.75</option><option selected>1</option><option>1.25</option><option>1.5</option><option>2</option></select>
  </div>
  <section id="subs" hidden>
    <div id="subHead"><b>字幕對照</b><span><label><input type="checkbox" id="showJa" checked> 日文</label><label><input type="checkbox" id="showZh" checked> 繁中</label></span></div>
    <div id="subBody"></div>
  </section>
  <nav id="tabs">
    <button class="tab on" data-p="now">直播</button>
    <button class="tab" data-p="past">歷史直播</button>
  </nav>
  <section id="nowPage">
    <div class="sec"><span class="dot"></span>正在直播</div>
    <div class="cgrid" id="liveGrid"></div>
    <div class="sec">⏰ 即將直播</div>
    <div class="cgrid" id="upGrid"></div>
    <div id="liveMsg"></div>
  </section>
  <div id="tools">
    <input id="q" type="search" placeholder="搜尋標題…">
    <select id="chSel"></select>
    <select id="sortSel"><option value="new">日期 新→舊</option><option value="old">日期 舊→新</option><option value="title">標題</option><option value="dur">時長</option></select>
    <button id="btnHide">隱藏已看</button>
  </div>
  <div id="grid"></div>
</main>

<dialog id="dlg">
  <form method="dialog">
    <p style="margin-top:0">貼上 <code>streams.json</code>（影片清單）或字幕 JSON 的內容，或一行一個 YouTube 網址／影片 ID：</p>
    <textarea id="ta"></textarea>
    <p><input type="file" id="file" accept=".json,.txt,.csv" multiple> <small style="color:var(--mute)">可一次選多個字幕檔，選完立刻匯入</small></p>
    <p id="impMsg" style="color:var(--acc);margin:0 0 8px"></p>
    <div style="display:flex;gap:8px;justify-content:flex-end">
      <button value="x">取消</button>
      <button id="ok" value="ok">匯入（合併）</button>
      <button id="clear" value="x" style="color:#ff8a8a">清空全部</button>
    </div>
  </form>
</dialog>

<script>
const $ = s => document.querySelector(s);
const LS = {
  get(k, d){ try { const v = JSON.parse(localStorage.getItem(k)); return v ?? d } catch { return d } },
  set(k, v){ try { localStorage.setItem(k, JSON.stringify(v)) } catch {} }
};
let videos = LS.get('hs_videos', []), watched = LS.get('hs_watched', {}), prog = LS.get('hs_prog', {});
let chFilter = LS.get('hs_ch', ''), order = LS.get('hs_order', 'new'), hideWatched = LS.get('hs_hide', false), autoMini = LS.get('hs_auto', true);
let viewMode = 'list', pushed = false, hasSubs = new Set();
const TZ = 'Asia/Taipei';
let liveList = [], liveStamp = 0, liveMsg = '', page = LS.get('hs_page', 'now');
const fmtWhen = iso => new Date(iso).toLocaleString('zh-TW', { timeZone: TZ, month: 'numeric', day: 'numeric', weekday: 'short', hour: '2-digit', minute: '2-digit', hour12: false });
const applyBody = () => { document.body.className = 'v-' + viewMode + ' p-' + page };
const syncTabs = () => document.querySelectorAll('.tab').forEach(b => b.classList.toggle('on', b.dataset.p === page));
let curId = null, player = null, apiReady = false, pending = null, manualMini = false, outOfView = false, started = false;

const fmtDate = d => d && d.length === 8 ? `${d.slice(0,4)}-${d.slice(4,6)}-${d.slice(6)}` : (d || '');
const fmtDur = s => { if (!s) return ''; const h = Math.floor(s/3600), m = Math.floor(s%3600/60), x = s%60;
  return (h ? h + ':' + String(m).padStart(2,'0') : m) + ':' + String(x).padStart(2,'0') };
const byId = id => videos.find(v => v.id === id) || liveList.find(v => v.id === id);

function view(){
  const q = $('#q').value.trim().toLowerCase();
  let a = videos.filter(v => (!q || (v.title || v.id).toLowerCase().includes(q)) && !(hideWatched && watched[v.id]) && (!chFilter || v.ch === chFilter));
  const cmp = {
    new: (x, y) => (y.upload_date || '').localeCompare(x.upload_date || ''),
    old: (x, y) => (x.upload_date || '').localeCompare(y.upload_date || ''),
    title: (x, y) => (x.title || x.id).localeCompare(y.title || y.id, 'zh-Hant'),
    dur: (x, y) => (y.duration_sec || 0) - (x.duration_sec || 0)
  };
  a.sort(cmp[order] || cmp.new);
  return a;
}

function render(){
  const g = $('#grid'); g.textContent = '';
  const a = view();
  if (!videos.length){
    g.innerHTML = '<div class="empty">還沒有清單。等排程產生 <code>streams.json</code>，或按右上角「匯入清單」手動貼上。</div>';
  }
  for (const v of a){
    const d = document.createElement('div');
    d.className = 'card' + (v.id === curId ? ' cur' : '') + (watched[v.id] ? ' w' : '');
    const th = document.createElement('div'); th.className = 'thumb';
    const img = document.createElement('img');
    img.loading = 'lazy'; img.alt = ''; img.src = 'https://i.ytimg.com/vi/' + v.id + '/mqdefault.jpg';
    img.onerror = () => { img.style.display = 'none' };
    th.append(img);
    if (hasSubs.has(v.id)){ const t = document.createElement('span'); t.className = 'tag'; t.textContent = '字幕'; th.append(t) }
    if (v.duration_sec){ const du = document.createElement('span'); du.className = 'dur'; du.textContent = fmtDur(v.duration_sec); th.append(du) }
    d.append(th);
    if (prog[v.id] && v.duration_sec && !watched[v.id]){
      const pg = document.createElement('div'); pg.className = 'pg';
      pg.innerHTML = '<i style="width:' + Math.min(100, prog[v.id] / v.duration_sec * 100) + '%"></i>';
      d.append(pg);
    }
    const info = document.createElement('div'); info.className = 'info';
    const b = document.createElement('b'); b.textContent = (watched[v.id] ? '✓ ' : '') + (v.title || v.id);
    const m = document.createElement('div'); m.className = 'm'; m.textContent = (v.ch ? v.ch + ' · ' : '') + fmtDate(v.upload_date);
    info.append(b, m); d.append(info);
    d.onclick = () => { pushed = true; location.hash = '#v=' + v.id };
    g.append(d);
  }
  const chs = [...new Set(videos.map(v => v.ch).filter(Boolean))].sort((x, y) => x.localeCompare(y, 'zh-Hant'));
  if (chFilter && !chs.includes(chFilter)) chFilter = '';
  const cs = $('#chSel'); cs.hidden = chs.length < 2; cs.textContent = '';
  for (const [val, txt] of [['', '全部頻道'], ...chs.map(c => [c, c])]){ const o = document.createElement('option'); o.value = val; o.textContent = txt; cs.append(o) }
  cs.value = chFilter;
  $('#sortSel').value = order;
  $('#btnHide').classList.toggle('on', hideWatched);
  $('#btnAuto').classList.toggle('on', autoMini);
  renderLive();
}

/* ---- 分頁：清單 / 播放（用網址 # 切換，手機返回鍵可回清單） ---- */
function route(){
  const m = location.hash.match(/^#v=([\w-]{11})$/);
  viewMode = m ? 'watch' : 'list';
  applyBody();
  if (m && (m[1] !== curId || !started)) play(m[1]);
  updateMini(); render();
  if (m) window.scrollTo(0, 0);
}
addEventListener('hashchange', route);
$('#btnBack').onclick = () => { if (pushed) history.back(); else location.hash = '#list' };

/* ---- YouTube player ---- */
const s = document.createElement('script'); s.src = 'https://www.youtube.com/iframe_api'; document.head.append(s);
window.onYouTubeIframeAPIReady = () => { apiReady = true; if (pending) play(pending) };

function play(id){
  curId = id; $('#err').textContent = '';
  const v = byId(id);
  $('#now').textContent = v ? (v.title || v.id) : id;
  loadSubs(id);
  if (!apiReady){ pending = id; render(); return }
  const start = (v && v.status === 'live') ? 0 : prog[id] > 15 ? Math.floor(prog[id] - 3) : 0;
  started = true;
  if (!player){
    player = new YT.Player('yt', {
      videoId: id,
      playerVars: { playsinline: 1, rel: 0, autoplay: 1, start },
      events: {
        onReady: e => e.target.setPlaybackRate(+$('#rate').value),
        onStateChange: e => { if (e.data === YT.PlayerState.ENDED){ watched[curId] = 1; LS.set('hs_watched', watched); step(1) } },
        onError: e => { $('#err').innerHTML = '無法播放（錯誤 ' + e.data + '）：可能被禁止嵌入，或網頁是用 file:// 開啟。<a style="color:var(--acc)" target="_blank" rel="noopener" href="https://www.youtube.com/watch?v=' + curId + '">到 YouTube 開啟</a>' }
      }
    });
  } else {
    player.loadVideoById({ videoId: id, startSeconds: start });
    player.setPlaybackRate(+$('#rate').value);
  }
  updateMini(); render();
}

function step(d){
  const a = view(); const i = a.findIndex(v => v.id === curId);
  const n = a[i + d] || (i < 0 ? a[0] : null);
  if (!n) return;
  if (viewMode === 'watch') history.replaceState(null, '', '#v=' + n.id);
  play(n.id);
}

setInterval(() => {
  try {
    if (player && curId && player.getPlayerState && player.getPlayerState() === 1 && !(byId(curId) || {}).status?.match(/^(live|upcoming)$/)){
      prog[curId] = Math.floor(player.getCurrentTime()); LS.set('hs_prog', prog);
    }
  } catch {}
}, 5000);

/* ---- 子母畫面（頁內浮動小視窗，播放不中斷） ---- */
function updateMini(){
  const on = started && (viewMode === 'list' || manualMini || (autoMini && outOfView));
  $('#box').classList.toggle('mini', on);
  $('#btnMini').classList.toggle('on', manualMini);
}
new IntersectionObserver(([e]) => { outOfView = !e.isIntersecting; updateMini() }, { threshold: 0.15 }).observe($('#stage'));
$('#btnMini').onclick = () => { manualMini = !manualMini; updateMini() };
$('#btnAuto').onclick = () => { autoMini = !autoMini; LS.set('hs_auto', autoMini); updateMini(); render() };
$('#mbExpand').onclick = () => {
  if (viewMode === 'list'){ pushed = true; location.hash = '#v=' + curId; return }
  manualMini = false; updateMini(); $('#stage').scrollIntoView({ behavior: 'smooth', block: 'start' });
};
$('#mbClose').onclick = () => {
  if (viewMode === 'list'){ try { player.stopVideo() } catch {} started = false; updateMini(); render(); return }
  manualMini = false; autoMini = false; LS.set('hs_auto', false); updateMini(); render();
};

(() => { // 拖曳小視窗
  const box = $('#box'), bar = $('#mbar'); let ox, oy, drag = false;
  bar.addEventListener('pointerdown', e => {
    if (e.target.closest('button')) return;
    const r = box.getBoundingClientRect(); ox = e.clientX - r.left; oy = e.clientY - r.top; drag = true;
    bar.setPointerCapture(e.pointerId);
  });
  bar.addEventListener('pointermove', e => {
    if (!drag) return;
    const w = box.offsetWidth, h = box.offsetHeight;
    box.style.right = box.style.bottom = 'auto';
    box.style.left = Math.max(0, Math.min(innerWidth - w, e.clientX - ox)) + 'px';
    box.style.top = Math.max(0, Math.min(innerHeight - h, e.clientY - oy)) + 'px';
  });
  bar.addEventListener('pointerup', () => drag = false);
})();

/* ---- 匯入 ---- */
function parseInput(text){
  text = text.trim(); if (!text) return [];
  try {
    const j = JSON.parse(text);
    if (Array.isArray(j)) return j.filter(x => x && x.id).map(x => ({ id: x.id, title: x.title, upload_date: x.upload_date, duration_sec: x.duration_sec, ch: x.ch }));
  } catch {}
  const out = [];
  for (const line of text.split(/\r?\n/)){
    const l = line.trim();
    const m = l.match(/(?:v=|youtu\.be\/|shorts\/|live\/)([\w-]{11})/) || l.match(/^([\w-]{11})$/);
    if (m) out.push({ id: m[1] });
  }
  return out;
}
$('#btnImport').onclick = () => $('#dlg').showModal();
async function importText(text){
  text = text.trim(); if (!text) return '';
  let j; try { j = JSON.parse(text) } catch {}
  const list = j && !Array.isArray(j) && j.cues ? [j] : (Array.isArray(j) && j[0] && j[0].cues ? j : []);
  if (list.length){
    let n = 0;
    for (const x of list) if (x.id && Array.isArray(x.cues)){ await IDB.set(x.id, x.cues); hasSubs.add(x.id); n++ }
    if (curId) loadSubs(curId);
    render();
    return `已匯入 ${n} 支影片的字幕`;
  }
  const add = parseInput(text);
  const map = new Map(videos.map(v => [v.id, v]));
  for (const v of add) map.set(v.id, { ...map.get(v.id), ...v });
  videos = [...map.values()]; LS.set('hs_videos', videos); render();
  return `清單共 ${videos.length} 支影片`;
}
$('#file').onchange = async e => {
  const msgs = [];
  for (const f of e.target.files) msgs.push(await importText(await f.text()));
  $('#impMsg').textContent = msgs.filter(Boolean).join('；'); e.target.value = '';
};
$('#ok').onclick = async () => { const m = await importText($('#ta').value); $('#ta').value = ''; $('#impMsg').textContent = m };

/* ---- 字幕對照 ---- */
const IDB = {
  db: null, mem: new Map(),
  open(){ return new Promise(r => { try {
    const q = indexedDB.open('hs', 1);
    q.onupgradeneeded = () => q.result.createObjectStore('subs');
    q.onsuccess = () => { this.db = q.result; r() }; q.onerror = () => r();
  } catch { r() } }) },
  keys(){ return new Promise(r => { if (!this.db) return r([...this.mem.keys()]); try {
    const q = this.db.transaction('subs').objectStore('subs').getAllKeys();
    q.onsuccess = () => r(q.result || []); q.onerror = () => r([]);
  } catch { r([]) } }) },
  get(id){ return new Promise(r => { if (!this.db) return r(this.mem.get(id) || null); try {
    const q = this.db.transaction('subs').objectStore('subs').get(id);
    q.onsuccess = () => r(q.result || null); q.onerror = () => r(null);
  } catch { r(null) } }) },
  set(id, v){ this.mem.set(id, v); return new Promise(r => { if (!this.db) return r(false); try {
    const t = this.db.transaction('subs', 'readwrite'); t.objectStore('subs').put(v, id);
    t.oncomplete = () => r(true); t.onerror = () => r(false);
  } catch { r(false) } }) }
};
let cues = [], cueEls = [], actIdx = -1;
async function loadSubs(id){
  const c = await IDB.get(id);
  if (id !== curId) return;
  cues = c || []; cueEls = []; actIdx = -1;
  const body = $('#subBody'); body.textContent = '';
  $('#subs').hidden = false;
  if (!cues.length){
    body.innerHTML = '<div class="nosub">這支影片還沒有字幕。用 build_subs.py 產生字幕 JSON，再從「匯入清單」匯入。</div>';
    return;
  }
  const frag = document.createDocumentFragment();
  cues.forEach((c, i) => {
    const d = document.createElement('div'); d.className = 'cue';
    const t = fmtDur(Math.floor(c.s));
    d.innerHTML = '<div class="ja"><small></small><span></span></div><div class="zh"></div>';
    d.querySelector('small').textContent = t;
    d.querySelector('.ja span').textContent = c.ja || '';
    d.querySelector('.zh').textContent = c.zh || '';
    if (!c.zh) d.querySelector('.zh').style.display = 'none';
    d.onclick = () => player && player.seekTo(c.s, true);
    frag.append(d); cueEls.push(d);
  });
  body.append(frag);
}
function findCue(t){
  let lo = 0, hi = cues.length - 1, ans = -1;
  while (lo <= hi){ const m = (lo + hi) >> 1; if (cues[m].s <= t){ ans = m; lo = m + 1 } else hi = m - 1 }
  return ans >= 0 && t <= cues[ans].e + 1.5 ? ans : -1;
}
setInterval(() => {
  if (!cues.length || !player || !player.getCurrentTime) return;
  let i; try { i = findCue(player.getCurrentTime()) } catch { return }
  if (i === actIdx) return;
  if (cueEls[actIdx]) cueEls[actIdx].classList.remove('act');
  actIdx = i;
  const el = cueEls[i]; if (!el) return;
  el.classList.add('act');
  const b = $('#subBody');
  b.scrollTo({ top: el.offsetTop - b.clientHeight / 2 + el.clientHeight / 2, behavior: 'smooth' });
}, 300);
for (const [id, cls] of [['showJa', 'hja'], ['showZh', 'hzh']])
  $('#' + id).onchange = e => $('#subs').classList.toggle(cls, !e.target.checked);
$('#clear').onclick = () => { LS.set('hs_seen', []); videos = []; watched = {}; prog = {}; ['hs_videos','hs_watched','hs_prog'].forEach(k => LS.set(k, k === 'hs_videos' ? [] : {})); render() };

/* ---- 直播狀態與歷史清單：讀取排程產生的 live.json / streams.json ---- */
let liveBusy = false;
async function fetchLive(){
  if (liveBusy) return; liveBusy = true;
  try {
    const r = await fetch('live.json', { cache: 'no-store' });
    if (!r.ok) throw new Error('HTTP ' + r.status);
    const j = await r.json();
    liveList = [...(j.live || []), ...(j.upcoming || [])];
    liveMsg = ''; liveStamp = Date.now();
  } catch (e){ liveMsg = '更新直播狀態失敗：' + e.message }
  liveBusy = false; render();
}
async function loadStreams(){
  try {
    const r = await fetch('streams.json', { cache: 'no-cache' });
    if (!r.ok) return;
    const j = await r.json();
    if (!Array.isArray(j)) return;
    const map = new Map(videos.map(v => [v.id, v]));
    for (const v of j) if (v && v.id) map.set(v.id, { ...map.get(v.id), ...v });
    videos = [...map.values()]; LS.set('hs_videos', videos); render();
  } catch {}
}
function liveCard(v){
  const d = document.createElement('div'); d.className = 'card' + (v.id === curId ? ' cur' : '');
  const th = document.createElement('div'); th.className = 'thumb';
  const img = document.createElement('img'); img.loading = 'lazy'; img.alt = '';
  img.src = 'https://i.ytimg.com/vi/' + v.id + '/mqdefault.jpg'; img.onerror = () => { img.style.display = 'none' };
  const t = document.createElement('span'); t.className = 'tag ' + (v.status === 'live' ? 'live' : 'up');
  t.textContent = v.status === 'live' ? '● 直播中' : '預約';
  th.append(img, t); d.append(th);
  const info = document.createElement('div'); info.className = 'info';
  const b = document.createElement('b'); b.textContent = v.title;
  const m = document.createElement('div'); m.className = 'm';
  m.textContent = (v.ch ? v.ch + ' · ' : '') + (v.status === 'live' ? '開始於 ' : '預計 ') + fmtWhen(v.start);
  info.append(b, m); d.append(info);
  d.onclick = () => { pushed = true; location.hash = '#v=' + v.id };
  return d;
}
function fillLive(el, list, empty){
  el.textContent = '';
  if (!list.length){ if (empty){ const d = document.createElement('div'); d.className = 'empty'; d.textContent = empty; el.append(d) } return }
  list.forEach(v => el.append(liveCard(v)));
}
function renderLive(){
  const L = liveList.filter(v => v.status === 'live').sort((a, b) => new Date(b.start) - new Date(a.start));
  const U = liveList.filter(v => v.status === 'upcoming').sort((a, b) => new Date(a.start) - new Date(b.start));
  const wait = liveStamp ? null : (liveMsg ? '' : '讀取中…');
  fillLive($('#liveGrid'), L, wait ?? '目前沒有直播');
  fillLive($('#upGrid'), U, wait ?? '目前沒有預約的直播');
  $('#liveMsg').textContent = liveMsg;
}

/* ---- 其他控制 ---- */
$('#btnHide').onclick = () => { hideWatched = !hideWatched; LS.set('hs_hide', hideWatched); render() };
$('#q').oninput = render;
$('#chSel').onchange = e => { chFilter = e.target.value; LS.set('hs_ch', chFilter); render() };
$('#sortSel').onchange = e => { order = e.target.value; LS.set('hs_order', order); render() };
$('#prev').onclick = () => step(-1);
$('#next').onclick = () => step(1);
$('#rate').onchange = () => { try { player && player.setPlaybackRate(+$('#rate').value) } catch {} };
document.querySelectorAll('.tab').forEach(b => b.onclick = () => {
  page = b.dataset.p; LS.set('hs_page', page); applyBody(); syncTabs();
  if (page === 'now' && Date.now() - liveStamp > 30000) fetchLive();
});
const setToday = () => { $('#today').textContent = '今天 ' + new Date().toLocaleDateString('zh-TW', { timeZone: TZ, year: 'numeric', month: 'long', day: 'numeric', weekday: 'long' }) };
setToday(); setInterval(setToday, 60000);

(async () => {
  await IDB.open();
  (await IDB.keys()).forEach(k => hasSubs.add(k));
  syncTabs(); route(); fetchLive(); loadStreams();
})();
</script>
</body>
</html>
