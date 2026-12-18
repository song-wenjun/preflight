const pcb=(await eda.dmt_Pcb.getAllPcbsInfo())[0];
const tab=await eda.dmt_EditorControl.openDocument(pcb.uuid);
if(!(await eda.dmt_EditorControl.waitForDocumentReady(tab,60000))) throw new Error('PCB not ready');
await eda.dmt_EditorControl.activateDocument(tab);
const imp=await eda.pcb_Document.importChanges(undefined,true);
await new Promise(r=>eda.sys_Timer.setTimeoutTimer('sync-'+Math.random(),2000,r));
await eda.pcb_Document.save();
await new Promise(r=>eda.sys_Timer.setTimeoutTimer('sync2-'+Math.random(),1000,r));
let drc=null;try{await eda.pcb_Drc.check(true,false,false)}catch(e){}
await new Promise(r=>eda.sys_Timer.setTimeoutTimer('sync3-'+Math.random(),1500,r));
try{drc=await eda.pcb_Drc.getDrcResult()}catch(e){}
const rat=await eda.pcb_Document.getRatlines({limit:500});
const byType={};for(const v of (drc?.violations||[])){byType[v.errorType]=(byType[v.errorType]||0)+1;}
return {imported:imp,drcState:drc?.state,total:drc?.totalCount,byType,ratTotal:rat?.total};
