import {initRegionEditor} from './region-editor.js';
import {createSoftGather} from './pixel-motion.js';
import {initAppearance} from './appearance.js';
import {rememberReference, versionAsset, photoVersions, versionNumber, checkoutVersion, undoVersion, redoVersion, discardVersion, acceptResult, historyState} from './photo-history.js';

const $ = (id) => document.getElementById(id);
const icon = (name) => `<svg aria-hidden="true"><use href="#i-${name}"/></svg>`;
const escapeHtml = (s) => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const terminal = (job) => !job || ['complete', 'error', 'cancelled'].includes(job.status);
const imageUrl = (id) => `/api/assets/${encodeURIComponent(id)}/image`;
const originalUrl = (id) => `${imageUrl(id)}?download=true`;
const dimensions = (tab) => {
  if (tab.mode === 'edit' && tab.region) {
    const [left,top,right,bottom] = tab.region.box;
    const ratio = (right-left)/(bottom-top);
    const size = Math.max(Number(tab.quality),256*Math.max(ratio,1/ratio));
    return {width: Math.round((ratio>=1?size:size*ratio)/16)*16,
            height: Math.round((ratio<=1?size:size/ratio)/16)*16};
  }
  const size = Number(tab.quality), [rw, rh] = tab.ratio.split(':').map(Number);
  return {width: Math.max(256, Math.round((rw >= rh ? size : size * rw / rh) / 16) * 16),
          height: Math.max(256, Math.round((rh >= rw ? size : size * rh / rw) / 16) * 16)};
};
let workspace = {tabs: [], active: null}, status = null, assets = [], streams = new Map();
let comparing = false, saveTimer, toastTimer, renamingId, online = true;
const receivingResults = new Set();
const submittingJobs = new Set();
const canvasBusy = tab => !terminal(tab.job) || receivingResults.has(tab.id) || submittingJobs.has(tab.id);
let editingModelId = null;
let browsingFolder=null;
let folderBrowseTicket=0;
const current = () => workspace.tabs.find(t => t.id === workspace.active);
const catalog = () => status?.model_library || [];
const defaultModelId = mode => mode === 'edit' ? 'qwen' : 'moss';
const selectedModel = (tab = current()) => {
  if (!tab) return null;
  return catalog().find(m => m.id === (tab.models?.[tab.mode] || defaultModelId(tab.mode))) || null;
};
const assetModelName = a => a.model_name || (a.mode === 'edit' ? 'Qwen Image Edit' : 'MOSS Image SFT');
const assetModelLogo = a => a.model_logo || `/brand/models/${a.mode === 'edit' ? 'qwen' : 'moss'}.svg`;
const makeTab = () => ({id: crypto.randomUUID(), name: 'Untitled canvas', mode: 'generate', prompt: '',
  negative_prompt: '', ratio: '1:1', quality: '768', steps: 30, guidance: 3, seed: -1,
  models: {generate:'moss',edit:'qwen'}, preview: true, source: null, region: null, selected: null, job: null});
$('canvas-label').closest('.canvas-title').insertAdjacentHTML('afterend', '<div class="canvas-model" id="canvas-model"><img id="canvas-model-logo" alt=""><span id="canvas-model-name"></span></div>');
const softGather=createSoftGather({canvas:$('soft-gather'),stage:$('stage'),onChange:({active,paused,reduced})=>{
  const button=$('pause-gather');button.hidden=!active;
  button.disabled=!!reduced;button.title=reduced?'Reduced motion is enabled':paused?'Play pixel animation':'Pause pixel animation';button.setAttribute('aria-label',button.title);
  button.innerHTML=icon(paused?'play':'pause');
}});
initAppearance({onMotionChange:motion=>softGather.setOptions(motion)});

function showComposer(show){
  document.querySelector('.workspace').classList.toggle('show-controls',show);
  $('toggle-composer').setAttribute('aria-expanded',String(show));$('toggle-composer').textContent=show?'Canvas':'Controls';
}

async function api(path, options = {}) {
  const response = await fetch(path, {...options, headers: {...(options.body instanceof FormData ? {} : {'Content-Type': 'application/json'}), ...options.headers}});
  if (!response.ok) {
    let detail;
    try { detail = (await response.json()).detail; } catch { detail = `Request failed (${response.status})`; }
    if (Array.isArray(detail)) detail = detail.map(e => e.msg).join('. ');
    throw new Error(detail || 'Something went wrong. Please try again.');
  }
  return response.json();
}

function toast(message, error = false) {
  clearTimeout(toastTimer);
  $('toast').textContent = message;
  $('toast').classList.toggle('error', error);
  $('toast').hidden = false;
  toastTimer = setTimeout(() => $('toast').hidden = true, error ? 10000 : 4500);
}

function persist() {
  workspace.updated_at=Math.max(Date.now(),Number(workspace.updated_at||0)+1);
  localStorage.setItem('imaige-workspace', JSON.stringify(workspace));
  clearTimeout(saveTimer);
  saveTimer = setTimeout(() => api('/api/workspace', {method: 'PUT', body: JSON.stringify(workspace)})
    .catch(() => {}), 500);
}

