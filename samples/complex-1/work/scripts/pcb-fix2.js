const pcb=(await eda.dmt_Pcb.getAllPcbsInfo())[0];
const tab=await eda.dmt_EditorControl.openDocument(pcb.uuid);
if(!(await eda.dmt_EditorControl.waitForDocumentReady(tab,60000))) throw new Error('PCB not ready');
await eda.dmt_EditorControl.activateDocument(tab);
// remove the badly placed straight VBUS track and the two GND vias near USB-C holes
await eda.pcb_PrimitiveLine.delete(['08bca1eb7783cb5d']);
await eda.pcb_PrimitiveVia.delete(['574f0cecd0cf97d1','774533f4904d500c']);
// VBUS: vias at both USB-C power pads + bottom detour above the GND tracks
const v1=await eda.pcb_PrimitiveVia.create('VBUS',1303.1211,-320.7679,12,24);
const v2=await eda.pcb_PrimitiveVia.create('VBUS',1492.1021,-320.7614,12,24);
await eda.pcb_PrimitiveLine.create('VBUS',2,1303.1211,-320.7679,1303.1211,-300,20,false);
await eda.pcb_PrimitiveLine.create('VBUS',2,1303.1211,-300,1492.1021,-300,20,false);
await eda.pcb_PrimitiveLine.create('VBUS',2,1492.1021,-300,1492.1021,-320.7614,20,false);
// BAT_N: replace diagonal under holder with detour left of the holder slot
await eda.pcb_PrimitiveLine.delete(['7f223c25a49dfbbe']);
await eda.pcb_PrimitiveLine.create('BAT_N',1,651.511,-1933.002,300,-1933.002,16,false);
await eda.pcb_PrimitiveLine.create('BAT_N',1,300,-1933.002,300,-2222.3715,16,false);
await eda.pcb_PrimitiveLine.create('BAT_N',1,300,-2222.3715,362.1415,-2222.3715,16,false);
await new Promise(r=>eda.sys_Timer.setTimeoutTimer('fix2-'+Math.random(),1000,r));
try{await eda.pcb_PrimitivePour.rebuildAllCopperRegions();}catch(e){}
await new Promise(r=>eda.sys_Timer.setTimeoutTimer('fix2b-'+Math.random(),1500,r));
await eda.pcb_Document.save();
let drc=null;try{await eda.pcb_Drc.check(true,false,false)}catch(e){}
await new Promise(r=>eda.sys_Timer.setTimeoutTimer('fix2c-'+Math.random(),1500,r));
try{drc=await eda.pcb_Drc.getDrcResult()}catch(e){}
const rat=await eda.pcb_Document.getRatlines({limit:500});
const byType={};for(const v of (drc?.violations||[])){byType[v.errorType]=(byType[v.errorType]||0)+1;}
return {drcState:drc?.state,total:drc?.totalCount,byType,ratTotal:rat?.total,violations:(drc?.violations||[]).map(v=>({type:v.errorType,rule:v.ruleName,pos:v.position,obj1Type:v.obj1Type,obj2Type:v.obj2Type}))};
