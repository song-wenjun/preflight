const pcb=(await eda.dmt_Pcb.getAllPcbsInfo())[0];
const tab=await eda.dmt_EditorControl.openDocument(pcb.uuid);
if(!(await eda.dmt_EditorControl.waitForDocumentReady(tab,60000))) throw new Error('PCB not ready');
await eda.dmt_EditorControl.activateDocument(tab);
const errs=[];
// delete GND vias sitting too close to USB-C locating holes
try{
 const vias=await eda.pcb_PrimitiveVia.getAll();const va=Array.isArray(vias)?vias:[vias];
 for(const v of va){if(!v)continue;if(v.getState_Net()!=='GND')continue;const x=v.getState_X(),y=v.getState_Y();if((Math.abs(x-1560.958)<25&&Math.abs(y+326.706)<25)||(Math.abs(x-1234.187)<25&&Math.abs(y+328.6745)<25)){const r=await eda.pcb_PrimitiveVia.delete([v.getState_PrimitiveId()]);}}
}catch(e){errs.push('gndvia '+String(e));}
// BAT_P track around the holder slot on the left
try{
 await eda.pcb_PrimitiveLine.delete(['d938918d7dd2b195']);
 await eda.pcb_PrimitiveLine.create('BAT_P',1,852.298,-1732.215,300,-1732.215,16,false);
 await eda.pcb_PrimitiveLine.create('BAT_P',1,300,-1732.215,300,-2222.3715,16,false);
 await eda.pcb_PrimitiveLine.create('BAT_P',1,300,-2222.3715,362.1415,-2222.3715,16,false);
}catch(e){errs.push('batp '+String(e));}
// VBUS: connect both USB-C power pads via short stubs to vias and a bottom link
try{
 await eda.pcb_PrimitiveLine.create('VBUS',1,1303.1211,-320.7679,1303.1211,-300,20,false);
 await eda.pcb_PrimitiveLine.create('VBUS',1,1492.1021,-320.7614,1492.1021,-300,20,false);
 await eda.pcb_PrimitiveVia.create('VBUS',1303.1211,-300,12,24);
 await eda.pcb_PrimitiveVia.create('VBUS',1492.1021,-300,12,24);
 await eda.pcb_PrimitiveLine.create('VBUS',2,1303.1211,-300,1492.1021,-300,20,false);
}catch(e){errs.push('vbus '+String(e));}
await new Promise(r=>eda.sys_Timer.setTimeoutTimer('ff-'+Math.random(),1000,r));
try{await eda.pcb_PrimitivePour.rebuildAllCopperRegions();}catch(e){}
await new Promise(r=>eda.sys_Timer.setTimeoutTimer('ff2-'+Math.random(),1500,r));
await eda.pcb_Document.save();
let drc=null;try{await eda.pcb_Drc.check(true,false,false)}catch(e){}
await new Promise(r=>eda.sys_Timer.setTimeoutTimer('ff3-'+Math.random(),1500,r));
try{drc=await eda.pcb_Drc.getDrcResult()}catch(e){}
const rat=await eda.pcb_Document.getRatlines({limit:500});
const byType={};for(const v of (drc?.violations||[])){byType[v.errorType]=(byType[v.errorType]||0)+1;}
return {errs,drcState:drc?.state,total:drc?.totalCount,byType,ratTotal:rat?.total,violations:(drc?.violations||[]).map(v=>({type:v.errorType,pos:v.position,o1Type:v.obj1Type,o2Type:v.obj2Type}))};
