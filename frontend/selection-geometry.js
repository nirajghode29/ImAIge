export const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));

export function cropHandles(crop, width, height) {
  const x=crop.x*width,y=crop.y*height,w=crop.width*width,h=crop.height*height;
  return {nw:[x,y],n:[x+w/2,y],ne:[x+w,y],e:[x+w,y+h/2],se:[x+w,y+h],s:[x+w/2,y+h],sw:[x,y+h],w:[x,y+h/2]};
}

export function hitCrop(crop, point, width, height, tolerance) {
  for (const [handle,[x,y]] of Object.entries(cropHandles(crop,width,height)))
    if(Math.abs(point.x-x)<=tolerance&&Math.abs(point.y-y)<=tolerance)return handle;
  const x=point.x/width,y=point.y/height;
  return x>=crop.x&&x<=crop.x+crop.width&&y>=crop.y&&y<=crop.y+crop.height?'move':null;
}

export function transformCrop(crop, dx, dy, handle, minWidth, minHeight) {
  if(handle==='move')return {...crop,x:clamp(crop.x+dx,0,1-crop.width),y:clamp(crop.y+dy,0,1-crop.height)};
  let l=crop.x,t=crop.y,r=l+crop.width,b=t+crop.height;
  if(handle.includes('w'))l=clamp(l+dx,0,r-minWidth);
  if(handle.includes('e'))r=clamp(r+dx,l+minWidth,1);
  if(handle.includes('n'))t=clamp(t+dy,0,b-minHeight);
  if(handle.includes('s'))b=clamp(b+dy,t+minHeight,1);
  return {x:l,y:t,width:r-l,height:b-t};
}

export function snapCrop(crop,width,height) {
  const w=clamp(Math.round(crop.width*width),16,width),h=clamp(Math.round(crop.height*height),16,height);
  const x=clamp(Math.round(crop.x*width),0,width-w),y=clamp(Math.round(crop.y*height),0,height-h);
  return {x:x/width,y:y/height,width:w/width,height:h/height};
}

export function fitSelectionCrop(box, maskCrop, maskWidth, maskHeight, sourceWidth, sourceHeight) {
  let l=(maskCrop.x+box[0]/maskWidth*maskCrop.width)*sourceWidth;
  let t=(maskCrop.y+box[1]/maskHeight*maskCrop.height)*sourceHeight;
  let r=(maskCrop.x+box[2]/maskWidth*maskCrop.width)*sourceWidth;
  let b=(maskCrop.y+box[3]/maskHeight*maskCrop.height)*sourceHeight;
  const pad=Math.max(16,Math.max(r-l,b-t)*.15);
  l=Math.max(0,l-pad);r=Math.min(sourceWidth,r+pad);t=Math.max(0,t-pad);b=Math.min(sourceHeight,b+pad);
  let w=Math.max(16,r-l),h=Math.max(16,b-t);
  if(w/h>4)h=w/4;if(h/w>4)w=h/4;
  w=Math.min(w,sourceWidth);h=Math.min(h,sourceHeight);
  l=clamp((l+r-w)/2,0,sourceWidth-w);t=clamp((t+b-h)/2,0,sourceHeight-h);
  return {x:l/sourceWidth,y:t/sourceHeight,width:w/sourceWidth,height:h/sourceHeight};
}
