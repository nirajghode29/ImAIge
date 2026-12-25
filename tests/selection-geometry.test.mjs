import test from 'node:test';
import assert from 'node:assert/strict';
import {hitCrop,transformCrop,snapCrop,fitSelectionCrop} from '../frontend/selection-geometry.js';

test('each crop handle is reachable and the interior moves the selection',()=>{
  const c={x:.2,y:.2,width:.5,height:.5};
  for(const [p,expected] of [[{x:200,y:160},'nw'],[{x:700,y:560},'se'],[{x:450,y:160},'n'],[{x:400,y:300},'move'],[{x:50,y:30},null]])
    assert.equal(hitCrop(c,p,1000,800,8),expected);
});
test('resize and move remain inside the original and preserve minimum sizes',()=>{
  const c={x:.2,y:.2,width:.5,height:.5};
  const moved=transformCrop(c,1,-1,'move',.02,.02);
  assert.equal(moved.x,.5);assert.equal(moved.y,0);assert.equal(moved.width,.5);
  const resized=transformCrop(c,1,1,'nw',.02,.02);
  assert.ok(resized.width>=.019999);assert.ok(resized.height>=.019999);
  const grown=transformCrop(c,1,1,'se',.02,.02);
  assert.equal(grown.x+grown.width,1);assert.equal(grown.y+grown.height,1);
});
test('automatic crop surrounds an irregular mask with context at native resolution',()=>{
  const result=fitSelectionCrop([200,100,600,700],{x:0,y:0,width:1,height:1},1000,800,7418,5564);
  assert.ok(result.x<.2);assert.ok(result.y<.125);
  assert.ok(result.x+result.width>.6);assert.ok(result.y+result.height>.875);
  assert.ok(result.x>=0&&result.y>=0&&result.x+result.width<=1&&result.y+result.height<=1);
});
test('moving a snapped crop retains its native pixel dimensions',()=>{
  const c=snapCrop({x:.217,y:.18,width:.243,height:.227},613,439);
  const moved=snapCrop(transformCrop(c,-.083,.071,'move',16/613,16/439),613,439);
  assert.equal(Math.round(moved.width*613),Math.round(c.width*613));
  assert.equal(Math.round(moved.height*439),Math.round(c.height*439));
});
