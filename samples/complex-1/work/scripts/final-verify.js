const pcb=(await eda.dmt_Pcb.getAllPcbsInfo())[0];
const tab=await eda.dmt_EditorControl.openDocument(pcb.uuid);
if(!(await eda.dmt_EditorControl.waitForDocumentReady(tab,60000))) throw new Error('PCB not ready');
await eda.dmt_EditorControl.activateDocument(tab);
try{await eda.pcb_Drc.check(true,false,false)}catch(e){}
await new Promise(r=>eda.sys_Timer.setTimeoutTimer('fv1-'+Math.random(),1500,r));
let drc=null;try{drc=await eda.pcb_Drc.getDrcResult()}catch(e){}
const rat=await eda.pcb_Document.getRatlines({limit:500});
const lineIds=await eda.pcb_PrimitiveLine.getAllPrimitiveId();
const viaIds=await eda.pcb_PrimitiveVia.getAllPrimitiveId();
const compIds=await eda.pcb_PrimitiveComponent.getAllPrimitiveId();
await eda.pcb_Document.zoomToBoardOutline();
await new Promise(r=>eda.sys_Timer.setTimeoutTimer('fv2-'+Math.random(),2000,r));
const img=await eda.dmt_EditorControl.getCurrentRenderedAreaImage(tab);
const b64=img?await new Promise((resolve,reject)=>{const fr=new FileReader();fr.onload=()=>resolve(String(fr.result).split(',')[1]||'');fr.onerror=()=>reject(fr.error);fr.readAsDataURL(img);}):null;
const byType={};for(const v of (drc?.violations||[])){byType[v.errorType]=(byType[v.errorType]||0)+1;}
const pours=await eda.pcb_PrimitivePour.getAllPrimitiveId();
return {components:compIds?.length,tracks:lineIds?.length,vias:viaIds?.length,pours:pours?.length,drcState:drc?.state,drcTotal:drc?.totalCount,drcByType:byType,ratlines:rat?.total,b64,imgSize:img&&img.size};