function renderTabs() {
  const key = workspace.tabs.map(t => t.id).join(',');
  if ($('tabs').dataset.key !== key) {
    $('tabs').innerHTML = workspace.tabs.map(tab => `<div class="tab ${tab.id === workspace.active ? 'active' : ''}" data-tab="${tab.id}">
    <button class="tab-select" role="tab" aria-selected="${tab.id === workspace.active}" aria-controls="prompt" data-id="${tab.id}" title="${escapeHtml(tab.name)} · Double-click to rename">${icon(tab.mode === 'edit' ? 'edit' : 'spark')}<span>${escapeHtml(tab.name)}</span>${terminal(tab.job) ? '' : '<i class="job-dot"></i>'}</button>
    <button class="close-tab" data-close="${tab.id}" aria-label="Close ${escapeHtml(tab.name)}" title="Close canvas">${icon('close')}</button></div>`).join('');
    $('tabs').dataset.key = key;
  }
  // Preserve the actual buttons during progress updates and selection changes.
  // Replacing them on click interrupts double-clicks and keyboard focus.
  workspace.tabs.forEach((tab, index) => {
    const wrapper = $('tabs').children[index], button = wrapper.querySelector('.tab-select');
    wrapper.classList.toggle('active', tab.id === workspace.active);
    button.setAttribute('aria-selected', String(tab.id === workspace.active));
    button.title = `${tab.name} · Double-click to rename`;
    button.querySelector('span').textContent = tab.name;
    button.querySelector('use').setAttribute('href', `#i-${tab.mode === 'edit' ? 'edit' : 'spark'}`);
    wrapper.querySelector('.close-tab').setAttribute('aria-label', `Close ${tab.name}`);
    if (terminal(tab.job)) button.querySelector('.job-dot')?.remove();
    else if (!button.querySelector('.job-dot')) {
      const dot = document.createElement('i'); dot.className = 'job-dot'; button.append(dot);
    }
  });
  $('new-tab').disabled = workspace.tabs.length >= 30;
}

function newTab(asset) {
  if (workspace.tabs.length >= 30) return toast('You can keep up to 30 canvases open.');
  const tab = makeTab();
  if (asset) {
    tab.mode = 'edit'; tab.selected = asset.id; tab.source = asset;
    rememberReference(tab, asset);
    tab.name = 'Reimagine · ' + (asset.prompt || 'Image').slice(0, 20);
    tab.steps = 20; tab.guidance = 4;
    const model = catalog().find(m => m.id === asset.model_id && m.modes.includes('edit'));
    if (model) {tab.models.edit=model.id; tab.steps=model.steps; tab.guidance=model.guidance;}
  }
  workspace.tabs.push(tab); workspace.active = tab.id;
  comparing = false; persist(); render();
  if (asset) hydrateReferences(tab).then(() => {persist(); if(current()?.id===tab.id)renderHistory();});
}

async function hydrateReferences(tab) {
  const seen = new Set();
  for (const item of [...assets.filter(a=>a.tab_id===tab.id), versionAsset(tab,assets)].filter(Boolean)) {
    let asset=item;
    while(asset?.source_id&&!seen.has(asset.source_id)) {
      seen.add(asset.source_id);
      let parent=versionAsset(tab,assets,asset.source_id);
      if(!parent)try{parent=await api(`/api/assets/${encodeURIComponent(asset.source_id)}`);rememberReference(tab,parent);}catch{break;}
      asset=parent;
    }
  }
}

async function closeTab(id) {
  const tab = workspace.tabs.find(t => t.id === id);
  if (canvasBusy(tab)) {
    toast('Cancel this canvas’s generation before closing it.');
    return;
  }
  streams.get(id)?.close(); streams.delete(id);
  const index = workspace.tabs.indexOf(tab);
  workspace.tabs.splice(index, 1);
  if (!workspace.tabs.length) workspace.tabs.push(makeTab());
  if (workspace.active === id) workspace.active = workspace.tabs[Math.max(0, index - 1)].id;
  comparing = false; persist(); render();
}

function syncControls() {
  const t = current(); if (!t) return;
  t.prompt = $('prompt').value; t.negative_prompt = $('negative').value;
  t.quality = $('quality').value; t.steps = Number($('steps').value);
  t.guidance = Number($('guidance').value); t.seed = Number($('seed').value);
  t.preview = $('live-preview').checked;
  $('prompt-count').textContent = `${t.prompt.length} / 12000`;
  $('steps-output').value = t.steps;
  $('guidance-output').value = t.guidance.toFixed(1);
  const d = dimensions(t); $('dimensions-label').textContent = `${d.width} × ${d.height}`;
  renderReferenceInfo(t);
  renderRegion(t);
  persist(); renderRunState();
}

function renderReferenceInfo(t) {
  if (!t.source) return;
  const d = dimensions(t);
  $('source-size').textContent = `V${versionNumber(t,assets,t.source.id)} · ${t.source.width} × ${t.source.height} · current image`;
  $('source-working-size').textContent = t.source.working_width
    ? t.region ? `Crop edit · final ${t.source.width} × ${t.source.height}` : `Working copy ${t.source.working_width} × ${t.source.working_height} · output ${d.width} × ${d.height}`
    : `Output ${d.width} × ${d.height}`;
  $('download-original').href = originalUrl(t.source.id);
}

function renderRunState() {
  const t = current(); if (!t) return;
  const busy = canvasBusy(t), model = selectedModel(t), ready = model?.ready;
  const runtimeReady = model?.family === 'flux3' ? model.runtime_ready : status?.runtime_ready;
  $('run-button').disabled = busy || !ready || !runtimeReady || !online || !t.prompt.trim() || (t.mode === 'edit' && !t.source);
  $('run-button').querySelector('span').textContent = busy ? (t.job?.status === 'queued' ? 'In the creative queue' : 'Bringing it to life…') : (t.mode === 'edit' ? 'Reimagine image' : 'Create image');
  $('cancel-button').hidden = terminal(t.job);
  $('readiness-note').textContent = !online ? 'Studio offline. Reconnecting…' : !status ? 'Checking local model files…' : !model ? 'Choose a model from your library.' : !ready ? 'Download incomplete · see Models' : !runtimeReady ? 'Runtime setup needed · see Models' : t.mode === 'edit' && !t.source ? 'Choose an image to edit first.' : '';
  $('choose-model').disabled = busy;
  $('generate-mode').disabled = busy; $('edit-mode').disabled = busy;
  $('upload-zone').disabled = busy; $('replace-source').disabled = busy;
  $('select-region').disabled = busy; $('clear-region').disabled = busy;
}

