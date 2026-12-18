const ds = await eda.dmt_Schematic.deleteSchematic('068b4cafc7bb8aef').catch(e=>'ERR '+String(e));
const dp = await eda.dmt_Pcb.deletePcb('f7b7a1a08c2063e0').catch(e=>'ERR '+String(e));
await eda.dmt_Project.waitForReady(undefined, 60000).catch(e=>String(e));
await new Promise(r => eda.sys_Timer.setTimeoutTimer('del2-'+Math.random(), 1000, r));
return {ds,dp,sch:(await eda.dmt_Schematic.getAllSchematicsInfo()).map(s=>s.name),pcb:(await eda.dmt_Pcb.getAllPcbsInfo()).map(p=>p.name)};
