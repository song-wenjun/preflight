let del;
try { del = await eda.dmt_Board.deleteBoard('Board2'); } catch(e) { del = 'ERR '+String(e); }
await eda.dmt_Project.waitForReady(undefined, 60000).catch(e=>String(e));
await new Promise(r => eda.sys_Timer.setTimeoutTimer('del-'+Math.random(), 1500, r));
const sch = await eda.dmt_Schematic.getAllSchematicsInfo();
const pcb = await eda.dmt_Pcb.getAllPcbsInfo();
return {del, sch:sch.map(s=>({name:s.name,uuid:s.uuid,board:s.parentBoardName,parent:s.parentBoardName,pages:s.page.map(p=>p.name)})), pcb:pcb.map(p=>({name:p.name,uuid:p.uuid,board:p.parentBoardName}))};