function renderRegion(t) {
  const enabled=t.mode==='edit'&&!!t.source;
  $('local-edit-section').hidden=!enabled;
  $('region-summary').hidden=!t.region;
  $('select-region-label').textContent=t.region?'Adjust crop & mask':'Select crop & paint mask';
  $('local-edit-status').textContent=t.region?'Local edit':'Whole image';
  $('ratio-label').textContent=t.region&&t.mode==='edit'?'CROP MODEL SIZE':'CANVAS RATIO';
  document.querySelectorAll('[data-ratio]').forEach(b=>b.disabled=!!t.region&&t.mode==='edit');
  if(t.region){
    const [l,top,r,bottom]=t.region.box;
    $('region-thumb').src=imageUrl(t.region.id);
    $('region-size').textContent=`${r-l} × ${bottom-top} crop`;
    $('region-note').textContent=`Saved at ${t.source.width} × ${t.source.height} · ${t.region.feather}px edge softness`;
  }
}

function render() {
  const t = current(); if (!t) return;
  renderTabs();
  const edit = t.mode === 'edit';
  $('generate-mode').classList.toggle('selected', !edit);
  $('edit-mode').classList.toggle('selected', edit);
  const model=selectedModel(t);
  $('model-avatar').src=model?.logo || `/brand/models/${defaultModelId(t.mode)}.svg`;
  $('model-name').textContent=model?.name || 'Choose a model';
  $('model-description').textContent=model?.description || 'Load one from your drive';
  $('model-tag').textContent=model?.tag || '';
  $('choose-model').title=`Change model · ${model?.name || 'none selected'}`;
  const flux=model?.family==='flux3';
  $('guidance').closest('.advanced-option').hidden=flux;
  $('negative').closest('.advanced-option').hidden=flux;
  $('prompt-label').textContent = edit ? 'WHAT WOULD YOU CHANGE?' : 'THE BIG IDEA';
  $('prompt').placeholder = edit ? 'Turn the sky into a soft sunset. Keep the subject and composition, add warm cinematic light…' : 'A tiny glass greenhouse floating above the clouds, filled with wildflowers, warm peach sunlight, dreamy 3D illustration…';
  $('prompt').value = t.prompt; $('negative').value = t.negative_prompt || '';
  $('quality').value = t.quality; $('steps').value = t.steps; $('guidance').value = t.guidance;
  $('seed').value = t.seed; $('live-preview').checked = t.preview;
  $('steps-output').value = t.steps; $('guidance-output').value = Number(t.guidance).toFixed(1);
  $('prompt-count').textContent = `${t.prompt.length} / 12000`;
  const d = dimensions(t); $('dimensions-label').textContent = `${d.width} × ${d.height}`;
  document.querySelectorAll('[data-ratio]').forEach(b => b.classList.toggle('selected', b.dataset.ratio === t.ratio));
  $('source-section').hidden = !edit; $('inspiration').hidden = edit;
  $('source-card').hidden = !t.source; $('upload-zone').hidden = !!t.source;
  if (t.source) {
    $('source-thumb').src = imageUrl(t.source.id);
    renderReferenceInfo(t);
  }
  renderRegion(t); renderRunState(); renderCanvas(); renderHistory();
}

function renderCanvas() {
  const t = current(); if (!t) return;
  const busy = !terminal(t.job)||receivingResults.has(t.id), asset = versionAsset(t,assets);
  const shownModel=busy?t.job:asset?.kind==='output'?asset:selectedModel(t);
  const shownName=shownModel?.model_name || shownModel?.name || (shownModel?.mode?assetModelName(shownModel):'Choose a model');
  $('canvas-model-name').textContent=shownName;
  $('canvas-model-logo').src=shownModel?.model_logo || shownModel?.logo || (shownModel?.mode?assetModelLogo(shownModel):'/brand/models/moss.svg');
  $('canvas-model').title=`${busy?'Rendering with':asset?.kind==='output'?'Created with':'Selected model'} ${shownName}`;
  let src = asset ? imageUrl(asset.id) : t.mode === 'edit' && t.source ? imageUrl(t.source.id) : null;
  if (busy && t.job.preview) src = `/api/previews/${encodeURIComponent(t.job.preview)}`;
  if (comparing && asset?.source_id) src = imageUrl(asset.source_id);
  if (src && $('result-image').getAttribute('src') !== src) $('result-image').src = src;
  $('result-image').hidden = !src;
  $('empty-canvas').hidden = !!src;
  $('stage').classList.toggle('rendering', busy);
  if(busy&&!t.job.preview)softGather.start(t.job.id,{inQueue:t.job.status==='queued'});
  else if((busy&&t.job.preview)||(t.job?.status==='complete'&&asset?.id===t.job.asset_id))softGather.reveal(t.job.id,src);
  else if(!src)softGather.idle();
  else softGather.stop();
  $('render-overlay').hidden = !busy;
  $('render-label').textContent = t.job?.status === 'queued' ? 'Your canvas is in the queue' : t.job?.step ? `A little more magic · ${t.job.step} / ${t.job.total || t.steps}` : 'Finding the first spark…';
  $('canvas-label').textContent = comparing ? 'Previous version' : busy ? t.job.region_id?'Refining your selected area':'Imagination in motion' : asset ? asset.kind==='output'?'Made from your imagination':'Your reference image' : 'Your canvas';
  $('canvas-badge').textContent = busy ? t.job.status.toUpperCase() : asset ? 'SAVED LOCALLY' : 'READY WHEN YOU ARE';
  $('compare-label').hidden = !comparing;
  $('compare-label').textContent = 'PREVIOUS VERSION';
  $('compare-button').hidden = !asset?.source_id || busy;
  $('compare-button').title = 'Compare previous version';
  $('compare-button').style.color = comparing ? 'var(--accent)' : '';
  $('progress-area').hidden = !busy && t.job?.status !== 'error';
  $('progress-message').textContent = t.job?.message || '';
  $('progress-percent').textContent = `${t.job?.progress || 0}%`;
  $('progress-bar').style.width = `${t.job?.progress || 0}%`;
  $('preview-warning').textContent = t.job?.preview_warning || '';
  $('edit-result').disabled = !asset || canvasBusy(t);
  $('edit-result-label').textContent=t.mode==='edit'?'Continue editing':'Edit this image';
  $('save-result').disabled = !asset || canvasBusy(t);
  $('image-info').querySelector('span').textContent = asset ? `V${versionNumber(t,assets,asset.id)} · ${asset.width} × ${asset.height}${asset.seed != null ? ` · Seed ${asset.seed}` : ''}${asset.duration ? ` · ${Math.round(asset.duration)}s` : ''}` : 'Every great image starts with an idea.';
}

