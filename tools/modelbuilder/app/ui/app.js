{
const $ = s => document.querySelector(s);
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const api = () => window.pywebview.api;
const S = {status:null, sliders:[], models:[], folder:'', spec:null, images:{}, view:'preview', big:'', sel:new Set(),
           tab:'Describe', busy:false, markSel:-1, filter:''};

const TABS = ['Describe', 'Face', 'Body', 'Skin and eyes', 'Hair', 'Marks', 'Outfit'];
const FACE_GROUPS = ['Face shape', 'Eyes and brows', 'Nose', 'Mouth and lips', 'Cheeks, jaw and chin'];
const BODY_GROUPS = ['Shoulders and neck', 'Bust', 'Waist and hips', 'Legs'];
const SKIN = [['Very fair','#f3d3c3'],['Fair','#e9bfa7'],['Light','#d9a789'],['Medium','#c08a68'],['Olive','#a9774f'],['Tan','#8d5d3d'],['Deep','#5e3b26'],['Very deep','#3d2518']];
const EYES = [['Green','#5b8a6a'],['Hazel','#8a6d3b'],['Brown','#5a3a22'],['Dark brown','#2e1d12'],['Blue','#4f7bb0'],['Grey','#7d8a94']];
const HAIR = [['Platinum',0.08,0.02,'#e6dcc4'],['Blonde',0.16,0.05,'#d4b886'],['Honey blonde',0.3,0.25,'#b98d52'],['Light brown',0.55,0.15,'#8a6a4a'],['Brown',0.75,0.12,'#5b3d26'],['Dark brown',0.88,0.1,'#3a2618'],['Black',0.98,0.05,'#16110e'],['Auburn',0.6,0.9,'#8c3f1f'],['Red',0.45,1.0,'#b5532a']];

// linear colour (Blender) <-> hex (screen)
const toS = l => l <= 0.0031308 ? 12.92 * l : 1.055 * Math.pow(l, 1 / 2.4) - 0.055;
const toL = s => s <= 0.04045 ? s / 12.92 : Math.pow((s + 0.055) / 1.055, 2.4);
const hex = rgb => '#' + rgb.map(c => Math.round(Math.max(0, Math.min(1, toS(c))) * 255).toString(16).padStart(2, '0')).join('');
const lin = h => [1, 3, 5].map(i => +toL(parseInt(h.slice(i, i + 2), 16) / 255).toFixed(4));

function toast(msg, bad) {
  const t = $('#toast'); t.textContent = msg; t.className = 'show' + (bad ? ' bad' : '');
  clearTimeout(toast.t); toast.t = setTimeout(() => t.className = '', bad ? 7000 : 3200);
}

// ---------- start ----------
window.addEventListener('pywebviewready', async () => {
  S.status = await api().status();
  S.sliders = await api().sliders();
  $('#ver').textContent = 'Version ' + S.status.version;
  await refreshModels();
  if (S.status.settings.last_model && S.models.some(m => m.folder === S.status.settings.last_model)) openModel(S.status.settings.last_model);
  if (!S.status.blender) blenderPrompt();
  api().check_update().then(u => { if (u && u.newer) updatePrompt(u); });
});

async function refreshModels() {
  S.models = await api().list_models();
  $('#models').innerHTML = S.models.length ? S.models.map(m => `
    <button class="m ${m.folder === S.folder ? 'on' : ''}" data-f="${esc(m.folder)}">
      ${m.thumb ? `<img src="${m.thumb}" alt="">` : '<span class="ph"></span>'}
      <span><b>${esc(m.name)}</b><small>${m.renders ? m.renders + ' photos' : m.thumb ? 'preview only' : 'not built yet'}${m.finished ? ' · ' + m.finished + ' finished' : ''}</small></span>
    </button>`).join('') : '<p class="muted small" style="padding:6px">No models yet.</p>';
}
$('#models').addEventListener('click', e => { const b = e.target.closest('.m'); if (b) openModel(b.dataset.f); });

async function openModel(folder) {
  const r = await api().load_model(folder);
  S.folder = folder; S.spec = r.spec; S.images = r.images; S.sel.clear(); S.markSel = -1; S.notes = null;
  S.view = S.images.renders.length ? 'renders' : 'preview';
  $('#empty').hidden = true; $('#work').hidden = false;
  $('#name').value = S.spec.display_name;
  renderTabs(); renderPanel(); renderStrip(); refreshModels();
}

// ---------- saving ----------
let saveT;
function changed() {
  $('#saved').textContent = 'Saving…';
  clearTimeout(saveT);
  saveT = setTimeout(async () => { await api().save_spec(S.spec); $('#saved').textContent = 'Saved'; }, 700);
}
$('#name').addEventListener('change', e => { S.spec.display_name = e.target.value.trim() || S.spec.display_name; changed(); refreshModels(); });
$('#undoBtn').addEventListener('click', async () => {
  const r = await api().undo(S.folder);
  if (!r.ok) return toast(r.message);
  S.spec = r.spec; renderPanel(); toast('Went back to the previous version.');
});

// ---------- editor ----------
function renderTabs() {
  $('#tabs').innerHTML = TABS.map(t => `<button class="tab" role="tab" aria-selected="${t === S.tab}" data-t="${t}">${t}</button>`).join('');
}
$('#tabs').addEventListener('click', e => { const b = e.target.closest('.tab'); if (!b) return; S.tab = b.dataset.t; renderTabs(); renderPanel(); });

function sliderRows(list) {
  const v = S.spec.sliders || {};
  return list.map(s => {
    const val = v[s.id] || 0;
    return `<div class="row ${val ? 'changed' : ''}"><label for="s-${esc(s.id)}" title="${esc(s.label)}">${esc(s.label)}</label>
      <input type="range" id="s-${esc(s.id)}" data-s="${esc(s.id)}" min="${s.min}" max="1" step="0.05" value="${val}">
      <output>${val > 0 ? '+' : ''}${Math.round(val * 100)}</output></div>`;
  }).join('');
}
function groups(names, open) {
  return names.map((g, i) => `<details class="group" ${open ? 'open' : ''}><summary>${esc(g)}</summary>${sliderRows(S.sliders.filter(s => s.group === g))}</details>`).join('');
}
function num(label, path, min, max, step, unit, hint) {
  const val = get(path);
  return `<div class="row"><label>${label}</label><input type="range" data-p="${path}" min="${min}" max="${max}" step="${step}" value="${val}"><output>${fmt(val, unit)}</output></div>${hint ? `<p class="hint">${hint}</p>` : ''}`;
}
const fmt = (v, u) => u === '±' ? (v > 0 ? '+' : '') + Math.round(v * 100) : u === 'n' ? (+v).toFixed(1) + ' cm' : u === 'wave' ? Math.round(v / 0.012 * 100) + '%' : u === 'cm' ? Math.round(v * 100) + ' cm' : u === '%' ? Math.round(v * 100) + '%' : u === '°' ? Math.round(v) + '°' : (+v).toFixed(2);
function get(path) { return path.split('.').reduce((o, k) => o == null ? undefined : o[k], S.spec); }
function set(path, val) { const ks = path.split('.'); let o = S.spec; ks.slice(0, -1).forEach(k => o = o[k] ??= {}); o[ks.at(-1)] = val; }
function swatches(list, path, isHair) {
  return `<div class="swatches">${list.map(([n, a, b, sw]) => {
    const on = isHair ? Math.abs(get('hair.color_melanin') - a) < .02 && Math.abs(get('hair.redness') - b) < .02 : hex(get(path)) === a;
    const col = isHair ? sw : a;
    return `<button class="sw ${on ? 'on' : ''}" title="${n}" aria-label="${n}" style="background:${col}" data-sw="${path}" data-a="${a}" data-b="${b ?? ''}"></button>`;
  }).join('')}</div>`;
}

function renderPanel() {
  const p = $('#panel'), t = S.tab;
  if (t === 'Describe') {
    p.innerHTML = `<p class="hint">Describe her in your own words. The app sets her height, build, bust, hair, eyes, skin, outfit and shoes from it. Free, and nothing leaves this computer.</p>
      <textarea id="desc" rows="5" placeholder="e.g. 5'10&quot; blonde with darker roots, blue eyes, 150 lbs, C cup, long straight hair, side part, navy dress, in heels">${esc(get('description') || '')}</textarea>
      <div class="inline"><button class="primary" data-act="describe">Apply description</button><span class="muted small">Then press Quick preview.</span></div>
      <div id="understood">${S.notes ? `<p class="hint">Understood:</p><ul class="notes">${S.notes.map(n => `<li>${esc(n)}</li>`).join('')}</ul>` : ''}</div>
      <p class="hint">Fine-tune anything afterwards in the other tabs. Her face is unique to her: shape it in the Face tab.</p>`;
  } else if (t === 'Face') {
    p.innerHTML = `<p class="hint">Every model starts from a natural face. Move any slider to make her your own, then press Quick preview.</p>${groups(FACE_GROUPS, true)}
      <input class="search" id="find" placeholder="Find any other shape (e.g. ear, temple)…" value="${esc(S.filter)}">
      <div id="more"></div>`;
    renderMore();
  } else if (t === 'Body') {
    p.innerHTML = num('Height', 'body.height_m', 1.45, 1.95, 0.01, 'cm') + num('Weight', 'body.weight', -1, 1, 0.05, '±', 'Middle is average for her height.')
      + num('Muscle tone', 'body.muscle', -1, 1, 0.05, '±') + num('Bust size (cup)', 'body.cup', -1, 1, 0.05, '±', 'About: A -20, B +10, C +35, D +60.')
      + num('Bust firmness', 'body.firmness', -1, 1, 0.05, '±')
      + num('Arms lowered', 'body.arms_down_deg', 0, 50, 1, '°', 'How far her arms come down from the default pose.')
      + num('Legs together', 'body.legs_in_deg', 0, 8, 0.5, '°') + groups(BODY_GROUPS, true)
      + `<details class="group"><summary>Heritage (face and body traits)</summary><p class="hint">Mix of typical traits. They are balanced automatically.</p>
        ${num('European', 'body.ethnicity.caucasian', 0, 1, 0.05, '%')}${num('African', 'body.ethnicity.african', 0, 1, 0.05, '%')}${num('East Asian', 'body.ethnicity.asian', 0, 1, 0.05, '%')}</details>`;
  } else if (t === 'Skin and eyes') {
    p.innerHTML = `<div class="field"><span>Skin tone</span>${swatches(SKIN, 'skin.tone_rgb')}<div class="inline"><input type="color" data-c="skin.tone_rgb" value="${hex(get('skin.tone_rgb'))}"><span class="muted small">or pick any colour</span></div></div>
      ${num('Blush', 'skin.blush', 0, 1, 0.05, '%')}${num('Pores and texture', 'skin.pore_strength', 0, 0.8, 0.05, '%')}${num('Freckles', 'freckles.amount', 0, 1, 0.05, '%')}
      <div class="field"><span>Lip colour</span><input type="color" data-c="lips.rgb" value="${hex(get('lips.rgb'))}"></div>
      <div class="field"><span>Eye colour</span>${swatches(EYES, 'eyes.iris_rgb')}<div class="inline"><input type="color" data-c="eyes.iris_rgb" value="${hex(get('eyes.iris_rgb'))}"></div></div>`;
  } else if (t === 'Hair') {
    if (get('hair.root_melanin') == null) set('hair.root_melanin', get('hair.color_melanin'));
    p.innerHTML = `<div class="field"><span>Hair colour</span>${swatches(HAIR, 'hair', true)}</div>
      ${num('Darkness', 'hair.color_melanin', 0, 1, 0.01, '%')}${num('Redness', 'hair.redness', 0, 1, 0.01, '%')}
      ${num('Root darkness', 'hair.root_melanin', 0, 1, 0.01, '%')}
      ${num('Length', 'hair.length_m', 0.08, 0.6, 0.01, 'cm')}${num('Waves', 'hair.wave', 0, 0.012, 0.001, 'wave')}
      <div class="field"><span>Parting</span><select data-sel="hair.part">${['center', 'left', 'right'].map(o => `<option ${get('hair.part') === o ? 'selected' : ''} value="${o}">${o === 'center' ? 'Middle' : 'Her ' + o}</option>`).join('')}</select></div>
      ${num('Brow darkness', 'brows.melanin', 0.2, 1, 0.01, '%')}`;
  } else if (t === 'Outfit') {
    const dress = get('outfit.style') === 'dress';
    p.innerHTML = `<div class="field"><span>Outfit</span><select data-sel="outfit.style"><option value="dress" ${dress ? 'selected' : ''}>Fitted midi dress</option><option value="tee-jeans" ${dress ? '' : 'selected'}>T-shirt and jeans</option></select></div>
      <div class="field"><span>${dress ? 'Dress' : 'T-shirt'} colour</span><input type="color" data-c="outfit.color_rgb" value="${hex(get('outfit.color_rgb'))}"></div>
      ${dress ? '' : `<div class="field"><span>Jeans colour</span><input type="color" data-c="outfit.bottom_rgb" value="${hex(get('outfit.bottom_rgb') || [0.10, 0.15, 0.25])}"></div>`}
      ${num('Heel height', 'shoes.heel_cm', 0, 11, 0.5, 'n', '0 = barefoot / flat. 7 to 10 cm = stilettos.')}
      <div class="field"><span>Shoe colour</span><input type="color" data-c="shoes.rgb" value="${hex(get('shoes.rgb') || [0.03, 0.025, 0.025])}"></div>
      <p class="hint">A simple base outfit for the portfolio. Real outfits come from the photo finish and her daily posts.</p>`;
  } else if (t === 'Marks') renderMarks();
}

function renderMore() {
  const f = S.filter.trim().toLowerCase(), box = $('#more'); if (!box) return;
  if (!f) { box.innerHTML = ''; return; }
  const hits = S.sliders.filter(s => !FACE_GROUPS.includes(s.group) && !BODY_GROUPS.includes(s.group) && (s.label + ' ' + s.group).toLowerCase().includes(f)).slice(0, 40);
  box.innerHTML = hits.length ? sliderRows(hits) : '<p class="hint">Nothing found.</p>';
}

$('#panel').addEventListener('input', e => {
  const el = e.target;
  if (el.id === 'find') { S.filter = el.value; return renderMore(); }
  if (el.dataset.s) {
    const v = +el.value; S.spec.sliders ??= {};
    if (v) S.spec.sliders[el.dataset.s] = v; else delete S.spec.sliders[el.dataset.s];
    el.nextElementSibling.textContent = (v > 0 ? '+' : '') + Math.round(v * 100);
    el.parentElement.classList.toggle('changed', !!v);
  } else if (el.dataset.p) {
    set(el.dataset.p, +el.value);
    const u = el.min === '-1' ? '±' : el.dataset.p === 'shoes.heel_cm' ? 'n' : el.dataset.p === 'hair.wave' ? 'wave' : el.dataset.p.endsWith('height_m') || el.dataset.p.endsWith('length_m') ? 'cm' : el.dataset.p.endsWith('deg') ? '°' : el.max <= 1 && el.step >= 0.01 ? '%' : '';
    el.nextElementSibling.textContent = fmt(+el.value, u);
  } else if (el.dataset.c) set(el.dataset.c, lin(el.value));
  else if (el.dataset.sel) { set(el.dataset.sel, el.value); if (el.dataset.sel === 'outfit.style') { changed(); return renderPanel(); } }
  else if (el.dataset.m) { const [i, k] = el.dataset.m.split(':'); S.spec.marks[+i][k] = el.type === 'number' ? +el.value : el.value; drawDots(); }
  else return;
  changed();
});
$('#panel').addEventListener('click', e => {
  const sw = e.target.closest('.sw'); if (sw) {
    if (sw.dataset.sw === 'hair') { set('hair.color_melanin', +sw.dataset.a); set('hair.redness', +sw.dataset.b); }
    else set(sw.dataset.sw, lin(sw.dataset.a));
    changed(); renderPanel(); return;
  }
  const act = e.target.closest('[data-act]'); if (!act) return;
  const i = +act.dataset.i;
  if (act.dataset.act === 'del') { S.spec.marks.splice(i, 1); S.markSel = -1; changed(); renderMarks(); }
  if (act.dataset.act === 'facemap') build('facemap');
  if (act.dataset.act === 'describe') describeHer();
});

async function describeHer() {
  const text = ($('#desc').value || '').trim(); if (!text) return;
  const r = await api().describe(S.spec, text);
  S.spec = r.spec; S.notes = r.notes.length ? r.notes : ['Nothing I recognised yet. Try height, weight, hair, eyes, cup size, outfit or heels.'];
  changed(); renderPanel();
  toast(r.notes.length ? `Set ${r.notes.length} things from your description.` : 'Nothing recognised.', !r.notes.length);
}

// ---------- marks ----------
function renderMarks() {
  const fm = S.images.facemap, marks = S.spec.marks || [];
  $('#panel').innerHTML = `<p class="hint">Identity marks stay in exactly the same spot in every photo. ${fm ? 'Click on her face to add one.' : 'Make a face map first, then click on it to place marks.'}</p>
    ${fm ? `<div class="face" id="face"><img src="${fm.url}" alt="Her face, straight on"><div id="dots"></div></div>
      <div class="inline" style="margin:8px 0"><button class="ghost small" data-act="facemap">Refresh face map</button><span class="muted small">Left of the picture is her right side.</span></div>`
         : `<button class="primary" data-act="facemap">Make face map (about 30 seconds)</button>`}
    ${marks.map((m, i) => `<div class="mark" ${i === S.markSel ? 'style="border-color:var(--acc)"' : ''}>
      <div class="inline" style="justify-content:space-between;margin-bottom:6px"><input data-m="${i}:name" value="${esc(m.name)}" style="flex:1" aria-label="Mark name"><button class="ghost small danger" data-act="del" data-i="${i}">Remove</button></div>
      <div class="grid">
        <label>Kind<select data-m="${i}:kind">${['mole', 'beauty mark', 'freckle', 'scar'].map(k => `<option ${m.kind === k ? 'selected' : ''}>${k}</option>`).join('')}</select></label>
        <label>Her side<select data-m="${i}:side"><option ${m.side === 'right' ? 'selected' : ''} value="right">right</option><option ${m.side === 'left' ? 'selected' : ''} value="left">left</option></select></label>
        <label>Out (mm)<input type="number" step="0.5" data-m="${i}:out_mm" value="${m.out_mm}"></label>
        <label>Up (mm)<input type="number" step="0.5" data-m="${i}:up_mm" value="${m.up_mm}"></label>
        <label>Size (mm)<input type="number" step="0.1" min="0.4" max="5" data-m="${i}:radius_mm" value="${m.radius_mm}"></label>
      </div></div>`).join('')}`;
  drawDots();
  const face = $('#face');
  if (face) face.addEventListener('click', e => {
    const r = face.getBoundingClientRect(), fx = (e.clientX - r.left) / r.width, fy = (e.clientY - r.top) / r.height;
    const W = fm.info.width_mm, c = fm.info.centre_up_mm;
    const out = Math.abs(fx - 0.5) * W, up = c + (0.5 - fy) * W;
    S.spec.marks ??= [];
    const side = fx < 0.5 ? 'right' : 'left';
    S.spec.marks.push({name: `mole ${S.spec.marks.length + 1} (her ${side})`, kind: 'mole', side, out_mm: +out.toFixed(1), up_mm: +up.toFixed(1), radius_mm: 1.2});
    S.markSel = S.spec.marks.length - 1; changed(); renderMarks();
    toast('Mark added. It shows on her renders after the next preview.');
  });
}
function drawDots() {
  const fm = S.images.facemap, box = $('#dots'); if (!fm || !box) return;
  const W = fm.info.width_mm, c = fm.info.centre_up_mm;
  box.innerHTML = (S.spec.marks || []).map((m, i) => {
    const fx = 0.5 + (m.side === 'right' ? -1 : 1) * m.out_mm / W, fy = 0.5 - (m.up_mm - c) / W;
    return `<span class="dot ${i === S.markSel ? 'sel' : ''}" style="left:${fx * 100}%;top:${fy * 100}%" title="${esc(m.name)}"></span>`;
  }).join('');
}

// ---------- viewer ----------
const VIEWS = [['preview', 'Preview'], ['renders', 'Portfolio'], ['finished', 'Photo finished']];
function renderStrip() {
  $('#seg').innerHTML = VIEWS.map(([k, n]) => `<button aria-pressed="${S.view === k}" data-v="${k}">${n} (${(S.images[k] || []).length})</button>`).join('');
  const list = S.images[S.view] || [];
  $('#strip').innerHTML = list.map(im => `<button class="th ${im.url === S.big ? 'on' : ''} ${S.sel.has(im.name) ? 'sel' : ''}" data-n="${esc(im.name)}" title="${esc(im.name)}">
      <img src="${im.url}" alt="${esc(im.name)}"><span class="cap">${esc(im.name)}</span>${S.view === 'renders' ? '<span class="tick">✓</span>' : ''}</button>`).join('');
  $('#stripInfo').textContent = S.view === 'renders' && list.length ? (S.sel.size ? `${S.sel.size} picked for photo finish` : 'Tick pictures to photo-finish only those') : '';
  if (!list.some(i => i.url === S.big)) S.big = (list.find(i => i.name === 'head-turn+0') || list[0])?.url || '';
  showBig();
  $('#costInfo')?.remove();
}
function showBig() { $('#big').src = S.big; $('#stageEmpty').hidden = !!S.big; }
$('#seg').addEventListener('click', e => { const b = e.target.closest('[data-v]'); if (!b) return; S.view = b.dataset.v; S.big = ''; renderStrip(); });
$('#strip').addEventListener('click', e => {
  const b = e.target.closest('.th'); if (!b) return;
  if (e.target.closest('.tick')) { S.sel.has(b.dataset.n) ? S.sel.delete(b.dataset.n) : S.sel.add(b.dataset.n); return renderStrip(); }
  S.big = (S.images[S.view] || []).find(i => i.name === b.dataset.n)?.url || ''; renderStrip();
});
document.addEventListener('keydown', e => {
  if (e.target.matches('input,select,textarea') || !S.spec) return;
  const list = S.images[S.view] || [], i = list.findIndex(x => x.url === S.big);
  if (e.key === 'ArrowRight' && i < list.length - 1) { S.big = list[i + 1].url; renderStrip(); }
  if (e.key === 'ArrowLeft' && i > 0) { S.big = list[i - 1].url; renderStrip(); }
});

// ---------- building ----------
async function build(mode) {
  clearTimeout(saveT);
  const r = await api().build(S.spec, mode, '');
  if (!r.ok) { if (r.need_blender) return blenderPrompt(); return toast(r.message, true); }
  busy(true, mode === 'portfolio' ? 'Building her portfolio…' : mode === 'facemap' ? 'Making her face map…' : 'Making a quick preview…');
  if (mode !== 'facemap') { S.view = mode === 'portfolio' ? 'renders' : 'preview'; S.images[S.view] = []; S.big = ''; renderStrip(); }
}
$('#previewBtn').addEventListener('click', () => build('preview'));
$('#portfolioBtn').addEventListener('click', () => dialog(`<h2>Build her 42-photo portfolio?</h2>
  <p>The laptop renders 42 angles: head turns, high and low, back, window light, close-ups, half body and a full-body turnaround. It's free and runs on your graphics card.</p>
  <p class="muted">You can keep using the laptop. Leave it plugged in. It replaces the last portfolio of this model.</p>
  <div class="dlg-actions"><button value="no" class="ghost">Not now</button><button value="yes" class="primary">Build portfolio</button></div>`, v => v === 'yes' && build('portfolio')));
$('#cancelBtn').addEventListener('click', () => api().cancel());
$('#folderBtn').addEventListener('click', () => api().open_folder(S.folder));
$('#openRoot').addEventListener('click', () => api().open_folder(''));

function busy(on, text) {
  S.busy = on; $('#busy').hidden = !on;
  ['#previewBtn', '#portfolioBtn', '#finishBtn', '#undoBtn'].forEach(s => $(s).disabled = on);
  if (on) { $('#busyText').textContent = text; $('#barFill').style.width = '3%'; $('#busyCount').textContent = ''; }
}

window.mb = {
  on(event, d) {
    if (event === 'stage') $('#busyText').textContent = d.text;
    if (event === 'progress') { $('#busyCount').textContent = `0 of ${d.total}`; }
    if (event === 'shot') {
      $('#barFill').style.width = Math.max(3, d.done / d.total * 100) + '%';
      const eta = d.eta > 90 ? ` · about ${Math.round(d.eta / 60)} min left` : d.eta > 0 ? ` · about ${d.eta} s left` : '';
      $('#busyCount').textContent = `${d.done} of ${d.total}${eta}`;
      if (d.name !== 'facemap') {
        const view = d.mode === 'finish' ? 'finished' : d.mode === 'portfolio' ? 'renders' : 'preview';
        S.images[view] = (S.images[view] || []).filter(x => x.name !== d.name).concat([{name: d.name, url: d.url, path: d.path}]);
        if (S.view === view) { S.big = d.url; renderStrip(); }
      }
    }
    if (event === 'error') toast(d.text, true);
    if (event === 'finished') {
      busy(false);
      S.images = d.images;
      if (!d.ok && !d.cancelled) toast('Something went wrong. ' + (d.message || '').split('\n').pop(), true);
      else if (d.cancelled) toast('Stopped.');
      else toast(d.mode === 'facemap' ? 'Face map ready: click on her face to place marks.' : d.mode === 'finish' ? `Photo finish done. Spent $${(d.spent || 0).toFixed(2)}.` : 'Done.');
      if (d.mode === 'facemap' && S.tab === 'Marks') renderMarks();
      renderStrip(); refreshModels();
    }
  }
};

// ---------- photo finish (paid) ----------
$('#finishBtn').addEventListener('click', async () => {
  const renders = S.images.renders || [];
  const pool = renders.length ? renders : (S.images.preview || []);
  if (!pool.length) return toast('Build a preview or her portfolio first.');
  const names = S.sel.size ? [...S.sel] : pool.map(i => i.name);
  if (!S.status.has_key) return settings('Add your Google AI Studio key to use the photo finish.');
  const q = await api().finish_quote(S.folder, names);
  dialog(`<h2>Photo finish ${q.count} picture${q.count > 1 ? 's' : ''}?</h2>
    <p>Google's image model turns each Blender render into a real-looking photo while keeping her face, marks, pose and angle.</p>
    <div class="money">Up to <b>$${q.cap.toFixed(2)}</b><div class="muted small">${q.count} × $${q.price.toFixed(4)} with ${esc(q.model)}. This is a hard cap: it stops before spending more.</div></div>
    <p class="muted small">${S.sel.size ? 'Only the pictures you ticked.' : 'Tip: tick a few pictures in the Portfolio strip to finish only those.'}</p>
    <div class="dlg-actions"><button value="no" class="ghost">Cancel</button><button value="yes" class="primary">Spend up to $${q.cap.toFixed(2)}</button></div>`,
    async v => {
      if (v !== 'yes') return;
      const r = await api().finish(S.folder, names, q.cap);
      if (!r.ok) return r.need_key ? settings(r.message) : toast(r.message, true);
      busy(true, 'Photo finish…'); S.view = 'finished'; renderStrip();
    });
});

// ---------- dialogs ----------
function dialog(html, done) {
  const d = $('#dlg'); $('#dlgForm').innerHTML = html;
  d.onclose = () => done && done(d.returnValue);
  d.returnValue = ''; d.showModal();
}
async function settings(note) {
  S.status = await api().status();
  const st = S.status.settings;
  dialog(`<h2>Settings</h2>${note ? `<p style="color:var(--acc)">${esc(note)}</p>` : ''}
    <div class="field"><span>Portfolios folder</span><div class="inline"><input type="text" id="setRoot" value="${esc(st.portfolios)}" style="flex:1"><button type="button" class="ghost small" id="pick">Browse…</button></div></div>
    <div class="field"><span>Blender</span><div class="inline"><span class="${S.status.blender ? '' : 'danger'}">${S.status.blender ? 'Ready: ' + esc(S.status.blender) : 'Not installed'}</span>${S.status.blender ? '' : '<button type="button" class="primary small" id="instB">Install Blender (free)</button>'}</div></div>
    <label class="check"><input type="checkbox" id="setGpu" ${st.use_gpu ? 'checked' : ''}> Use the graphics card (much faster)</label>
    <div class="field"><span>Google AI Studio key (for the photo finish only)</span><input type="password" id="setKey" placeholder="${S.status.has_key ? 'Saved. Paste a new one to replace it' : 'Paste your key here'}"></div>
    <p class="hint">Stored encrypted on this laptop for your Windows account only. Find it at aistudio.google.com → Get API key.</p>
    <div class="field"><span>Image model</span><input type="text" id="setModel" value="${esc(st.image_model)}"></div>
    <div class="inline" style="justify-content:space-between"><span class="muted small">Version ${esc(S.status.version)}</span><button type="button" class="ghost small" id="upd">Check for updates</button></div>
    <div class="dlg-actions"><button value="no" class="ghost">Cancel</button><button value="save" class="primary">Save</button></div>`,
    async v => {
      if (v !== 'save') return;
      const key = $('#setKey').value;
      S.status = await api().save_settings({portfolios: $('#setRoot').value, use_gpu: $('#setGpu').checked, image_model: $('#setModel').value.trim() || 'gemini-nano-banana-2.1', gemini_key: key ? key : null});
      toast('Settings saved.'); refreshModels();
    });
  $('#pick').onclick = async () => { const f = await api().pick_folder(); if (f) $('#setRoot').value = f; };
  $('#instB')?.addEventListener('click', installBlender);
  $('#upd').onclick = async () => { const u = await api().check_update(); u.newer ? ($('#dlg').close(), updatePrompt(u)) : toast(u.ok ? 'You have the newest version.' : u.message); };
}
$('#settingsBtn').addEventListener('click', () => settings());
async function installBlender() {
  $('#dlg').open && $('#dlg').close();
  toast('Installing Blender. Click Yes if Windows asks. This takes a few minutes.');
  const r = await api().install_blender();
  S.status = await api().status();
  toast(r.message, !r.ok);
}
function blenderPrompt() {
  dialog(`<h2>One-time setup: Blender</h2><p>The Model Builder uses Blender, the free 3D program, behind the scenes. You never need to open it.</p>
    <div class="dlg-actions"><button value="no" class="ghost">Later</button><button value="yes" class="primary">Install Blender (free)</button></div>`, v => v === 'yes' && installBlender());
}
function updatePrompt(u) {
  dialog(`<h2>Update available</h2><p>Version ${esc(u.version)} is ready. The app closes, updates itself and opens again.</p>${u.notes ? `<p class="muted small">${esc(u.notes)}</p>` : ''}
    <div class="dlg-actions"><button value="no" class="ghost">Later</button><button value="yes" class="primary">Update now</button></div>`, v => v === 'yes' && api().install_update(u.url));
}

// ---------- new model ----------
function newModel() {
  dialog(`<h2>New model</h2><div class="field"><span>Her first name</span><input type="text" id="nm" autocomplete="off" placeholder="e.g. Sofia"></div>
    <p class="hint">A folder with this name is made in your Portfolios folder. Everything about her is saved there.</p>
    <div class="dlg-actions"><button value="no" class="ghost">Cancel</button><button value="yes" class="primary">Create</button></div>`,
    async v => {
      if (v !== 'yes') return;
      const n = ($('#nm').value || '').trim(); if (!n) return;
      const r = await api().create_model(n);
      if (!r.ok) return toast(r.message, true);
      await refreshModels(); openModel(r.folder);
    });
  setTimeout(() => $('#nm')?.focus(), 50);
}
$('#newBtn').addEventListener('click', newModel); $('#newBtn2').addEventListener('click', newModel);
}
