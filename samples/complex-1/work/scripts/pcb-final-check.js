const pcb=(await eda.dmt_Pcb.getAllPcbsInfo())[0];
const tab=await eda.dmt_EditorControl.openDocument(pcb.uuid);
if(!(await eda.dmt_EditorControl.waitForDocumentReady(tab,60000))) throw new Error('PCB not ready');
await eda.dmt_EditorControl.activateDocument(tab);
await new Promise(r=>eda.sys_Timer.setTimeoutTimer('chk-'+Math.random(),1000,r));
let drc=null;try{await eda.pcb_Drc.check(true,false,false)}catch(e){}
await new Promise(r=>eda.sys_Timer.setTimeoutTimer('drc-'+Math.random(),1500,r));
try{drc=await eda.pcb_Drc.getDrcResult()}catch(e){}
const rat=await eda.pcb_Document.getRatlines({limit:500});
const byType={};for(const v of (drc?.violations||[])){byType[v.errorType]=(byType[v.errorType]||0)+1;}
const vpreview=(drc?.violations||[]).slice(0,20).map(v=>({type:v.errorType,rule:v.ruleName,pos:v.position,expl:v.explanation}));
const rats=(rat?.items||[]).map(r=>({net:r.net,start:r.start,end:r.end,length:r.length}));
const lines=await eda.pcb_PrimitiveLine.getAllPrimitiveId();
const vias=await eda.pcb_PrimitiveVia.getAllPrimitiveId();
return {drcState:drc?.state,total:drc?.totalCount,byType,vpreview,ratTotal:rat?.total,rats,tracks:lines?.length,vias:vias?.length};