function renderHistory() {
  const t = current(); if (!t) return;
  const history = photoVersions(t,assets), navigation=historyState(t,assets), busy=canvasBusy(t);
  $('undo-version').disabled=busy||!navigation.undo;
  $('redo-version').disabled=busy||!navigation.redo;
  $('discard-version').disabled=busy||!navigation.discard;
  $('history-count').textContent = history.length;
  $('history-strip').innerHTML = history.length ? history.map(a => {
    const label=`V${versionNumber(t,assets,a.id)}`, description=a.prompt||'Original image';
    return `<button class="history-item ${a.id === t.selected ? 'selected' : ''}" data-asset="${a.id}" aria-current="${a.id===t.selected}" aria-label="${escapeHtml(label+' · '+description)}" title="${escapeHtml(label+' · '+description)}" ${busy?'disabled':''}><img src="${imageUrl(a.id)}" loading="lazy" alt=""><span>${label}</span></button>`;
  }).join('') : '<div class="history-empty"><span>✧</span> Your image versions will appear here.</div>';
}

function setMode(mode) {
  const t = current(); if (canvasBusy(t) || t.mode === mode) return;
  t.mode = mode;
  const model=selectedModel(t);
  t.steps = model?.steps || (mode === 'edit' ? 20 : 30); t.guidance = model?.guidance || (mode === 'edit' ? 4 : 3);
  if (mode === 'edit') {
    const selected = versionAsset(t,assets);
    rememberReference(t,t.source);
    if (selected) {t.source = selected;if(t.region?.source_id!==selected.id)t.region=null;}
    t.generation_prompt = t.prompt; t.prompt = t.edit_prompt || '';
  } else { t.edit_prompt = t.prompt; t.prompt = t.generation_prompt || ''; }
  comparing = false; persist(); render(); $('prompt').focus();
}

async function startJob() {
  syncControls();
  const t = current(); if ($('run-button').disabled) return;
  submittingJobs.add(t.id);renderRunState();renderHistory();
  try {
    $('run-button').disabled = true;
    const job = await api('/api/jobs', {method: 'POST', body: JSON.stringify({
      tab_id: t.id, mode: t.mode, model_id: selectedModel(t)?.id, prompt: t.prompt, negative_prompt: t.negative_prompt,
      ...dimensions(t), steps: t.steps, guidance: t.guidance, seed: t.seed,
      source_id: t.mode === 'edit' ? t.source?.id : null, preview_every: t.preview ? 5 : 0,
      region_id: t.mode==='edit' ? t.region?.id || null : null
    })});
    t.job = job;submittingJobs.delete(t.id);
    if (t.name === 'Untitled canvas') t.name = t.prompt.slice(0, 24);
    comparing = false; persist(); render(); subscribe(t); updateGpu();
    if(matchMedia('(max-width:760px)').matches)showComposer(false);
  } catch (e) { toast(e.message, true); }
  finally {submittingJobs.delete(t.id);renderRunState();renderHistory();}
}

async function receiveResult(tab) {
  const job=tab.job;
  if(job?.status!=='complete'||tab.applied_job_id===job.id||receivingResults.has(tab.id))return;
  tab.pending_result=true;
  receivingResults.add(tab.id);
  try {
    const result=assets.find(a=>a.id===job.asset_id)||await api(`/api/assets/${job.asset_id}`);
    if(tab.job?.id!==job.id)return;
    if(!assets.some(a=>a.id===result.id))assets.unshift(result);
    acceptResult(tab,result);
    toast(`${tab.name}: image ready. ${tab.mode==='edit'?'Your next edit will use this version.':'Saved locally.'}`);
  } finally {receivingResults.delete(tab.id);}
}

function subscribe(tab) {
  streams.get(tab.id)?.close();
  if (terminal(tab.job)) return;
  const stream = new EventSource(`/api/jobs/${tab.job.id}/events`);
  streams.set(tab.id, stream);
  stream.onmessage = async (message) => {
    const event = JSON.parse(message.data);
    Object.assign(tab.job, event);
    if (terminal(tab.job)) {
      stream.close(); streams.delete(tab.id);
      if (tab.job.status === 'complete') {
        try {
          await receiveResult(tab);
        } catch (e) { toast(e.message, true); }
      } else if (tab.job.status === 'error') toast(tab.job.message, true);
      persist();
      if (current()?.id === tab.id) render(); else renderTabs();
      refreshStatus();
    } else if (current()?.id === tab.id) { renderRunState(); renderCanvas(); }
    renderTabs(); updateGpu();
  };
  stream.onerror = () => {
    if (stream.readyState === EventSource.CLOSED && !terminal(tab.job)) {
      // A server restart may end a stream without a terminal event.
      api(`/api/jobs/${tab.job.id}`).then(async job => {
        tab.job = job;
        if(job.status==='complete')await receiveResult(tab);else if(!terminal(job))subscribe(tab);
        persist(); if (current()?.id === tab.id) render();
      }).catch(() => {});
    }
  };
}

