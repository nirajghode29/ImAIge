import test from 'node:test';
import assert from 'node:assert/strict';
import {createSoftGather} from '../frontend/soft-gather.js';

function setup({reduced=false}={}) {
  let clock=0,nextFrame=0;
  const frames=new Map(),images=[],listeners=new Map(),classes=new Set(),changes=[];
  const rectangles=[];
  const context={setTransform(){},clearRect(){},fillRect(x,y,w,h){rectangles.push({w,h,color:this.fillStyle});},beginPath(){},roundRect(){},fill(){},drawImage(){},getImageData(x,y,w,h){return {data:new Uint8ClampedArray(w*h*4).fill(128)};}};
  const media={matches:reduced,addEventListener(){}};
  const originals=Object.fromEntries(['performance','requestAnimationFrame','cancelAnimationFrame','matchMedia','document','Image','ResizeObserver','devicePixelRatio'].map(k=>[k,Object.getOwnPropertyDescriptor(globalThis,k)]));
  const values={performance:{now:()=>clock},devicePixelRatio:1,
    requestAnimationFrame(fn){frames.set(++nextFrame,fn);return nextFrame;},cancelAnimationFrame(id){frames.delete(id);},matchMedia:()=>media,
    document:{hidden:false,addEventListener(name,fn){listeners.set(name,fn);},createElement(){return {getContext:()=>context};}},
    Image:class {constructor(){images.push(this);this.naturalWidth=512;this.naturalHeight=512;}},
    ResizeObserver:class {observe(){}}};
  for(const [k,value] of Object.entries(values))Object.defineProperty(globalThis,k,{value,writable:true,configurable:true});
  const canvas={hidden:true,width:0,height:0,getContext:()=>context};
  const stage={classList:{add:x=>classes.add(x),remove:x=>classes.delete(x)},getBoundingClientRect:()=>({width:640,height:420})};
  const effect=createSoftGather({canvas,stage,onChange:x=>changes.push(x)});
  function advance(ms){clock+=ms;const pending=[...frames.values()];frames.clear();for(const fn of pending)fn(clock);}
  function cleanup(){effect.stop();for(const [k,descriptor] of Object.entries(originals)){if(descriptor)Object.defineProperty(globalThis,k,descriptor);else delete globalThis[k];}}
  return {effect,canvas,images,frames,classes,changes,advance,listeners,rectangles,cleanup};
}

test('first decoded preview releases the canvas and later live previews stay unobscured',()=>{
  const s=setup();try{
    s.effect.start('first');assert.equal(s.canvas.hidden,false);
    s.effect.reveal('first','/api/previews/first.jpg');s.images[0].onload();s.advance(800);
    assert.equal(s.canvas.hidden,true);assert.equal(s.classes.has('gather-active'),false);assert.equal(s.frames.size,0);
    s.effect.reveal('first','/api/previews/second.jpg');
    assert.equal(s.images.length,1);assert.equal(s.canvas.hidden,true);
  }finally{s.cleanup();}
});

test('a late image from another tab cannot hide a new job animation',()=>{
  const s=setup();try{
    s.effect.start('old');s.effect.reveal('old','/old.jpg');const late=s.images[0].onload;
    s.effect.start('new');late();s.advance(900);
    assert.equal(s.canvas.hidden,false);assert.equal(s.classes.has('gather-active'),true);
    s.effect.stop();assert.equal(s.frames.size,0);assert.equal(s.canvas.hidden,true);
  }finally{s.cleanup();}
});

test('reduced motion stays static and reveals the first image immediately',()=>{
  const s=setup({reduced:true});try{
    s.effect.start('first');assert.equal(s.frames.size,0);
    s.effect.reveal('first','/first.jpg');s.images[0].onload();
    assert.equal(s.canvas.hidden,true);assert.equal(s.frames.size,0);
  }finally{s.cleanup();}
});

test('pausing does not postpone an arriving real preview',()=>{
  const s=setup();try{
    s.effect.start('first');s.effect.toggleMotion();assert.equal(s.frames.size,0);
    s.effect.reveal('first','/first.jpg');s.images[0].onload();
    assert.equal(s.canvas.hidden,true);
  }finally{s.cleanup();}
});

test('a failed preview request can retry and release the animation',()=>{
  const s=setup();try{
    s.effect.start('first');s.effect.reveal('first','/broken.jpg');s.images[0].onerror();
    s.effect.reveal('first','/working.jpg');s.images[1].onload();s.advance(800);
    assert.equal(s.canvas.hidden,true);
  }finally{s.cleanup();}
});

test('switching away to an existing preview cancels an unrelated pending image',()=>{
  const s=setup();try{
    s.effect.start('first');s.effect.reveal('first','/first.jpg');const late=s.images[0].onload;
    s.effect.reveal('existing-tab','/existing.jpg');late();s.advance(800);
    assert.equal(s.canvas.hidden,true);assert.equal(s.frames.size,0);
  }finally{s.cleanup();}
});

test('idle Twin Ripple can pause and transitions cleanly into image processing',()=>{
  const s=setup();try{
    s.effect.idle();assert.equal(s.canvas.hidden,false);assert.equal(s.classes.has('pixel-idle'),true);
    assert.equal(s.changes.at(-1).mode,'idle');assert.ok(s.frames.size);
    s.effect.toggleMotion();assert.equal(s.frames.size,0);
    s.effect.start('render');assert.equal(s.classes.has('pixel-idle'),false);assert.equal(s.classes.has('gather-active'),true);
    s.effect.reveal('render','/first.jpg');s.images[0].onload();s.advance(800);
    assert.equal(s.canvas.hidden,true);assert.equal(s.frames.size,0);
  }finally{s.cleanup();}
});

test('dense particles never grow into image-sized tiles during gathering or reveal',()=>{
  const s=setup();try{
    s.effect.start('render');s.advance(3000);s.effect.reveal('render','/first.jpg');s.images[0].onload();s.advance(350);
    const grains=s.rectangles.filter(r=>r.w<10&&r.h<10);
    assert.ok(grains.length>10000);
    assert.ok(grains.every(r=>r.w<=1.85&&r.h<=1.85));
    assert.ok(s.rectangles.some(r=>r.w===640&&r.h===420&&r.color==='#000'));
  }finally{s.cleanup();}
});

test('idle motion honors reduced motion and user density adjustments',()=>{
  const s=setup({reduced:true});try{
    s.effect.idle();assert.equal(s.frames.size,0);
    const full=s.rectangles.length;s.rectangles.length=0;
    s.effect.setOptions({density:.65,size:1.6,speed:1.4});
    assert.ok(s.rectangles.length<full);assert.equal(s.frames.size,0);
  }finally{s.cleanup();}
});
