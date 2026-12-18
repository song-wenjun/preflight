const pcb=(await eda.dmt_Pcb.getAllPcbsInfo())[0];
const tab=await eda.dmt_EditorControl.openDocument(pcb.uuid);
if(!(await eda.dmt_EditorControl.waitForDocumentReady(tab,60000))) throw new Error('PCB not ready');
await eda.dmt_EditorControl.activateDocument(tab);
let cleared=null;try{cleared=await eda.pcb_Document.clearRouting();}catch(e){cleared='ERR '+String(e);}
await new Promise(r=>eda.sys_Timer.setTimeoutTimer('clr-'+Math.random(),1000,r));
const job=await eda.pcb_Document.startAutoRouting({
  optimization:2,
  existingPrimitiveMode:'keep',
  engineConfig:{
    layers:[{id:1,dir:'V'},{id:2,dir:'H'}],
    classes:[{name:'PWR',nets:['VBUS','BAT_P','BAT_N','3V3','GND'],width:16,priority:20}]
  }
});
let s=null,st='',n=0;
for(let i=0;i<180;i++){
  await new Promise(r=>eda.sys_Timer.setTimeoutTimer('rr-'+i+'-'+Math.random(),1000,r));n++;
  s=await eda.pcb_Document.getAutoJobStatus(job.jobId);
  st=String(s?.state||s?.status?.state||s?.status||'').toLowerCase();
  if(st&&!['running','pending','queued','starting'].includes(st))break;
}
await new Promise(r=>eda.sys_Timer.setTimeoutTimer('rr2-'+Math.random(),1000,r));
await eda.pcb_Document.save();
let drc=null;try{await eda.pcb_Drc.check(true,false,false)}catch(e){}
await new Promise(r=>eda.sys_Timer.setTimeoutTimer('rr3-'+Math.random(),1500,r));
try{drc=await eda.pcb_Drc.getDrcResult()}catch(e){}
const rat=await eda.pcb_Document.getRatlines({limit:500});
const byType={};for(const v of (drc?.violations||[])){byType[v.errorType]=(byType[v.errorType]||0)+1;}
const lines=await eda.pcb_PrimitiveLine.getAllPrimitiveId();const vias=await eda.pcb_PrimitiveVia.getAllPrimitiveId();
return {cleared,jobId:job.jobId,state:st,waited:n,tracks:lines?.length,vias:vias?.length,drcState:drc?.state,total:drc?.totalCount,byType,ratTotal:rat?.total,violations:(drc?.violations||[]).map(v=>({type:v.errorType,pos:v.position,obj1Type:v.obj1Type,obj2Type:v.obj2Type}))};