async function upload(file) {
  const t = current(); if (!file || canvasBusy(t)) return;
  if (file.size > (status?.upload_limits?.bytes || 256 * 1024 * 1024)) return toast('Choose an image smaller than 256 MB.', true);
  const form = new FormData(); form.append('file', file);
  try {
    $('upload-zone').disabled = true;
    const source = await api('/api/upload', {method: 'POST', body: form});
    rememberReference(t,t.source);rememberReference(t,source);
    t.source = source; t.selected = source.id; t.region=null;t.redo_versions=[];
    const ratio = source.width / source.height;
    t.ratio = ['1:1', '4:3', '3:4', '16:9'].reduce((best, next) => {
      const value = r => { const [w,h] = r.split(':').map(Number); return Math.abs(Math.log(ratio / (w/h))); };
      return value(next) < value(best) ? next : best;
    });
    persist(); if (current()?.id === t.id) render();
    toast(source.width !== source.working_width || source.height !== source.working_height
      ? 'Large image ready. Your full-size original is saved; a smaller working copy will be used for editing.'
      : 'Reference ready. Tell it what to become.');
  } catch (e) { toast(e.message, true); renderRunState(); }
  finally { $('upload-input').value = ''; }
}

async function saveAs() {
  const t = current(), id = t.selected || t.source?.id;
  const asset = versionAsset(t,assets,id);
  if (!asset) return;
  const original = asset.kind === 'upload';
  const mime = original ? asset.media_type || 'image/png' : 'image/png';
  const extension = mime === 'image/jpeg' ? '.jpg' : mime === 'image/webp' ? '.webp' : '.png';
  const url = originalUrl(id);
  const name = `imaige-${asset.mode || 'image'}-${asset.seed ?? id.slice(0, 8)}${extension}`;
  try {
    if ('showSaveFilePicker' in window) {
      // Open the picker during the click gesture, before any network await.
      const handle = await window.showSaveFilePicker({suggestedName: name,
        types: [{description: 'Image', accept: {[mime]: [extension]}}]});
      const response = await fetch(url);
      if (!response.ok) throw new Error('The saved image could not be read.');
      const writable = await handle.createWritable();
      await writable.write(await response.blob()); await writable.close();
      toast('Another little piece of imagination, saved.');
    } else {
      const link = document.createElement('a'); link.href = `${imageUrl(id)}?download=true`;
      link.download = name; document.body.append(link); link.click(); link.remove();
      toast('Image downloaded. Your original is also in the output folder.');
    }
  } catch (e) { if (e.name !== 'AbortError') toast(e.message, true); }
}

function renderLibrary() {
  const search = $('library-search').value.toLowerCase();
  const matches = assets.filter(a => (a.prompt || '').toLowerCase().includes(search));
  $('library-grid').innerHTML = matches.length ? matches.map(a => `<button class="library-item" data-library="${a.id}"><img src="${imageUrl(a.id)}" loading="lazy" alt="${escapeHtml(a.prompt)}"><strong>${escapeHtml(a.prompt)}</strong><small>${a.width} × ${a.height} · ${escapeHtml(assetModelName(a))} · ${new Date(a.created_at * 1000).toLocaleDateString()}</small></button>`).join('') : `<div class="library-empty">✧<br>${search ? 'No matching ideas yet.' : 'Your collection starts with your first creation.<br>Finished images are saved here automatically.'}</div>`;
}

function renderSettings() {
  if (!status) return;
  $('model-status').innerHTML = '<div class="model-library-heading"><span>MODEL LIBRARY</span><button class="secondary-button" data-add-model>＋ Add local model</button></div>' + catalog().map(m => {
    const ready=m.ready&&m.runtime_ready;
    return `<div class="model-status-card" data-engine="${m.id}"><div class="model-status-heading"><div class="engine-heading"><img src="${m.logo}" alt=""><div><strong>${escapeHtml(m.name)}</strong><small>${m.modes.map(mode=>mode==='generate'?'Create':'Edit').join(' + ')} · ${m.tag}</small></div></div><span class="status-tag ${ready ? '' : 'waiting'}">${ready ? '● Ready' : !m.ready ? '◌ Files needed' : '◌ Runtime setup'}</span></div><code>${escapeHtml(m.path)}</code>${m.missing.length ? `<details><summary>${m.missing.length} missing or incomplete file${m.missing.length === 1 ? '' : 's'}</summary>${m.missing.map(escapeHtml).join('<br>')}</details>` : ''}${!m.runtime_ready?'<p class="engine-runtime-warning">FLUX runtime setup is incomplete. Run scripts/setup_flux.ps1 from the app folder.</p>':''}<div class="engine-actions">${m.modes.map(mode=>`<button class="secondary-button" data-use-model="${m.id}" data-mode="${mode}">Use in ${mode==='generate'?'Create':'Edit'}</button>`).join('')}<button class="secondary-button" data-model-folder="${m.id}">Change folder / name</button></div><a class="engine-file-link" href="${m.link}" target="_blank" rel="noreferrer">Model files on Hugging Face ↗</a></div>`;
  }).join('');
  $('output-path').textContent = status.output_dir;
  $('package-status').textContent = Object.entries(status.packages).map(([k,v]) => `${k} ${v || '(not installed)'}`).join(' · ');
}

