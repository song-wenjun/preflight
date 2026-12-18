const pcb=(await eda.dmt_Pcb.getAllPcbsInfo())[0];
const tab=await eda.dmt_EditorControl.openDocument(pcb.uuid);
if(!(await eda.dmt_EditorControl.waitForDocumentReady(tab,60000))) throw new Error('PCB not ready');
await eda.dmt_EditorControl.activateDocument(tab);
await eda.pcb_PrimitiveLine.delete(['2693d45768f1d33a']);
await eda.pcb_PrimitiveVia.create('3V3',1159.384,-842.453,12,24);
await eda.pcb_PrimitiveVia.create('3V3',1159.384,-1244.027,12,24);
await eda.pcb_PrimitiveLine.create('3V3',2,1159.384,-842.453,1159.384,-1244.027,16,false);
await new Promise(r=>eda.sys_Timer.setTimeoutTimer('f3v3-'+Math.random(),1000,r));
try{await eda.pcb_PrimitivePour.rebuildAllCopperRegions();}catch(e){}
await new Promise(r=>eda.sys_Timer.setTimeoutTimer('f3v3b-'+Math.random(),1500,r));
await eda.pcb_Document.save();
let drc=null;try{await eda.pcb_Drc.check(true,false,false)}catch(e){}
await new Promise(r=>eda.sys_Timer.setTimeoutTimer('f3v3c-'+Math.random(),1500,r));
try{drc=await eda.pcb_Drc.getDrcResult()}catch(e){}
const rat=await eda.pcb_Document.getRatlines({limit:500});
const byType={};for(const v of (drc?.violations||[])){byType[v.errorType]=(byType[v.errorType]||0)+1;}
return {drcState:drc?.state,total:drc?.totalCount,byType,ratTotal:rat?.total,violations:(drc?.violations||[]).map(v=>({type:v.errorType,rule:v.ruleName,pos:v.position,obj1Type:v.obj1Type,obj2Type:v.obj2Type}))};
