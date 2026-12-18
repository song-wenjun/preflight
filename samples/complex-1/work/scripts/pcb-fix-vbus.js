const pcb=(await eda.dmt_Pcb.getAllPcbsInfo())[0];
const tab=await eda.dmt_EditorControl.openDocument(pcb.uuid);
if(!(await eda.dmt_EditorControl.waitForDocumentReady(tab,60000))) throw new Error('PCB not ready');
await eda.dmt_EditorControl.activateDocument(tab);
const line=await eda.pcb_PrimitiveLine.create('VBUS',2,1303.1211,-320.7679,1492.1021,-320.7614,20,false);
await new Promise(r=>eda.sys_Timer.setTimeoutTimer('fix-'+Math.random(),800,r));
try{await eda.pcb_PrimitivePour.rebuildAllCopperRegions();}catch(e){}
await new Promise(r=>eda.sys_Timer.setTimeoutTimer('fix2-'+Math.random(),1500,r));
await eda.pcb_Document.save();
let drc=null;try{await eda.pcb_Drc.check(true,false,false)}catch(e){}
await new Promise(r=>eda.sys_Timer.setTimeoutTimer('fix3-'+Math.random(),1500,r));
try{drc=await eda.pcb_Drc.getDrcResult()}catch(e){}
const byType={};for(const v of (drc?.violations||[])){byType[v.errorType]=(byType[v.errorType]||0)+1;}
const rat=await eda.pcb_Document.getRatlines({limit:500});
return {lineId:line.getState_PrimitiveId(),drcState:drc?.state,total:drc?.totalCount,byType,ratTotal:rat?.total,violations:(drc?.violations||[]).map(v=>({type:v.errorType,rule:v.ruleName,pos:v.position,obj1:v.obj1,obj1Type:v.obj1Type,obj2:v.obj2,obj2Type:v.obj2Type}))};