function renderModelPicker(){
  const t=current(); if(!t)return;
  $('model-picker-mode').textContent=t.mode==='edit'?'IMAGE EDITING MODELS':'IMAGE CREATION MODELS';
  $('model-picker-options').innerHTML=catalog().filter(m=>m.modes.includes(t.mode)).map(m=>`<button type="button" class="model-option ${m.id===selectedModel(t)?.id?'selected':''}" data-pick-model="${m.id}" aria-pressed="${m.id===selectedModel(t)?.id}"><img src="${m.logo}" alt=""><div><strong>${escapeHtml(m.name)}</strong><small>${m.tag} · ${escapeHtml(m.description)}</small></div><span class="status-tag ${m.ready&&m.runtime_ready?'':'waiting'}">${m.ready&&m.runtime_ready?'● Ready':'◌ Setup needed'}</span></button>`).join('');
}

function chooseModel(id, mode=current()?.mode){
  const t=current(), model=catalog().find(m=>m.id===id&&m.modes.includes(mode));
  if(!t||!model)return;
  if(canvasBusy(t))return toast('Finish or cancel this canvas’s current image before changing its model.');
  syncControls();
  if(t.mode!==mode)setMode(mode);
  t.models={...t.models,[mode]:model.id};t.steps=model.steps;t.guidance=model.guidance;
  comparing=false;persist();render();
  toast(`${model.name} selected for ${mode==='edit'?'editing':'creation'}.`);
}

function openModelProfile(id=null){
  const model=catalog().find(m=>m.id===id);
  editingModelId=model?.id||null;
  $('model-profile-title').textContent=model?'Update local model.':'Add a local model.';
  $('model-family').value=model?.family||'flux3';$('model-family').disabled=!!model;
  $('model-display-name').value=model?.name||'';
  $('model-folder').value=model?.path||'';
  $('model-profile-error').hidden=true;
  $('settings-dialog').close();$('model-picker-dialog').close();
  $('model-profile-dialog').showModal();
}

function updateGpu() {
  const local = workspace.tabs.map(t => t.job).find(j => !terminal(j) && j.status !== 'queued');
  const remote = status?.queue?.find(j => !terminal(j) && j.status !== 'queued');
  const active = local || remote;
  $('gpu-label').textContent = !online ? 'Studio offline' : !status?.runtime_ready ? 'Runtime setup needed' : active ? `${active.model_name || (active.mode === 'edit' ? 'Qwen' : 'MOSS')} · ${active.status}` : 'GPU ready · single model';
  $('gpu-dot').style.background = active ? 'var(--orange)' : !online ? 'var(--danger)' : 'var(--mint)';
}

async function refreshStatus() {
  try {
    status = await api('/api/status'); online = true;
    renderRunState(); updateGpu();
    if ($('settings-dialog').open) renderSettings();
    if ($('model-picker-dialog').open) renderModelPicker();
  } catch { online = false; renderRunState(); updateGpu(); }
}

async function openFolder() {
  try { await api('/api/open-outputs', {method: 'POST'}); } catch(e) { toast(e.message, true); }
}

