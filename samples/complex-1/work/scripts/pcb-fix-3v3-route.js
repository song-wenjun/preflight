const pcb=(await eda.dmt_Pcb.getAllPcbsInfo())[0];
const tab=await eda.dmt_EditorControl.openDocument(pcb.uuid);
if(!(await eda.dmt_EditorControl.waitForDocumentReady(tab,60000))) throw new Error('PCB not ready');
await eda.dmt_EditorControl.activateDocument(tab);
const yA=-842.453,yB=-1244.027,x0=1159.384;
// delete the bottom 3V3 track and the two test vias
const allL=await eda.pcb_PrimitiveLine.getAll();const la=Array.isArray(allL)?allL:[allL];
const delL=[];for(const l of la){if(!l)continue;if(l.getState_Net()!=='3V3')continue;const x1=l.getState_StartX(),y1=l.getState_StartY(),x2=l.getState_EndX(),y2=l.getState_EndY();if(Math.abs(x1-x0)<2&&Math.abs(x2-x0)<2&&((Math.abs(y1-yA)<2&&Math.abs(y2-yB)<2)||(Math.abs(y2-yA)<2&&Math.abs(y1-yB)<2)||(y1<=-840&&y1>=-1246&&y2<=-840&&y2>=-1246&&x1>x0-400&&x1<x0+400)))delL.push(l.getState_PrimitiveId());}
if(delL.length) await eda.pcb_PrimitiveLine.delete(delL);
const allV=await eda.pcb_PrimitiveVia.getAll();const va=Array.isArray(allV)?allV:[allV];const delV=[];for(const v of va){if(!v)continue;if(v.getState_Net()!=='3V3')continue;const x=v.getState_X(),y=v.getState_Y();if(Math.abs(x-x0)<3&&(Math.abs(y-yA)<3||Math.abs(y-yB)<3))delV.push(v.getState_PrimitiveId());}
if(delV.length) await eda.pcb_PrimitiveVia.delete(delV);
let created=[];let final=null;const tries=[];
async function check(){await new Promise(r=>eda.sys_Timer.setTimeoutTimer('c-'+Math.random(),600,r));try{await eda.pcb_PrimitivePour.rebuildAllCopperRegions();}catch(e){}await new Promise(r=>eda.sys_Timer.setTimeoutTimer('c2-'+Math.random(),800,r));await eda.pcb_Document.save();try{await eda.pcb_Drc.check(true,false,false)}catch(e){}await new Promise(r=>eda.sys_Timer.setTimeoutTimer('c3-'+Math.random(),1200,r));const d=await eda.pcb_Drc.getDrcResult();const rat=await eda.pcb_Document.getRatlines({limit:500});return {total:d?.totalCount,by:(d?.violations||[]).map(v=>v.errorType+':'+v.obj1Type+'-'+v.obj2Type),rats:rat?.total};}
for(const x of [1050,950,1250,1350,1100,1200,900,1400]){
 const l1=await eda.pcb_PrimitiveLine.create('3V3',1,x0,yA,x,yA,16,false);
 const l2=await eda.pcb_PrimitiveLine.create('3V3',1,x,yA,x,yB,16,false);
 const l3=await eda.pcb_PrimitiveLine.create('3V3',1,x,yB,x0,yB,16,false);
 created=[l1.getState_PrimitiveId(),l2.getState_PrimitiveId(),l3.getState_PrimitiveId()];
 const r=await check();tries.push({x,...r});
 if(r.total===0&&r.rats===0){final=x;break;}
 await eda.pcb_PrimitiveLine.delete(created);created=[];
}
if(final===null){
 const l=await eda.pcb_PrimitiveLine.create('3V3',1,x0,yA,x0,yB,16,false);created=[l.getState_PrimitiveId()];
 const r=await check();tries.push({restored:true,...r});
}
return {final,tries,deletedLines:delL.length,deletedVias:delV.length};
