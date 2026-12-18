const pcb=(await eda.dmt_Pcb.getAllPcbsInfo())[0];
const tab=await eda.dmt_EditorControl.openDocument(pcb.uuid);
if(!(await eda.dmt_EditorControl.waitForDocumentReady(tab,60000))) throw new Error('PCB not ready');
await eda.dmt_EditorControl.activateDocument(tab);
await eda.pcb_PrimitiveLine.delete(['49c82a332892e081','28aa5de74965badb','309e65ae83461fce']);
await eda.pcb_PrimitiveVia.delete(['77e780c215735742','aec8e23f05a1cd02']);
await eda.pcb_PrimitiveLine.create('VBUS',1,1303.1211,-320.7679,1303.1211,-300,20,false);
await eda.pcb_PrimitiveLine.create('VBUS',1,1492.1021,-320.7614,1492.1021,-300,20,false);
await eda.pcb_PrimitiveVia.create('VBUS',1303.1211,-300,12,24);
await eda.pcb_PrimitiveVia.create('VBUS',1492.1021,-300,12,24);
await eda.pcb_PrimitiveLine.create('VBUS',2,1303.1211,-300,1492.1021,-300,20,false);
await new Promise(r=>eda.sys_Timer.setTimeoutTimer('fix3-'+Math.random(),1000,r));
try{await eda.pcb_PrimitivePour.rebuildAllCopperRegions();}catch(e){}
await new Promise(r=>eda.sys_Timer.setTimeoutTimer('fix3b-'+Math.random(),1500,r));
await eda.pcb_Document.save();
let drc=null;try{await eda.pcb_Drc.check(true,false,false)}catch(e){}
await new Promise(r=>eda.sys_Timer.setTimeoutTimer('fix3c-'+Math.random(),1500,r));
try{drc=await eda.pcb_Drc.getDrcResult()}catch(e){}
const rat=await eda.pcb_Document.getRatlines({limit:500});
const byType={};for(const v of (drc?.violations||[])){byType[v.errorType]=(byType[v.errorType]||0)+1;}
return {drcState:drc?.state,total:drc?.totalCount,byType,ratTotal:rat?.total,violations:(drc?.violations||[]).map(v=>({type:v.errorType,rule:v.ruleName,pos:v.position,obj1Type:v.obj1Type,obj2Type:v.obj2Type}))};