$('new-tab').onclick = () => newTab();
$('advanced-options').onclick=()=>$('advanced-dialog').showModal();
$('advanced-done').onclick=()=>$('advanced-dialog').close();
$('pause-gather').onclick=()=>softGather.toggleMotion();
$('toggle-composer').onclick=()=>showComposer(!document.querySelector('.workspace').classList.contains('show-controls'));
$('tabs').onclick = (e) => {
  const close = e.target.closest('[data-close]'); if (close) return closeTab(close.dataset.close);
  const select = e.target.closest('[data-id]');
  if (select) { syncControls(); workspace.active = select.dataset.id; comparing = false; persist(); render(); }
};
$('tabs').ondblclick = (e) => {
  const select = e.target.closest('[data-id]'); if (!select) return;
  renamingId = select.dataset.id; $('rename-input').value = workspace.tabs.find(t => t.id === renamingId).name;
  $('rename-dialog').showModal(); $('rename-input').select();
};
$('rename-form').onsubmit = (e) => {
  e.preventDefault(); const name = $('rename-input').value.trim(); if (!name) return;
  workspace.tabs.find(t => t.id === renamingId).name = name;
  $('rename-dialog').close(); persist(); renderTabs();
};
$('rename-cancel').onclick = () => $('rename-dialog').close();
$('generate-mode').onclick = () => setMode('generate'); $('edit-mode').onclick = () => setMode('edit');
$('choose-model').onclick=()=>{syncControls();renderModelPicker();$('model-picker-dialog').showModal();};
$('model-picker-options').onclick=e=>{const button=e.target.closest('[data-pick-model]');if(!button)return;chooseModel(button.dataset.pickModel);$('model-picker-dialog').close();};
$('manage-models').onclick=async()=>{$('model-picker-dialog').close();await refreshStatus();renderSettings();$('settings-dialog').showModal();};
$('model-status').onclick=e=>{
  const add=e.target.closest('[data-add-model]');if(add)return openModelProfile();
  const folder=e.target.closest('[data-model-folder]');if(folder)return openModelProfile(folder.dataset.modelFolder);
  const use=e.target.closest('[data-use-model]');if(use){chooseModel(use.dataset.useModel,use.dataset.mode);$('settings-dialog').close();}
};
$('model-profile-cancel').onclick=()=>{$('model-profile-dialog').close();renderSettings();$('settings-dialog').showModal();};
$('browse-model-folder').onclick=async()=>{
  $('model-profile-dialog').close();$('model-folder-dialog').showModal();
  await browseFolder($('model-folder').value.trim()||null);
};
async function browseFolder(path){
  const ticket=++folderBrowseTicket;
  $('folder-browser-error').hidden=true;$('use-model-folder').disabled=true;
  try{
    const result=await api(`/api/model-folders${path?'?path='+encodeURIComponent(path):''}`);if(ticket!==folderBrowseTicket)return;browsingFolder=result;
    $('folder-browser-path').value=result.path;$('folder-up').disabled=!result.parent;
    $('folder-drive').innerHTML=result.drives.map(d=>`<option value="${escapeHtml(d)}">${escapeHtml(d)}</option>`).join('');
    $('folder-drive').value=result.drives.find(d=>result.path.toLowerCase().startsWith(d.toLowerCase()))||'';
    $('folder-browser-list').innerHTML=result.folders.length?result.folders.map(folder=>`<button type="button" data-folder-path="${escapeHtml(folder.path)}">${icon('folder')}<span>${escapeHtml(folder.name)}</span><span>›</span></button>`).join(''):'<p>No subfolders. You can select this folder.</p>';
    $('use-model-folder').disabled=false;
  }catch(e){if(ticket===folderBrowseTicket){$('folder-browser-error').textContent=e.message;$('folder-browser-error').hidden=false;}}
}
function closeFolderBrowser(){folderBrowseTicket++;$('model-folder-dialog').close();if(!$('model-profile-dialog').open)$('model-profile-dialog').showModal();}
$('model-folder-dialog').addEventListener('cancel',e=>{e.preventDefault();closeFolderBrowser();});
$('model-folder-dialog').addEventListener('close',()=>{if(!$('model-profile-dialog').open)$('model-profile-dialog').showModal();});
$('close-folder-browser').onclick=$('folder-browser-cancel').onclick=closeFolderBrowser;
$('folder-browser-list').onclick=e=>{const b=e.target.closest('[data-folder-path]');if(b)browseFolder(b.dataset.folderPath);};
$('folder-up').onclick=()=>{if(browsingFolder?.parent)browseFolder(browsingFolder.parent);};
$('folder-drive').onchange=e=>browseFolder(e.target.value);
$('folder-path-form').onsubmit=e=>{e.preventDefault();browseFolder($('folder-browser-path').value.trim());};
$('use-model-folder').onclick=()=>{if(browsingFolder){$('model-folder').value=browsingFolder.path;closeFolderBrowser();}};
$('model-profile-form').onsubmit=async e=>{
  e.preventDefault();const button=$('save-model-profile');button.disabled=true;$('model-profile-error').hidden=true;
  try{
    const model=await api(editingModelId?`/api/models/${editingModelId}`:'/api/models',{method:editingModelId?'PUT':'POST',body:JSON.stringify({family:$('model-family').value,path:$('model-folder').value.trim(),name:$('model-display-name').value.trim()})});
    await refreshStatus();render();$('model-profile-dialog').close();renderSettings();$('settings-dialog').showModal();
    toast(`${model.name} saved in your model library.${model.ready?'':' Some files are still missing.'}`);
  }catch(error){$('model-profile-error').textContent=error.message;$('model-profile-error').hidden=false;}
  finally{button.disabled=false;}
};
['prompt', 'negative', 'quality', 'steps', 'guidance', 'seed', 'live-preview'].forEach(id => $(id).addEventListener('input', syncControls));
$('random-seed').onclick = () => { $('seed').value = -1; syncControls(); toast('A fresh random seed will be used for the next image.'); };
$('ratios').onclick = e => { const b = e.target.closest('[data-ratio]'); if (!b) return; current().ratio = b.dataset.ratio; syncControls(); document.querySelectorAll('[data-ratio]').forEach(r => r.classList.toggle('selected', r === b)); };
$('inspiration').onclick = e => { const b = e.target.closest('[data-prompt]'); if (!b) return; $('prompt').value = b.dataset.prompt; syncControls(); $('prompt').focus(); };
$('run-button').onclick = startJob;
$('cancel-button').onclick = async () => { const t = current(); try { await api(`/api/jobs/${t.job.id}/cancel`, {method:'POST'}); } catch(e) { toast(e.message, true); } };
$('upload-zone').onclick = () => $('upload-input').click(); $('replace-source').onclick = () => $('upload-input').click();
$('upload-input').onchange = (e) => upload(e.target.files[0]);
for (const name of ['dragenter', 'dragover']) $('upload-zone').addEventListener(name, e => { e.preventDefault(); $('upload-zone').classList.add('dragging'); });
for (const name of ['dragleave', 'drop']) $('upload-zone').addEventListener(name, e => { e.preventDefault(); $('upload-zone').classList.remove('dragging'); if (name === 'drop') upload(e.dataTransfer.files[0]); });
$('edit-result').onclick = () => {
  const t = current(), selected = versionAsset(t,assets);
  if (!selected || canvasBusy(t)) return;
  const wasEditing=t.mode==='edit';
  if (t.mode !== 'edit') setMode('edit');
  const model=!wasEditing&&catalog().find(m=>m.id===selected.model_id&&m.modes.includes('edit'));
  if(model){t.models.edit=model.id;t.steps=model.steps;t.guidance=model.guidance;}
  checkoutVersion(t,assets,selected.id);t.prompt = ''; comparing = false;
  if(matchMedia('(max-width:760px)').matches)showComposer(true);
  persist(); render(); $('prompt').focus();
};
$('save-result').onclick = saveAs;
const regionEditor=initRegionEditor({api,imageUrl,toast,onApply:async(region,source)=>{
  const tab=current();if(!tab||tab.source?.id!==source.id)return;
  tab.region=region;persist();render();
  clearTimeout(saveTimer);
  await api('/api/workspace',{method:'PUT',body:JSON.stringify(workspace)});
  toast('Region ready. Describe the change, then run Reimagine image.');
}});
$('select-region').onclick=()=>{const t=current();if(t?.source&&terminal(t.job))regionEditor.open(t.source,t.region);};
$('clear-region').onclick=()=>{current().region=null;persist();render();};
$('compare-button').onclick = () => { comparing = !comparing; renderCanvas(); };
function navigateVersion(action) {
  const t=current();if(!t||canvasBusy(t))return;
  syncControls();if(!action(t,assets))return;
  comparing=false;persist();render();
}
$('history-strip').onclick = e => { const b=e.target.closest('[data-asset]');if(b)navigateVersion((t,list)=>checkoutVersion(t,list,b.dataset.asset)); };
$('undo-version').onclick=()=>navigateVersion(undoVersion);
$('redo-version').onclick=()=>navigateVersion(redoVersion);
$('discard-version').onclick=()=>navigateVersion((t,list)=>{
  const discarded=discardVersion(t,list);
  if(discarded)toast('Change discarded. Previous version restored; saved copies remain in Library.');
  return discarded;
});
$('fullscreen-button').onclick = async () => {
  try { if (document.fullscreenElement) await document.exitFullscreen(); else await $('stage').requestFullscreen(); } catch { toast('Expand the browser window for a bigger canvas.'); }
};
$('library-nav').onclick = async () => {
  try { assets = await api('/api/assets'); renderLibrary(); $('library-dialog').showModal(); } catch(e) { toast(e.message, true); }
};
$('library-search').oninput = renderLibrary;
$('library-grid').onclick = e => { const b = e.target.closest('[data-library]'); if (!b) return; const a = assets.find(a => a.id === b.dataset.library); $('library-dialog').close(); newTab(a); };
$('models-nav').onclick = $('gpu-pill').onclick = async () => { await refreshStatus(); renderSettings(); $('settings-dialog').showModal(); };
$('refresh-models').onclick = async () => { await refreshStatus(); renderSettings(); toast('Local model folders checked.'); };
$('folder-nav').onclick = $('open-output-settings').onclick = openFolder;
$('studio-nav').onclick = () => { document.querySelectorAll('dialog[open]').forEach(d => d.close()); $('prompt').focus(); };
document.querySelectorAll('.close-dialog').forEach(b => b.onclick = () => b.closest('dialog').close());
document.querySelectorAll('dialog').forEach(d => d.addEventListener('click', e => { if (e.target === d) { const r = d.getBoundingClientRect(); if (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom) d.close(); } }));
document.addEventListener('keydown', e => {
  if ((e.ctrlKey || e.metaKey) && e.key === 'Enter' && !document.querySelector('dialog[open]')) { e.preventDefault(); startJob(); }
  if (e.ctrlKey && e.altKey && e.key.toLowerCase() === 'n' && !document.querySelector('dialog[open]')) { e.preventDefault(); syncControls(); newTab(); }
  if ((e.ctrlKey||e.metaKey)&&!e.altKey&&!document.querySelector('dialog[open]')&&!e.target.closest('input,textarea,select,[contenteditable="true"]')) {
    if(e.key.toLowerCase()==='z'){e.preventDefault();navigateVersion(e.shiftKey?redoVersion:undoVersion);}
    else if(e.key.toLowerCase()==='y'){e.preventDefault();navigateVersion(redoVersion);}
  }
});

