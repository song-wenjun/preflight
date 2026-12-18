const pcb=(await eda.dmt_Pcb.getAllPcbsInfo())[0];
const tab=await eda.dmt_EditorControl.openDocument(pcb.uuid);
if(!(await eda.dmt_EditorControl.waitForDocumentReady(tab,60000))) throw new Error('PCB not ready');
await eda.dmt_EditorControl.activateDocument(tab);
const job=await eda.pcb_Document.startAutoRouting({optimization:1,existingPrimitiveMode:'remove'});
let st=null,n=0;
for(let i=0;i<300;i++){
 await new Promise(r=>eda.sys_Timer.setTimeoutTimer('rt-'+i+'-'+Math.random(),1000,r));n++;
 const s=await eda.pcb_Document.getAutoJobStatus(job.jobId);
 st=String(s?.state||s?.status?.state||s?.status||'').toLowerCase();
 if(st&&!['running','pending','queued','starting'].includes(st))break;
}
await eda.pcb_Document.save();
await new Promise(r=>eda.sys_Timer.setTimeoutTimer('save-'+Math.random(),1000,r));
const lines=await eda.pcb_PrimitiveLine.getAllPrimitiveId();
const vias=await eda.pcb_PrimitiveVia.getAllPrimitiveId();
const rat=await eda.pcb_Document.getRatlines({limit:200});
let drc=null;try{await eda.pcb_Drc.check(true,false,false)}catch(e){}
await new Promise(r=>eda.sys_Timer.setTimeoutTimer('drc-'+Math.random(),1500,r));
try{drc=await eda.pcb_Drc.getDrcResult()}catch(e){}
return {routeState:st,waited:n,tracks:lines?.length,vias:vias?.length,ratlines:rat?.total,drcState:drc?.state,drcTotal:drc?.totalCount,drc:drc&&{errors:drc.errors,summary:drc.summary}};
