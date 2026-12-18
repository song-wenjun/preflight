const lines=await eda.pcb_PrimitiveLine.getAll();
const arr=Array.isArray(lines)?lines:[lines];
const nearLines=[];
for(const l of arr){if(!l)continue;const x1=l.getState_StartX(),y1=l.getState_StartY(),x2=l.getState_EndX(),y2=l.getState_EndY();if(Math.min(x1,x2)<1600&&Math.max(x1,x2)>1200&&Math.min(y1,y2)<-290&&Math.max(y1,y2)>-360)nearLines.push({id:l.getState_PrimitiveId(),net:l.getState_Net(),layer:l.getState_Layer(),x1,y1,x2,y2,w:l.getState_LineWidth()});}
const vias=await eda.pcb_PrimitiveVia.getAll();const va=Array.isArray(vias)?vias:[vias];const nearVias=[];for(const v of va){if(!v)continue;const x=v.getState_X(),y=v.getState_Y();if(x>1180&&x<1620&&y>-360&&y<-280)nearVias.push({id:v.getState_PrimitiveId(),net:v.getState_Net(),x,y,hd:v.getState_HoleDiameter(),d:v.getState_Diameter()});}
return {lineCount:arr.length,nearLines,nearVias};
