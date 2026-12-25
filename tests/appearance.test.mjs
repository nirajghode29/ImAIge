import test from 'node:test';
import assert from 'node:assert/strict';
import {normalizeAppearance,loadAppearance,SCHEMES} from '../frontend/appearance.js';

test('new users keep Original Plum dark with the approved maximum motion settings',()=>{
  assert.deepEqual(loadAppearance({getItem:()=>null}),{scheme:'plum',mode:'dark',motion:{size:1.6,density:1,speed:1.4}});
  assert.equal(SCHEMES.length,5);
});
test('scheme, light mode and custom particle settings survive saved preferences',()=>{
  const saved={scheme:'mint',mode:'light',motion:{size:1.2,density:.8,speed:.9}};
  assert.deepEqual(loadAppearance({getItem:()=>JSON.stringify(saved)}),saved);
});
test('corrupt or unavailable storage cannot break app startup',()=>{
  for(const storage of [{getItem:()=>'{bad json'}, {getItem(){throw new Error('disabled');}}]){
    assert.equal(loadAppearance(storage).scheme,'plum');assert.equal(loadAppearance(storage).motion.size,1.6);
  }
});
test('invalid palettes, modes and out-of-range motion values fall back safely',()=>{
  assert.deepEqual(normalizeAppearance({scheme:'unknown',mode:'invalid',motion:{size:99,density:-1,speed:Infinity}}),
    {scheme:'plum',mode:'dark',motion:{size:1.6,density:.65,speed:1.4}});
});
