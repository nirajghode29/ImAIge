import {clamp,cropHandles,hitCrop,transformCrop,snapCrop,fitSelectionCrop} from './selection-geometry.js';
const $=id=>document.getElementById(id);
const loadImage=src=>new Promise((resolve,reject)=>{
  const image=new Image();image.onload=()=>resolve(image);image.onerror=()=>reject(new Error('The image could not be opened.'));image.src=src;
});
const copyCanvas=canvas=>{const copy=document.createElement('canvas');copy.width=canvas.width;copy.height=canvas.height;copy.getContext('2d').drawImage(canvas,0,0);return copy;};

export function initRegionEditor({api,imageUrl,toast,onApply}) {
  const canvas=$('region-canvas'),ctx=canvas.getContext('2d');
  const mask=document.createElement('canvas'),mc=mask.getContext('2d',{willReadFrequently:true});
  const overlay=document.createElement('canvas'),oc=overlay.getContext('2d');
  const tools=['smart','brush','eraser','lasso','polygon','wand'];
  let source,image,crop,maskCrop,stage='crop',tool='brush',busy=false,hasMask=false,feather=16,version=0;
  let view={x:0,y:0,scale:1,fit:1},viewport={width:0,height:0},cursor=null,drag=null,space=false,panMode=false,newCrop=false;
  let undo=[],redo=[],path=[],maskBounds=null,sourcePixels=null;
  let aiPoints=[],aiBase=null,aiCandidates=[],aiIndex=0,aiLabel=1,selectorReady=false;

  function setBusy(value,message='Preparing the full-detail crop…') {
    busy=value;$('region-loading').hidden=!value;$('region-loading-text').textContent=message;
    $('apply-region').disabled=value||stage!=='mask'||!hasMask;
    for(const id of ['region-zoom','region-crop-tool','region-paint-tool','region-whole-image','region-fit-selection'])$(id).disabled=value;
    $('region-fit-selection').disabled=value||!hasMask;
    for(const id of tools)$('region-'+id).disabled=value||(id==='smart'&&!selectorReady);
    for(const id of ['region-undo','region-redo','region-clear','region-fill','region-grow','region-shrink','region-operation'])$(id).disabled=value;
    $('region-undo').disabled=value||!undo.length;$('region-redo').disabled=value||!redo.length;
  }
  function nativeBox(){const l=Math.round(crop.x*source.width),t=Math.round(crop.y*source.height);return{x:l,y:t,width:Math.round((crop.x+crop.width)*source.width)-l,height:Math.round((crop.y+crop.height)*source.height)-t};}
  function updateFields(write=true){const b=nativeBox();if(write)for(const k of ['x','y','width','height'])$('crop-'+k).value=b[k];$('region-native-size').textContent=`${b.width} × ${b.height} context · ${hasMask?'shape selected':'no shape selected'}`;$('region-output-note').textContent=`Final image stays ${source.width} × ${source.height}.`;}
  function zoomLabel(){$('region-zoom-level').textContent=`${Math.round(view.scale/view.fit*100)}%`;$('region-pan').classList.toggle('selected',panMode);}
  function fitView(){if(!image)return;const b=canvas.getBoundingClientRect();view.fit=Math.min((b.width-32)/image.width,(b.height-32)/image.height);view.scale=view.fit;view.x=(b.width-image.width*view.scale)/2;view.y=(b.height-image.height*view.scale)/2;zoomLabel();draw();}
  function resizeCanvas(preserve=true){
    const b=canvas.parentElement.getBoundingClientRect(),dpr=window.devicePixelRatio||1;
    const center={x:(viewport.width/2-view.x)/view.scale,y:(viewport.height/2-view.y)/view.scale},factor=view.scale/view.fit;
    const keep=preserve&&image&&viewport.width>0&&viewport.height>0;
    canvas.style.width=`${b.width}px`;canvas.style.height=`${b.height}px`;canvas.width=Math.round(b.width*dpr);canvas.height=Math.round(b.height*dpr);viewport={width:b.width,height:b.height};
    if(image){if(keep){view.fit=Math.min((b.width-32)/image.width,(b.height-32)/image.height);view.scale=view.fit*factor;view.x=b.width/2-center.x*view.scale;view.y=b.height/2-center.y*view.scale;zoomLabel();draw();}else fitView();}
  }
  new ResizeObserver(()=>resizeCanvas(true)).observe(canvas.parentElement);
  function canvasImage(next){image=next;sourcePixels=null;resizeCanvas(false);cursor={x:image.width/2,y:image.height/2};fitView();}
  function point(e){const b=canvas.getBoundingClientRect();return{x:(e.clientX-b.left-view.x)/view.scale,y:(e.clientY-b.top-view.y)/view.scale};}
  function inImage(p){return p.x>=0&&p.y>=0&&p.x<=image.width&&p.y<=image.height;}
  function bounded(p){return{x:clamp(p.x,0,image.width),y:clamp(p.y,0,image.height)};}
  function zoomAt(factor,clientX,clientY){if(!image)return;const b=canvas.getBoundingClientRect(),x=clientX??b.width/2,y=clientY??b.height/2;const before={x:(x-view.x)/view.scale,y:(y-view.y)/view.scale};view.scale=clamp(view.scale*factor,view.fit*.5,view.fit*12);view.x=x-before.x*view.scale;view.y=y-before.y*view.scale;zoomLabel();draw();}

  function draw(){
    const dpr=window.devicePixelRatio||1,b=canvas.getBoundingClientRect();ctx.setTransform(dpr,0,0,dpr,0,0);ctx.clearRect(0,0,b.width,b.height);
    if(!image)return;ctx.save();ctx.translate(view.x,view.y);ctx.scale(view.scale,view.scale);ctx.drawImage(image,0,0);
    if(hasMask&&overlay.width){if(stage==='mask')ctx.drawImage(overlay,0,0);else ctx.drawImage(overlay,maskCrop.x*image.width,maskCrop.y*image.height,maskCrop.width*image.width,maskCrop.height*image.height);}
    if(stage==='crop'){
      const x=crop.x*image.width,y=crop.y*image.height,w=crop.width*image.width,h=crop.height*image.height;
      ctx.fillStyle='#100a1988';ctx.beginPath();ctx.rect(0,0,image.width,image.height);ctx.rect(x,y,w,h);ctx.fill('evenodd');
      ctx.strokeStyle='#eac9ff';ctx.lineWidth=1.5/view.scale;ctx.strokeRect(x,y,w,h);
      ctx.strokeStyle='#ead9ff55';ctx.beginPath();for(const f of [1/3,2/3]){ctx.moveTo(x+w*f,y);ctx.lineTo(x+w*f,y+h);ctx.moveTo(x,y+h*f);ctx.lineTo(x+w,y+h*f);}ctx.stroke();
      for(const [hx,hy] of Object.values(cropHandles(crop,image.width,image.height))){const s=8/view.scale;ctx.fillStyle='#f2dcff';ctx.fillRect(hx-s/2,hy-s/2,s,s);ctx.strokeStyle='#674a7e';ctx.lineWidth=1/view.scale;ctx.strokeRect(hx-s/2,hy-s/2,s,s);}
    }else{
      if(path.length){ctx.beginPath();ctx.moveTo(path[0].x,path[0].y);for(const p of path.slice(1))ctx.lineTo(p.x,p.y);if(cursor&&tool==='polygon')ctx.lineTo(cursor.x,cursor.y);ctx.strokeStyle='#f8c9ee';ctx.lineWidth=2/view.scale;ctx.stroke();for(const p of path){if(tool!=='polygon')break;ctx.fillStyle='#ffe6fb';ctx.beginPath();ctx.arc(p.x,p.y,4/view.scale,0,Math.PI*2);ctx.fill();}}
      if(cursor&&['brush','eraser'].includes(tool)&&!space&&!panMode){ctx.beginPath();ctx.arc(cursor.x,cursor.y,Number($('region-brush-size').value)/2,0,Math.PI*2);ctx.strokeStyle=tool==='eraser'?'#a9f0cf':'#fff0fb';ctx.lineWidth=1.5/view.scale;ctx.stroke();}
      for(const p of aiPoints){ctx.beginPath();ctx.arc(p.x*image.width,p.y*image.height,5/view.scale,0,Math.PI*2);ctx.fillStyle=p.label?'#9bf0c6':'#ff989e';ctx.fill();ctx.strokeStyle='#1a1023';ctx.lineWidth=1/view.scale;ctx.stroke();}
    }
    ctx.restore();
  }
  function repaintMask(){
    const pixels=mc.getImageData(0,0,mask.width,mask.height);let l=mask.width,t=mask.height,r=0,b=0;
    for(let i=0;i<pixels.data.length;i+=4){const v=pixels.data[i];if(v){const n=i/4,x=n%mask.width,y=Math.floor(n/mask.width);l=Math.min(l,x);t=Math.min(t,y);r=Math.max(r,x+1);b=Math.max(b,y+1);}pixels.data[i]=231;pixels.data[i+1]=126;pixels.data[i+2]=205;pixels.data[i+3]=Math.round(v*.43);}
    hasMask=r>l&&b>t;maskBounds=hasMask?[l,t,r,b]:null;overlay.width=mask.width;overlay.height=mask.height;oc.putImageData(pixels,0,0);setBusy(false);updateFields(false);draw();
  }
  function remember(){undo.push(mc.getImageData(0,0,mask.width,mask.height));if(undo.length>12)undo.shift();redo=[];}
  function resetAI(){aiPoints=[];aiBase=null;aiCandidates=[];$('region-candidates').replaceChildren();}
  function undoMask(){if(busy||stage!=='mask'||!undo.length)return;redo.push(mc.getImageData(0,0,mask.width,mask.height));mc.putImageData(undo.pop(),0,0);resetAI();path=[];repaintMask();}
  function redoMask(){if(busy||stage!=='mask'||!redo.length)return;undo.push(mc.getImageData(0,0,mask.width,mask.height));mc.putImageData(redo.pop(),0,0);resetAI();repaintMask();}
  function setTool(next){if(busy)return;tool=next;path=[];resetAI();for(const name of tools)$('region-'+name).classList.toggle('selected',name===next);$('region-smart-panel').hidden=next!=='smart';$('region-wand-setting').hidden=next!=='wand';$('region-finish-polygon').hidden=next!=='polygon';$('region-instructions').textContent=next==='smart'?'Click inside the object · Shift-click excludes · brush/erase refine the result':next==='polygon'?'Click around the shape · Enter, double-click, or click the first point to finish':next==='lasso'?'Draw around the shape and release · choose Add or Subtract for corrections':next==='wand'?'Click a connected color area · adjust tolerance and click again':'Paint or erase to refine the selection · wheel zooms · Space + drag pans';draw();}
  function setStage(next){stage=next;$('region-crop-tool').classList.toggle('selected',next==='crop');$('region-paint-tool').classList.toggle('selected',next==='mask');$('region-paint-tools').hidden=next!=='mask';$('mask-settings').hidden=next!=='mask';$('crop-coordinates').hidden=next!=='crop';$('region-smart-panel').hidden=next!=='mask'||tool!=='smart';if(next==='mask')setTool(tool);else $('region-instructions').textContent='Drag handles to resize · drag inside to move · Draw new crop starts another box · Space + drag pans';setBusy(false);updateFields();draw();}
  function reprojectMask(old,oldCrop){
    mask.width=image.width;mask.height=image.height;mc.fillStyle='black';mc.fillRect(0,0,mask.width,mask.height);
    if(old&&oldCrop)mc.drawImage(old,(oldCrop.x-crop.x)/crop.width*mask.width,(oldCrop.y-crop.y)/crop.height*mask.height,oldCrop.width/crop.width*mask.width,oldCrop.height/crop.height*mask.height);
    maskCrop={...crop};undo=[];redo=[];resetAI();repaintMask();
  }
  async function zoom(){
    if(busy)return;readBounds(false);crop=snapCrop(crop,source.width,source.height);const box=nativeBox();if(Math.min(box.width,box.height)<16||box.width/box.height<.25||box.width/box.height>4){toast('Choose context at least 16 pixels per side, with a ratio between 1:4 and 4:1.',true);return;}
    const old=hasMask?copyCanvas(mask):null,oldCrop=maskCrop?{...maskCrop}:null,ticket=++version;setBusy(true);
    try{const next=await loadImage(`/api/assets/${source.id}/crop-preview?${new URLSearchParams(crop)}`);if(ticket!==version||!$('region-dialog').open)return;canvasImage(next);stage='mask';reprojectMask(old,oldCrop);setStage('mask');canvas.focus();}catch(e){if(ticket===version)toast(e.message,true);}finally{if(ticket===version)setBusy(false);}
  }
  async function backToCrop(){if(busy)return;const ticket=++version;setBusy(true);try{const next=await loadImage(imageUrl(source.id));if(ticket!==version||!$('region-dialog').open)return;resetAI();path=[];canvasImage(next);newCrop=false;setStage('crop');}catch(e){toast(e.message,true);}finally{if(ticket===version)setBusy(false);}}
  function readBounds(normalize){if(!source||busy||stage!=='crop')return;let x=Number($('crop-x').value),y=Number($('crop-y').value),w=Number($('crop-width').value),h=Number($('crop-height').value);if(normalize){x=clamp(x||0,0,source.width-16);y=clamp(y||0,0,source.height-16);w=clamp(w||16,16,source.width-x);h=clamp(h||16,16,source.height-y);}else if(![x,y,w,h].every(Number.isFinite)||x<0||y<0||w<16||h<16||x+w>source.width||y+h>source.height)return;crop={x:x/source.width,y:y/source.height,width:w/source.width,height:h/source.height};newCrop=false;updateFields(normalize);draw();}
  function combineSelection(selection,operation=$('region-operation').value){
    if(operation==='replace'){mc.fillStyle='black';mc.fillRect(0,0,mask.width,mask.height);}
    const data=mc.getImageData(0,0,mask.width,mask.height),other=selection.getContext('2d').getImageData(0,0,mask.width,mask.height).data;
    for(let i=0;i<data.data.length;i+=4){const value=operation==='subtract'?Math.max(0,data.data[i]-other[i]):Math.max(data.data[i],other[i]);data.data[i]=data.data[i+1]=data.data[i+2]=value;data.data[i+3]=255;}
    mc.putImageData(data,0,0);repaintMask();
  }
  function finishPolygon(){if(busy||path.length<3)return;remember();resetAI();const selection=document.createElement('canvas');selection.width=mask.width;selection.height=mask.height;const sc=selection.getContext('2d');sc.fillStyle='white';sc.beginPath();sc.moveTo(path[0].x,path[0].y);for(const p of path.slice(1))sc.lineTo(p.x,p.y);sc.closePath();sc.fill();path=[];combineSelection(selection);}
  function stroke(a,b){mc.strokeStyle=tool==='eraser'?'black':'white';mc.fillStyle=mc.strokeStyle;mc.lineWidth=Number($('region-brush-size').value);mc.lineCap='round';mc.lineJoin='round';mc.beginPath();mc.moveTo(a.x,a.y);mc.lineTo(b.x,b.y);mc.stroke();mc.beginPath();mc.arc(b.x,b.y,mc.lineWidth/2,0,Math.PI*2);mc.fill();}
  async function smartPoint(p,label){
    if(!selectorReady){toast('The object selector is not installed. Run scripts/download_selector.py.',true);return;}
    if(!label&&!aiPoints.some(p=>p.label===1)){toast('Start with an include click inside the object.');return;}
    if(aiPoints.length>=40){toast('Apply your correction with a brush, or reset the object clicks.');return;}
    if(!aiBase)aiBase=copyCanvas(mask);remember();
    aiPoints.push({x:clamp(p.x/image.width,0,1),y:clamp(p.y/image.height,0,1),label});const ticket=++version;setBusy(true,'Finding the object boundary…');draw();
    try{const result=await api('/api/select-object',{method:'POST',body:JSON.stringify({source_id:source.id,crop,points:aiPoints})});const choices=await Promise.all(result.masks.map(m=>loadImage(m.mask)));if(ticket!==version||!$('region-dialog').open)return;aiCandidates=choices;aiIndex=0;$('region-candidates').replaceChildren();choices.forEach((_,index)=>{const b=document.createElement('button');b.textContent=`Option ${index+1}`;b.onclick=()=>{if(busy)return;aiIndex=index;applyAI();};$('region-candidates').append(b);});setBusy(false);applyAI();}catch(e){if(ticket===version){aiPoints.pop();toast(e.message,true);}}finally{if(ticket===version)setBusy(false);}
  }
  function applyAI(){if(!aiBase||!aiCandidates.length)return;mc.drawImage(aiBase,0,0);const selection=document.createElement('canvas');selection.width=mask.width;selection.height=mask.height;selection.getContext('2d').drawImage(aiCandidates[aiIndex],0,0,mask.width,mask.height);combineSelection(selection);[...$('region-candidates').children].forEach((b,i)=>b.classList.toggle('selected',i===aiIndex));}
  function wand(p){
    if(!sourcePixels){const c=document.createElement('canvas');c.width=image.width;c.height=image.height;c.getContext('2d').drawImage(image,0,0);sourcePixels=c.getContext('2d').getImageData(0,0,c.width,c.height).data;}
    const w=mask.width,h=mask.height,x=Math.min(w-1,Math.floor(p.x)),y=Math.min(h-1,Math.floor(p.y)),seed=y*w+x,base=seed*4,tolerance=Number($('region-tolerance').value)**2*3;
    const seen=new Uint8Array(w*h),stack=new Int32Array(w*h),selected=new Uint8ClampedArray(w*h*4);let head=0,tail=1;stack[0]=seed;seen[seed]=1;
    while(head<tail){const n=stack[head++],i=n*4;const distance=(sourcePixels[i]-sourcePixels[base])**2+(sourcePixels[i+1]-sourcePixels[base+1])**2+(sourcePixels[i+2]-sourcePixels[base+2])**2;if(distance>tolerance)continue;selected[i]=selected[i+1]=selected[i+2]=selected[i+3]=255;const nx=n%w;for(const v of [nx?n-1:-1,nx<w-1?n+1:-1,n>=w?n-w:-1,n<w*(h-1)?n+w:-1])if(v>=0&&!seen[v]){seen[v]=1;stack[tail++]=v;}}
    const c=document.createElement('canvas');c.width=w;c.height=h;c.getContext('2d').putImageData(new ImageData(selected,w,h),0,0);remember();resetAI();combineSelection(c);
  }
  function morphology(grow){if(busy||!hasMask)return;remember();resetAI();const data=mc.getImageData(0,0,mask.width,mask.height),old=new Uint8ClampedArray(data.data),w=mask.width,h=mask.height;for(let y=0;y<h;y++)for(let x=0;x<w;x++){let v=grow?0:255;for(let dy=-1;dy<=1;dy++)for(let dx=-1;dx<=1;dx++){const nx=x+dx,ny=y+dy,value=nx<0||ny<0||nx>=w||ny>=h?0:old[(ny*w+nx)*4];v=grow?Math.max(v,value):Math.min(v,value);}const i=(y*w+x)*4;data.data[i]=data.data[i+1]=data.data[i+2]=v;}mc.putImageData(data,0,0);repaintMask();}
  async function fitSelection(){if(busy||!maskBounds)return;crop=fitSelectionCrop(maskBounds,maskCrop,mask.width,mask.height,source.width,source.height);await zoom();}

  canvas.addEventListener('pointerdown',e=>{
    if(busy||!image)return;const p=bounded(point(e));canvas.focus();
    if(space||panMode||e.button===1){e.preventDefault();canvas.setPointerCapture(e.pointerId);drag={kind:'pan',screen:{x:e.clientX,y:e.clientY},view:{...view}};return;}
    if(e.button!==0||!inImage(point(e)))return;e.preventDefault();canvas.setPointerCapture(e.pointerId);cursor=p;
    if(stage==='crop'){const handle=hitCrop(crop,p,image.width,image.height,10/view.scale);drag={kind:handle&&(!newCrop||handle!=='move')?'transform':'new',handle,start:p,crop:{...crop}};return;}
    if(tool==='smart'){smartPoint(p,e.shiftKey?0:aiLabel);return;}
    if(tool==='wand'){wand(p);return;}
    if(tool==='polygon'){if(path.length>2&&Math.hypot(p.x-path[0].x,p.y-path[0].y)<10/view.scale){finishPolygon();return;}path.push(p);draw();return;}
    if(tool==='lasso'){resetAI();path=[p];drag={kind:'lasso',last:p};return;}
    resetAI();remember();drag={kind:'brush',last:p};stroke(p,p);repaintMask();
  });
  canvas.addEventListener('pointermove',e=>{
    if(busy||!image)return;const raw=point(e),p=bounded(raw);cursor=p;
    if(drag?.kind==='pan'){view.x=drag.view.x+e.clientX-drag.screen.x;view.y=drag.view.y+e.clientY-drag.screen.y;draw();return;}
    if(drag?.kind==='new'){crop={x:Math.min(drag.start.x,p.x)/image.width,y:Math.min(drag.start.y,p.y)/image.height,width:Math.abs(p.x-drag.start.x)/image.width,height:Math.abs(p.y-drag.start.y)/image.height};updateFields();}
    if(drag?.kind==='transform'){crop=transformCrop(drag.crop,(p.x-drag.start.x)/image.width,(p.y-drag.start.y)/image.height,drag.handle,16/source.width,16/source.height);updateFields();}
    if(drag?.kind==='brush'){stroke(drag.last,p);drag.last=p;repaintMask();}
    if(drag?.kind==='lasso'&&Math.hypot(p.x-drag.last.x,p.y-drag.last.y)>2/view.scale){path.push(p);drag.last=p;}
    let cursorStyle=space||panMode?'grab':'crosshair';if(stage==='crop'&&!newCrop){const h=hitCrop(crop,raw,image.width,image.height,10/view.scale);cursorStyle=h==='move'?'move':h?({n:'ns-resize',s:'ns-resize',e:'ew-resize',w:'ew-resize',nw:'nwse-resize',se:'nwse-resize',ne:'nesw-resize',sw:'nesw-resize'}[h]):'crosshair';}canvas.style.cursor=cursorStyle;draw();
  });
  function endDrag(){if(!drag)return;const old=drag;drag=null;if(old.kind==='new'){if(crop.width*source.width<16||crop.height*source.height<16)crop=old.crop;newCrop=false;}if(old.kind==='new'||old.kind==='transform'){crop=snapCrop(crop,source.width,source.height);updateFields();}if(old.kind==='lasso')finishPolygon();draw();}
  canvas.addEventListener('pointerup',endDrag);canvas.addEventListener('pointercancel',()=>{drag=null;path=[];draw();});
  canvas.addEventListener('dblclick',e=>{if(stage==='mask'&&tool==='polygon'){e.preventDefault();finishPolygon();}});
  canvas.addEventListener('contextmenu',e=>{if(stage==='mask'&&tool==='smart'&&!busy){e.preventDefault();smartPoint(bounded(point(e)),0);}});
  canvas.addEventListener('wheel',e=>{e.preventDefault();const b=canvas.getBoundingClientRect();zoomAt(e.deltaY<0?1.15:1/1.15,e.clientX-b.left,e.clientY-b.top);},{passive:false});
  canvas.addEventListener('keydown',e=>{
    if(e.code==='Space'){e.preventDefault();space=true;canvas.style.cursor='grab';return;}if(busy)return;
    if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='z'){e.preventDefault();e.shiftKey?redoMask():undoMask();return;}
    if(e.key==='Escape'&&path.length){e.preventDefault();e.stopPropagation();path=[];draw();return;}
    if(e.key==='+'||e.key==='='){e.preventDefault();zoomAt(1.3);return;}if(e.key==='-'){e.preventDefault();zoomAt(1/1.3);return;}
    const delta={ArrowLeft:[-1,0],ArrowRight:[1,0],ArrowUp:[0,-1],ArrowDown:[0,1]}[e.key];
    if(delta){e.preventDefault();if(stage==='crop'){crop=transformCrop(crop,delta[0]*.01,delta[1]*.01,e.shiftKey?(delta[0]?'e':'s'):'move',16/source.width,16/source.height);updateFields();}else{cursor=cursor||{x:image.width/2,y:image.height/2};cursor=bounded({x:cursor.x+delta[0]*(e.shiftKey?20:5),y:cursor.y+delta[1]*(e.shiftKey?20:5)});}draw();}
    if(e.key==='Enter'){e.preventDefault();if(stage==='crop')zoom();else if(tool==='polygon')finishPolygon();else if(tool==='smart')smartPoint(cursor||{x:image.width/2,y:image.height/2},aiLabel);else if(['brush','eraser'].includes(tool)){remember();const p=cursor||{x:image.width/2,y:image.height/2};stroke(p,p);repaintMask();}}
  });
  window.addEventListener('keyup',e=>{if(e.code==='Space'){space=false;canvas.style.cursor='crosshair';}});window.addEventListener('blur',()=>{space=false;drag=null;});
  for(const k of ['x','y','width','height']){$('crop-'+k).addEventListener('input',()=>readBounds(false));$('crop-'+k).addEventListener('change',()=>readBounds(true));}
  for(const name of tools)$('region-'+name).onclick=()=>setTool(name);
  $('region-undo').onclick=undoMask;$('region-redo').onclick=redoMask;
  $('region-fill').onclick=()=>{if(busy)return;remember();resetAI();mc.fillStyle='white';mc.fillRect(0,0,mask.width,mask.height);repaintMask();};
  $('region-clear').onclick=()=>{if(busy)return;remember();resetAI();mc.fillStyle='black';mc.fillRect(0,0,mask.width,mask.height);repaintMask();};
  $('region-grow').onclick=()=>morphology(true);$('region-shrink').onclick=()=>morphology(false);$('region-fit-selection').onclick=fitSelection;$('region-finish-polygon').onclick=finishPolygon;
  $('region-operation').onchange=()=>{if(aiCandidates.length)applyAI();};
  $('region-brush-size').oninput=()=>{$('region-brush-value').value=$('region-brush-size').value;draw();};
  $('region-feather').oninput=()=>{feather=Number($('region-feather').value);$('region-feather-value').value=`${feather} px`;};
  $('region-tolerance').oninput=()=>{$('region-tolerance-value').value=$('region-tolerance').value;};
  function setAILabel(label){aiLabel=label;$('region-ai-include').classList.toggle('selected',label===1);$('region-ai-exclude').classList.toggle('selected',label===0);}
  $('region-ai-include').onclick=()=>setAILabel(1);$('region-ai-exclude').onclick=()=>setAILabel(0);
  $('region-ai-reset').onclick=()=>{if(busy)return;if(aiBase){remember();mc.drawImage(aiBase,0,0);}resetAI();repaintMask();};
  $('region-zoom-in').onclick=()=>zoomAt(1.3);$('region-zoom-out').onclick=()=>zoomAt(1/1.3);$('region-fit-view').onclick=fitView;
  $('region-pan').onclick=()=>{panMode=!panMode;zoomLabel();canvas.style.cursor=panMode?'grab':'crosshair';};
  $('region-new-crop').onclick=()=>{newCrop=true;canvas.style.cursor='crosshair';$('region-instructions').textContent='Drag a new rectangle anywhere. Then drag handles to resize it or drag inside to move it.';};
  $('region-zoom').onclick=zoom;$('region-paint-tool').onclick=()=>{if(stage==='crop')zoom();};$('region-crop-tool').onclick=()=>{if(stage!=='crop')backToCrop();};
  $('region-whole-image').onclick=()=>{crop={x:0,y:0,width:1,height:1};updateFields();zoom();};
  function close(){$('region-dialog').close();}
  $('close-region').onclick=close;$('cancel-region').onclick=close;
  $('region-dialog').addEventListener('close',()=>{version++;drag=null;space=false;path=[];api('/api/select-object/release',{method:'POST'}).catch(()=>{});});
  $('apply-region').onclick=async()=>{if(busy||stage!=='mask'||!hasMask)return;const ticket=++version;setBusy(true,'Saving the shape selection…');try{const region=await api('/api/edit-regions',{method:'POST',body:JSON.stringify({source_id:source.id,crop,mask:mask.toDataURL('image/png'),feather})});if(ticket!==version||!$('region-dialog').open)return;await onApply(region,source);close();}catch(e){toast(e.message,true);}finally{if(ticket===version)setBusy(false);}};

  return {async open(nextSource,existing){
    source=nextSource;crop=existing?.crop||{x:0,y:0,width:1,height:1};maskCrop=existing?{...crop}:null;
    feather=existing?.feather??16;$('region-feather').value=feather;$('region-feather-value').value=`${feather} px`;tool='brush';hasMask=false;maskBounds=null;undo=[];redo=[];path=[];panMode=false;space=false;drag=null;newCrop=!existing;resetAI();setAILabel(1);image=null;
    $('region-dialog').showModal();resizeCanvas();const ticket=++version;setBusy(true,'Opening the selection workspace…');
    try{const status=await api('/api/status');selectorReady=!!status.selector?.ready;$('region-selector-status').textContent=selectorReady?'Local object selection is ready. Refine its result with include/exclude clicks or manual tools.':'Object selector is missing. Run scripts/download_selector.py. Manual tools work immediately.';
      if(existing){const [next,saved]=await Promise.all([loadImage(imageUrl(existing.id)),loadImage(`/api/assets/${existing.id}/mask`)]);if(ticket!==version||!$('region-dialog').open)return;canvasImage(next);mask.width=image.width;mask.height=image.height;mc.drawImage(saved,0,0,mask.width,mask.height);maskCrop={...crop};stage='mask';repaintMask();setStage('mask');}
      else{const next=await loadImage(imageUrl(source.id));if(ticket!==version||!$('region-dialog').open)return;canvasImage(next);stage='crop';setStage('crop');}
      canvas.focus();
    }catch(e){toast(e.message,true);close();}finally{if(ticket===version)setBusy(false);}
  }};
}
