const pcb=(await eda.dmt_Pcb.getAllPcbsInfo())[0];
const tabId=await eda.dmt_EditorControl.openDocument(pcb.uuid);
if(!(await eda.dmt_EditorControl.waitForDocumentReady(tabId,60000))) throw new Error('PCB not ready');
await eda.dmt_EditorControl.activateDocument(tabId);
const imp=await eda.pcb_Document.importChanges(undefined,true);
await new Promise(r=>eda.sys_Timer.setTimeoutTimer('imp-'+Math.random(),1500,r));
let outlineId=null;
try {
  const rect=eda.pcb_MathPolygon.createPolygon(['R',-200,0,4000,2800,0,0]);
  const o=await eda.pcb_PrimitivePolyline.create('',11,rect,10,true);
  outlineId=o&&o.getState_PrimitiveId?o.getState_PrimitiveId():String(o);
} catch(e) { return {imported:imp, outlineError:String(e)}; }
await eda.pcb_Document.save();
let job=await eda.pcb_Document.startAutoLayout();
let st=null,n=0;
for(let i=0;i<90;i++){
 await new Promise(r=>eda.sys_Timer.setTimeoutTimer('al-'+i+'-'+Math.random(),1000,r));n++;
 const s=await eda.pcb_Document.getAutoJobStatus(job.jobId);
 st=String(s?.state||s?.status?.state||s?.status||'').toLowerCase();
 if(st&&!['running','pending','queued','starting'].includes(st))break;
}
await eda.pcb_Document.save();
const ids=await eda.pcb_PrimitiveComponent.getAllPrimitiveId();
const arr=await eda.pcb_PrimitiveComponent.get(ids);
const summary=(Array.isArray(arr)?arr:[arr]).filter(Boolean).map(c=>({des:c.getState_Designator(),x:Math.round(c.getState_X()),y:Math.round(c.getState_Y()),rot:Math.round(c.getState_Rotation())})).sort((a,b)=>String(a.des).localeCompare(String(b.des)));
return {imported:imp,outlineId,layoutState:st,waited:n,summary};
