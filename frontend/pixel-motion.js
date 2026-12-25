/* Twin Ripple: fine waves on the empty canvas, then a short handoff to the
   first real preview. Particle size stays fixed throughout image assembly. */
export function createSoftGather({canvas,stage,onChange=()=>{}}) {
  const ctx=canvas.getContext('2d'),grid=168;
  const media=matchMedia('(prefers-reduced-motion: reduce)');
  const hash=n=>{const x=Math.sin(n*127.1+311.7)*43758.5453;return x-Math.floor(x);};
  const palette=['#b58aff','#9b74fa','#d775ee','#fb83bc','#ff926c','#ffba67','#f7de78','#c2ee7a','#6de6a3','#45dbbb','#41d5f2','#69b5ff','#8196ff','#b9a0ff','#f07de0','#f4c38b'];
  const points=Array.from({length:grid*grid},(_,i)=>{
    const r=hash(i+4);
    return {r,r2:hash(i+739),r3:hash(i+1193),r4:hash(i+1709),phase:r*Math.PI*2,
      band:i%3,col:i%grid,row:Math.floor(i/grid),color:Math.min(15,Math.floor(r*16)),
      size:.72+hash(i+3519)*.47,alpha:.48+hash(i+4887)*.5};
  });
  const clamp=x=>Math.max(0,Math.min(1,x)),mix=(a,b,t)=>a+(b-a)*t,smooth=x=>{x=clamp(x);return x*x*(3-2*x);};
  let options={size:1.6,density:1,speed:1.4};
  let key=null,idle=false,done=false,queued=false,playing=true,frame=null,lastFrame=0,start=0,frozen=0,ticket=0,visible=true;
  let loading=null,requested=null,colors=null,picture=null,handStart=null,handProgress=0;
  function notify(){onChange({active:!!key&&!done,paused:!playing||media.matches,reduced:media.matches,mode:idle?'idle':'processing'});}
  function cancelFrame(){if(frame!==null)cancelAnimationFrame(frame);frame=null;}
  function elapsed(){return (playing?performance.now()-start:frozen)/1000;}
  function gatherProgress(t){if(queued||idle)return 0;const x=t%10;return x<1.5?0:x<5.5?smooth((x-1.5)/4):x<7?1:1-smooth((x-7)/3);}
  function finish(){cancelFrame();done=true;canvas.hidden=true;stage.classList.remove('gather-active');stage.classList.remove('pixel-idle');notify();}
  function schedule(){if(frame===null&&key&&!done&&playing&&!media.matches&&!document.hidden&&visible)frame=requestAnimationFrame(tick);}
  function draw(){
    if(!key||done)return;
    const rect=stage.getBoundingClientRect();visible=!!rect.width&&!!rect.height;
    if(!visible){cancelFrame();return;}
    const w=rect.width,h=rect.height,dpr=Math.min(devicePixelRatio||1,2);
    const bw=Math.round(w*dpr),bh=Math.round(h*dpr);
    if(canvas.width!==bw||canvas.height!==bh){canvas.width=bw;canvas.height=bh;}
    const t=elapsed()*options.speed,hand=handStart===null?0:clamp((performance.now()-handStart)/720);
    const fade=handStart===null?0:smooth((hand-.5)/.5),tint=handStart===null?0:smooth(hand/.75);
    const q=handStart===null?(media.matches&&!idle?.45:gatherProgress(t)):mix(handProgress,1,smooth(hand));
    ctx.setTransform(dpr,0,0,dpr,0,0);ctx.clearRect(0,0,w,h);ctx.globalAlpha=1-fade;ctx.fillStyle='#000';ctx.fillRect(0,0,w,h);
    const side=Math.min(w*.72,h*.78),abstract={x:(w-side)/2,y:(h-side)/2,w:side,h:side};
    let box=abstract;
    if(picture){const s=Math.min((w-20)/picture.width,(h-20)/picture.height),pw=picture.width*s,ph=picture.height*s,b=smooth(hand);box={x:mix(abstract.x,(w-pw)/2,b),y:mix(abstract.y,(h-ph)/2,b),w:mix(side,pw,b),h:mix(side,ph,b)};}
    const stride=idle?4:1;
    for(let i=0;i<points.length;i+=stride){
      const p=points[i];if(p.r4>options.density)continue;
      if(!idle&&q<.08&&p.r4>.28)continue;
      const u=(p.r+t*.016*(p.band===2?-.6:1)+10)%1,phase=u*Math.PI*2*1.35-t*.3,sign=p.band===0?-1:1;
      let sx=w*(-.08+1.16*u),sy=h*(.42+sign*.105*Math.sin(phase)+.022*Math.sin(phase*2+t*.15))+(p.r2+p.r3-1)*h*.035;
      let alpha=p.alpha;
      if(p.r3>.86){sx=w*(.025+.95*p.r)+Math.sin(t*.25+p.phase)*8;sy=h*(.05+.9*p.r2)+Math.cos(t*.22+p.phase)*6;alpha*=.37;}
      const f=smooth((q-p.r*.13)/.87),bend=Math.sin(f*Math.PI)*18;
      const tx=box.x+(p.col+.5)/grid*box.w,ty=box.y+(p.row+.5)/grid*box.h;
      const x=mix(sx,tx,f)+Math.sin(p.phase+f*2.2)*bend,y=mix(sy,ty,f)+Math.cos(p.phase+f*2.2)*bend*.6;
      ctx.fillStyle=colors&&tint>p.r4?colors[i]:palette[p.color];ctx.globalAlpha=mix(alpha,.92,f)*(1-fade);
      const size=Math.min(1.85,options.size*p.size);ctx.fillRect(x-size/2,y-size/2,size,size);
    }
    ctx.globalAlpha=1;
    if(handStart!==null&&hand>=1)finish();
  }
  function tick(now){frame=null;if(now-lastFrame>=33){lastFrame=now;draw();}schedule();}
  function stop(){
    cancelFrame();ticket++;if(loading){loading.onload=loading.onerror=null;loading=null;}
    key=null;idle=false;done=false;colors=null;picture=null;requested=null;handStart=null;canvas.hidden=true;
    stage.classList.remove('gather-active');stage.classList.remove('pixel-idle');notify();
  }
  function begin(id,isIdle,inQueue){
    stop();key=id;idle=isIdle;queued=inQueue;playing=true;done=false;visible=true;start=performance.now();lastFrame=0;frozen=0;
    canvas.hidden=false;stage.classList.add(isIdle?'pixel-idle':'gather-active');notify();draw();schedule();
  }
  function showIdle(){if(idle&&key){draw();schedule();return;}begin('idle-wave',true,false);}
  function startJob(id,{inQueue=false}={}){
    if(key===id&&!idle){if(queued!==inQueue){queued=inQueue;start=performance.now();frozen=0;}schedule();return;}
    begin(id,false,inQueue);
  }
  function reveal(id,url){
    if(key!==id||idle){stop();return;}
    if(done||requested||!url)return;
    requested=url;const token=++ticket,source=new Image();loading=source;
    source.onload=()=>{
      if(token!==ticket||key!==id||done)return;
      loading=null;if(media.matches||!playing||document.hidden){finish();return;}
      try{
        const sample=document.createElement('canvas');sample.width=grid;sample.height=grid;
        const sc=sample.getContext('2d',{willReadFrequently:true});sc.drawImage(source,0,0,grid,grid);
        const data=sc.getImageData(0,0,grid,grid).data;
        colors=Array.from({length:grid*grid},(_,i)=>`rgb(${data[i*4]},${data[i*4+1]},${data[i*4+2]})`);
        picture={width:source.naturalWidth,height:source.naturalHeight};handProgress=gatherProgress(elapsed()*options.speed);handStart=performance.now();draw();schedule();
      }catch{finish();}
    };
    source.onerror=()=>{if(token===ticket){loading=null;requested=null;}};source.src=url;
  }
  function toggleMotion(){if(!key||done||media.matches)return;playing=!playing;if(!playing){frozen=performance.now()-start;cancelFrame();if(handStart!==null)finish();}else{start=performance.now()-frozen;schedule();}notify();draw();}
  function setOptions(value){
    for(const [name,min,max] of [['size',.7,1.6],['density',.65,1],['speed',.4,1.4]])if(Number.isFinite(value?.[name]))options[name]=Math.max(min,Math.min(max,value[name]));
    draw();schedule();
  }
  new ResizeObserver(()=>{if(key&&!done){draw();schedule();}}).observe(stage);
  document.addEventListener('visibilitychange',()=>{if(document.hidden){cancelFrame();if(handStart!==null)finish();}else{draw();schedule();}});
  media.addEventListener('change',()=>{cancelFrame();if(media.matches&&handStart!==null)finish();else{draw();schedule();notify();}});
  return {start:startJob,idle:showIdle,reveal,stop,toggleMotion,setOptions};
}
