const b = await eda.dmt_Board.createBoard();
await eda.dmt_Project.waitForReady(undefined, 60000).catch(e => String(e));
await new Promise(r => eda.sys_Timer.setTimeoutTimer('init-' + Math.random(), 1500, r));
const boards = await eda.dmt_Board.getAllBoardsInfo();
const sch = await eda.dmt_Schematic.getAllSchematicsInfo();
const pcb = await eda.dmt_Pcb.getAllPcbsInfo();
return {board:b, boards, sch, pcb};
