export const APPEARANCE_KEY='imaige-appearance';
export const SCHEMES=[
  {id:'plum',name:'Original Plum',hue:272,warm:21},
  {id:'mint',name:'Mint Arcade',hue:163,warm:27},
  {id:'lavender',name:'Lavender Day',hue:249,warm:30},
  {id:'peach',name:'Peach Garden',hue:25,warm:151},
  {id:'blue',name:'Blue Hour',hue:213,warm:35},
];
export const DEFAULT_APPEARANCE={scheme:'plum',mode:'dark',motion:{size:1.6,density:1,speed:1.4}};
export function normalizeAppearance(value){
  const finite=(v,min,max,fallback)=>typeof v==='number'&&Number.isFinite(v)?Math.max(min,Math.min(max,v)):fallback;
  return {scheme:SCHEMES.some(s=>s.id===value?.scheme)?value.scheme:'plum',mode:value?.mode==='light'?'light':'dark',
    motion:{size:finite(value?.motion?.size,.7,1.6,1.6),density:finite(value?.motion?.density,.65,1,1),speed:finite(value?.motion?.speed,.4,1.4,1.4)}};
}
export function loadAppearance(storage){
  try{return normalizeAppearance(JSON.parse(storage.getItem(APPEARANCE_KEY)||'null'));}catch{return normalizeAppearance(null);}
}
export function initAppearance({onMotionChange=()=>{}}={}){
  const $=id=>document.getElementById(id);
  let state;try{state=loadAppearance(localStorage);}catch{state=normalizeAppearance(null);}
  $('scheme-options').innerHTML=SCHEMES.map(s=>`<button type="button" data-scheme="${s.id}" aria-pressed="false"><span class="scheme-swatches" aria-hidden="true" style="--swatch-h:${s.hue};--swatch-w:${s.warm}"><i></i><i></i><i></i></span><span>${s.name}</span></button>`).join('');
  function apply({save=false}={}){
    state=normalizeAppearance(state);document.documentElement.dataset.scheme=state.scheme;document.documentElement.dataset.mode=state.mode;
    for(const b of document.querySelectorAll('[data-appearance-mode]'))b.setAttribute('aria-pressed',String(b.dataset.appearanceMode===state.mode));
    for(const b of $('scheme-options').querySelectorAll('[data-scheme]'))b.setAttribute('aria-pressed',String(b.dataset.scheme===state.scheme));
    for(const name of ['size','density','speed'])$(`particle-${name}`).value=state.motion[name];
    $('particle-size-output').value=`${state.motion.size.toFixed(2)} px`;$('particle-density-output').value=`${Math.round(state.motion.density*100)}%`;$('particle-speed-output').value=`${state.motion.speed.toFixed(1)}×`;
    const scheme=SCHEMES.find(s=>s.id===state.scheme);$('appearance-button').title=`Appearance · ${scheme.name} · ${state.mode}`;
    const meta=document.querySelector('meta[name="theme-color"]');if(meta)meta.content=getComputedStyle(document.documentElement).backgroundColor;
    onMotionChange({...state.motion});if(save)try{localStorage.setItem(APPEARANCE_KEY,JSON.stringify(state));}catch{}
  }
  $('appearance-button').onclick=()=>$('appearance-dialog').showModal();$('appearance-done').onclick=()=>$('appearance-dialog').close();
  for(const b of document.querySelectorAll('[data-appearance-mode]'))b.onclick=()=>{state.mode=b.dataset.appearanceMode;apply({save:true});};
  $('scheme-options').onclick=e=>{const b=e.target.closest('[data-scheme]');if(b){state.scheme=b.dataset.scheme;apply({save:true});}};
  for(const name of ['size','density','speed'])$(`particle-${name}`).oninput=e=>{state.motion[name]=Number(e.target.value);apply({save:true});};
  window.addEventListener('storage',e=>{if(e.key===APPEARANCE_KEY){try{state=normalizeAppearance(JSON.parse(e.newValue));}catch{state=normalizeAppearance(null);}apply();}});
  apply();return {get value(){return normalizeAppearance(state);}};
}
