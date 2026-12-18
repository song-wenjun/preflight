const pcb=(await eda.dmt_Pcb.getAllPcbsInfo())[0];
const tab=await eda.dmt_EditorControl.openDocument(pcb.uuid);
if(!(await eda.dmt_EditorControl.waitForDocumentReady(tab,60000))) throw new Error('pcb not ready');
await eda.dmt_EditorControl.activateDocument(tab);
const z=await eda.pcb_Document.zoomToBoardOutline();
await new Promise(r=>eda.sys_Timer.setTimeoutTimer('shot-'+Math.random(),2000,r));
const img=await eda.dmt_EditorControl.getCurrentRenderedAreaImage(tab);
const b64=img?await new Promise((resolve,reject)=>{const fr=new FileReader();fr.onload=()=>resolve(String(fr.result).split(',')[1]||'');fr.onerror=()=>reject(fr.error);fr.readAsDataURL(img);}):null;
let outlineInfo=null;
try{const ids=await eda.pcb_PrimitivePolyline.getAllPrimitiveId();const arr=await eda.pcb_PrimitivePolyline.get(ids);outlineInfo=(Array.isArray(arr)?arr:[arr]).map(o=>({id:o.getState_PrimitiveId?.(),layer:o.getState_Layer?.(),state:o.getState?.()}));}catch(e){outlineInfo='ERR '+String(e);}
return {b64,size:img&&img.size,type:img&&img.type,zoomed:z,outlineInfo};
