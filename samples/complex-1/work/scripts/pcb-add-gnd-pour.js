await eda.dmt_Project.waitForReady(undefined,60000).catch(e=>String(e));
await new Promise(r=>eda.sys_Timer.setTimeoutTimer('ready-'+Math.random(),2000,r));
const pcb=(await eda.dmt_Pcb.getAllPcbsInfo())[0];
if(!pcb) throw new Error('PCB list empty');
const tab=await eda.dmt_EditorControl.openDocument(pcb.uuid);
if(!(await eda.dmt_EditorControl.waitForDocumentReady(tab,60000))) throw new Error('PCB not ready');
await eda.dmt_EditorControl.activateDocument(tab);
let cleared=null;try{cleared=await eda.pcb_Document.clearRouting()}catch(e){cleared='ERR '+String(e);}
await new Promise(r=>eda.sys_Timer.setTimeoutTimer('clear-'+Math.random(),1000,r));
const created=[];
for(const layer of [1,2]){
  const poly=eda.pcb_MathPolygon.createPolygon(['R',-160,-40,3920,2720,0,0]);
  const pour=await eda.pcb_PrimitivePour.create('GND',layer,poly,'solid',false,'GND_POUR_'+layer,0,10,false);
  created.push({layer,id:pour&&pour.getState_PrimitiveId?pour.getState_PrimitiveId():String(pour)});
}
let rebuild=null;try{rebuild=await eda.pcb_PrimitivePour.rebuildAllCopperRegions()}catch(e){rebuild='ERR '+String(e);}
await new Promise(r=>eda.sys_Timer.setTimeoutTimer('pour-'+Math.random(),2000,r));
await eda.pcb_Document.save();
const rat=await eda.pcb_Document.getRatlines({limit:500});
const by={};for(const r of (rat?.items||[])){const n=r.net||'?';by[n]=(by[n]||0)+1;}
return {cleared,created,rebuild,ratTotal:rat?.total,by};
