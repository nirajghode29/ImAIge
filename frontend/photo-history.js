// A version is an immutable local asset. Navigation changes the working image,
// never its pixels; source_id links edits to the exact version they used.
export function rememberReference(tab, asset) {
  if (!asset || asset.kind === 'output') return;
  tab.references = [...(tab.references || []).filter(a => a.id !== asset.id), asset];
}
export function versionAsset(tab, assets, id = tab.selected || tab.source?.id) {
  return assets.find(a => a.id === id) || (tab.references || []).find(a => a.id === id)
    || (tab.source?.id === id ? tab.source : null);
}
function ancestors(tab, assets, id) {
  const chain = [], seen = new Set();
  for (let asset = versionAsset(tab, assets, id); asset && !seen.has(asset.id); asset = versionAsset(tab, assets, asset.source_id)) {
    chain.push(asset); seen.add(asset.id);
    if (!asset.source_id) break;
  }
  return chain;
}
export function versionNumber(tab, assets, id) { return ancestors(tab, assets, id).length; }
export function isDiscarded(tab, assets, id) {
  const discarded = new Set(tab.discarded_versions || []);
  return ancestors(tab, assets, id).some(a => discarded.has(a.id));
}
export function photoVersions(tab, assets) {
  const candidates = [...assets.filter(a => a.tab_id === tab.id), ...ancestors(tab, assets, tab.selected || tab.source?.id), ...(tab.references || [])];
  const unique = new Map(candidates.map(a => [a.id, a]));
  return [...unique.values()].filter(a => !isDiscarded(tab, assets, a.id))
    .sort((a, b) => (b.created_at || 0) - (a.created_at || 0));
}
function activate(tab, asset) {
  rememberReference(tab, tab.source);
  tab.selected = asset.id;
  if (tab.mode === 'edit') {
    if (tab.source?.id !== asset.id) tab.region = null;
    tab.source = asset;
  }
}
export function checkoutVersion(tab, assets, id) {
  const asset = versionAsset(tab, assets, id);
  if (!asset || isDiscarded(tab, assets, id)) return false;
  if (id === tab.selected) { activate(tab, asset); return true; }
  const chain = ancestors(tab, assets, tab.selected || tab.source?.id);
  const index = chain.findIndex(a => a.id === id);
  // Clicking an ancestor preserves the forward path, just like repeated Undo.
  tab.redo_versions = index > 0 ? [...(tab.redo_versions || []), ...chain.slice(0, index).map(a => a.id)] : [];
  activate(tab, asset); return true;
}
export function undoVersion(tab, assets) {
  const asset = versionAsset(tab, assets);
  return asset?.source_id ? checkoutVersion(tab, assets, asset.source_id) : false;
}
export function redoVersion(tab, assets) {
  const redo = [...(tab.redo_versions || [])], next = versionAsset(tab, assets, redo.pop() || null);
  if (!next || next.source_id !== (tab.selected || tab.source?.id) || isDiscarded(tab, assets, next.id)) return false;
  activate(tab, next); tab.redo_versions = redo; return true;
}
export function discardVersion(tab, assets) {
  const asset = versionAsset(tab, assets), parent = versionAsset(tab, assets, asset?.source_id || null);
  if (!asset?.source_id || !parent) return false;
  tab.discarded_versions = [...new Set([...(tab.discarded_versions || []), asset.id])];
  activate(tab, parent); tab.redo_versions = []; return true;
}
export function acceptResult(tab, result) {
  activate(tab, result); tab.redo_versions = []; tab.seed = result.seed;
  tab.applied_job_id = tab.job?.id;
  delete tab.pending_result;
}
export function historyState(tab, assets) {
  const asset = versionAsset(tab, assets), parent = asset?.source_id && versionAsset(tab, assets, asset.source_id);
  const next = versionAsset(tab, assets, tab.redo_versions?.at(-1) || null);
  return {undo: !!parent, discard: !!parent,
    redo: !!next && next.source_id === asset?.id && !isDiscarded(tab, assets, next.id)};
}