async function init() {
  try {
    const [saved, allAssets, state] = await Promise.all([api('/api/workspace'), api('/api/assets'), api('/api/status')]);
    status = state; assets = allAssets;
    let local;
    try { local = JSON.parse(localStorage.getItem('imaige-workspace')); } catch {}
    // A reload can happen before the debounced server save. Keep the newest copy.
    const restored = local?.tabs?.length && Number(local.updated_at||0)>Number(saved.updated_at||0)
      ? local : saved.tabs?.length ? saved : local;
    if (restored?.tabs?.length) workspace = restored;
    workspace.tabs = workspace.tabs.slice(0, 30).filter(t => typeof t.id === 'string' && /^[a-zA-Z0-9_-]+$/.test(t.id))
      .map(t => ({...makeTab(), ...t, quality: String(t.quality || '768')}));
    if (!workspace.tabs.length) workspace.tabs = [makeTab()];
    if (!current()) workspace.active = workspace.tabs[0].id;
    render();
    for (const tab of workspace.tabs) {
      rememberReference(tab,tab.source);
      await hydrateReferences(tab);
      if (!terminal(tab.job)) {
        try { tab.job = await api(`/api/jobs/${tab.job.id}`); if(tab.job.status==='complete')await receiveResult(tab);else subscribe(tab); }
        catch { tab.job = null; }
      }
      else if(tab.job?.status==='complete'&&tab.pending_result)try{await receiveResult(tab);}catch(e){toast(e.message,true);}
      // Old workspaces may display a newer result while retaining an older
      // editing source. Honor the displayed version when migrating them.
      if(!canvasBusy(tab)&&tab.mode==='edit'&&versionAsset(tab,assets))checkoutVersion(tab,assets,tab.selected||tab.source?.id);
      if(tab.job?.status==='complete'&&!tab.pending_result)tab.applied_job_id=tab.job.id;
    }
    persist(); render(); updateGpu();
    setInterval(refreshStatus, 15000);
  } catch(e) {
    online = false; if (!workspace.tabs.length) newTab();
    render(); toast('The local server is unavailable. Start the studio with start.bat.', true);
    setInterval(refreshStatus, 5000);
  }
}
init();
