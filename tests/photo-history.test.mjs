import test from 'node:test';
import assert from 'node:assert/strict';
import {rememberReference, versionAsset, photoVersions, versionNumber, checkoutVersion, undoVersion, redoVersion, discardVersion, acceptResult, historyState} from '../frontend/photo-history.js';

const original={id:'original',kind:'upload',width:7418,height:5564,created_at:1};
const base={id:'base',tab_id:'photo',kind:'output',mode:'generate',seed:4,created_at:2};
const edit={id:'edit',tab_id:'photo',kind:'output',mode:'edit',source_id:'base',seed:5,created_at:3};
const final={id:'final',tab_id:'photo',kind:'output',mode:'edit',source_id:'edit',seed:6,created_at:4};
const assets=[final,edit,base];
const session=()=>({id:'photo',mode:'edit',selected:'base',source:base,job:{id:'job1'},region:null});

test('each completed edit becomes the input for the next instruction in the same canvas',()=>{
  const tab=session();
  acceptResult(tab,edit);
  assert.equal(tab.selected,'edit');assert.equal(tab.source.id,'edit');
  acceptResult(tab,final);
  assert.equal(tab.source.id,'final');assert.equal(tab.selected,'final');
  assert.equal(versionNumber(tab,assets,'final'),3);
  assert.equal(tab.id,'photo');assert.equal(tab.applied_job_id,'job1');
});
test('undo and redo restore the exact source and survive workspace serialization',()=>{
  let tab=session();acceptResult(tab,final);
  assert.ok(undoVersion(tab,assets));assert.equal(tab.source.id,'edit');
  assert.ok(undoVersion(tab,assets));assert.equal(tab.source.id,'base');
  assert.equal(undoVersion(tab,assets),false);
  tab=JSON.parse(JSON.stringify(tab));
  assert.ok(redoVersion(tab,assets));assert.equal(tab.source.id,'edit');
  assert.ok(redoVersion(tab,assets));assert.equal(tab.source.id,'final');
  assert.equal(redoVersion(tab,assets),false);
});
test('clicking an old thumbnail changes the actual editing source and clears an incompatible mask',()=>{
  const tab=session();acceptResult(tab,final);
  tab.region={id:'mask',source_id:'final'};
  assert.ok(checkoutVersion(tab,assets,'base'));
  assert.equal(tab.source.id,'base');assert.equal(tab.region,null);
  assert.deepEqual(tab.redo_versions,['final','edit']);
  assert.ok(redoVersion(tab,assets));assert.equal(tab.source.id,'edit');
});
test('new edits after undo branch from the restored version and preserve the alternate outputs',()=>{
  const tab=session();acceptResult(tab,final);undoVersion(tab,assets);
  const alternate={...final,id:'alternate',source_id:tab.source.id,created_at:5};
  acceptResult(tab,alternate);
  assert.equal(tab.source.id,'alternate');assert.equal(historyState(tab,[alternate,...assets]).redo,false);
  assert.ok(photoVersions(tab,[alternate,...assets]).some(a=>a.id==='final'));
  assert.equal(final.source_id,'edit');
});
test('discard restores the parent and hides its branch without deleting saved assets',()=>{
  const tab=session();acceptResult(tab,final);undoVersion(tab,assets);
  assert.ok(discardVersion(tab,assets));assert.equal(tab.source.id,'base');
  assert.deepEqual(photoVersions(tab,assets).map(a=>a.id),['base']);
  assert.equal(checkoutVersion(tab,assets,'final'),false);
  assert.equal(historyState(tab,assets).redo,false);
  assert.equal(assets.length,3);assert.equal(assets[0],final);
  const reopened={...session(),source:final,selected:final.id};
  assert.equal(versionAsset(reopened,assets).id,'final');
});
test('uploaded originals remain available after several edits and after reload',()=>{
  const tab={...session(),source:original,selected:original.id};
  rememberReference(tab,original);
  const first={...edit,id:'first',source_id:original.id};
  acceptResult(tab,first);const restored=JSON.parse(JSON.stringify(tab));
  assert.ok(undoVersion(restored,[first]));assert.equal(restored.source.id,original.id);
  assert.equal(restored.source.width,7418);assert.equal(versionNumber(restored,[first],'first'),2);
  assert.equal(discardVersion(restored,[first]),false);
});
test('migration aligns an already-selected output with its stale editing source',()=>{
  const tab={...session(),selected:'final',region:{source_id:'base'}};
  checkoutVersion(tab,assets,'final');
  assert.equal(tab.source.id,'final');assert.equal(tab.region,null);
  assert.equal(checkoutVersion(tab,assets,'missing'),false);assert.equal(tab.source.id,'final');
});
