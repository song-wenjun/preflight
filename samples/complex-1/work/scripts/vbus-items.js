const lines=await eda.pcb_PrimitiveLine.getAll();const arr=Array.isArray(lines)?lines:[lines];
const near=[];
for(const l of arr){if(!l)continue;const n=l.getState_Net();const x1=l.getState_StartX(),y1=l.getState_StartY(),x2=l.getState_EndX(),y2=l.getState_EndY();if(n==='VBUS'&&Math.min(x1,x2)<1600&&Math.max(x1,x2)>1200&&Math.min(y1,y2)<-280&&Math.max(y1,y2)>-360)near.push({id:l.getState_PrimitiveId(),net:n,layer:l.getState_Layer(),x1,y1,x2,y2,w:l.getState_LineWidth()});}
const vias=await eda.pcb_PrimitiveVia.getAll();const va=Array.isArray(vias)?vias:[vias];const nv=[];for(const v of va){if(!v)continue;const x=v.getState_X(),y=v.getState_Y();if(v.getState_Net()==='VBUS'&&x>1180&&x<1620&&y>-360&&y<-280)nv.push({id:v.getState_PrimitiveId(),x,y,hd:v.getState_HoleDiameter(),d:v.getState_Diameter()});}
// endpoints of the 3V3 track crossing the OLED slot, and any vias there
const t=await eda.pcb_PrimitiveLine.get(['2693d45768f1d33a']);const tl=Array.isArray(t)?t[0]:t;
const endpoints=[];if(tl){for(const [x,y] of [[tl.getState_StartX(),tl.getState_StartY()],[tl.getState_EndX(),tl.getState_EndY()]]){let nearby=[];for(const v of va){if(!v)continue;if(Math.abs(v.getState_X()-x)<30&&Math.abs(v.getState_Y()-y)<30)nearby.push({id:v.getState_PrimitiveId(),net:v.getState_Net(),x:v.getState_X(),y:v.getState_Y()});}endpoints.push({x,y,nearby});}}
return {near,nv,endpoints};
