const pcb=(await eda.dmt_Pcb.getAllPcbsInfo())[0];
const tab=await eda.dmt_EditorControl.openDocument(pcb.uuid);
if(!(await eda.dmt_EditorControl.waitForDocumentReady(tab,60000))) throw new Error('PCB not ready');
await eda.dmt_EditorControl.activateDocument(tab);
const job=await eda.pcb_Document.startAutoRouting({
  optimization:2,
  existingPrimitiveMode:'keep',
  engineConfig:{
    layers:[{id:1,dir:'V'},{id:2,dir:'H'}],
    classes:[{name:'PWR',nets:['VBUS','BAT_P','BAT_N','3V3','GND'],width:16,priority:20}]
  }
});
let s=null,st='',n=0;
for(let i=0;i<420;i++){
  await new Promise(r=>eda.sys_Timer.setTimeoutTimer('rt2-'+i+'-'+Math.random(),1000,r));n++;
  s=await eda.pcb_Document.getAutoJobStatus(job.jobId);
  st=String(s?.state||s?.status?.state||s?.status||'').toLowerCase();
  if(st&&!['running','pending','queued','starting'].includes(st))break;
}
await eda.pcb_Document.save();
const rat=await eda.pcb_Document.getRatlines({limit:500});
const lines=await eda.pcb_PrimitiveLine.getAllPrimitiveId();
const vias=await eda.pcb_PrimitiveVia.getAllPrimitiveId();
return {jobId:job.jobId,state:st,waited:n,status:s,tracks:lines?.length,vias:vias?.length,ratTotal:rat?.total};
