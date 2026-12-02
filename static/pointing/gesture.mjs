// Geometry and hold timer are independent of MediaPipe, so they can be tested.
const angle=(a,b,c)=>{
  const u=[a.x-b.x,a.y-b.y],v=[c.x-b.x,c.y-b.y];
  const d=Math.hypot(...u)*Math.hypot(...v);
  return d ? Math.acos(Math.max(-1,Math.min(1,(u[0]*v[0]+u[1]*v[1])/d)))*180/Math.PI : 0;
};
const dist=(a,b)=>Math.hypot(a.x-b.x,a.y-b.y);
export function pointingTip(landmarks,width,height,strict=true){
  if(!landmarks||landmarks.length!==21)return null;
  const p=landmarks.map(v=>({x:v.x*width,y:v.y*height}));
  const straight=angle(p[5],p[6],p[7])>150 && angle(p[6],p[7],p[8])>145;
  const extended=dist(p[8],p[0])>dist(p[6],p[0])*1.1;
  const folded=[9,13,17].filter(i=>angle(p[i],p[i+1],p[i+2])<145 || dist(p[i+3],p[0])<dist(p[i+1],p[0])*1.1).length;
  if(!straight||!extended||(strict&&folded<2))return null;
  return {x:landmarks[8].x,y:landmarks[8].y};
}
export class HoldGate {
  constructor({holdMs=1500,tolerance=.06,releaseMs=500,maxGapMs=350}={}){Object.assign(this,{holdMs,tolerance,releaseMs,maxGapMs});this.reset();}
  reset(){this.anchor=null;this.start=null;this.last=null;this.latched=false;this.releaseStart=null;}
  update(point,now,aspect=1){
    if(!point){
      this.anchor=null;this.start=null;this.last=null;
      if(this.latched){this.releaseStart??=now;if(now-this.releaseStart>=this.releaseMs)this.latched=false;}
      return {state:this.latched?'captured':'idle',progress:0,capture:false};
    }
    this.releaseStart=null;
    if(this.latched)return {state:'captured',progress:1,capture:false};
    const moved=this.anchor&&Math.hypot((point.x-this.anchor.x)*aspect,point.y-this.anchor.y)/Math.hypot(aspect,1)>this.tolerance;
    if(!this.anchor||moved||this.last!==null&&now-this.last>this.maxGapMs){this.anchor={...point};this.start=now;}
    this.last=now;
    const progress=Math.min(1,(now-this.start)/this.holdMs);
    if(progress===1){this.latched=true;return {state:'captured',progress:1,capture:true};}
    return {state:moved?'moved':'holding',progress,capture:false};
  }
}
