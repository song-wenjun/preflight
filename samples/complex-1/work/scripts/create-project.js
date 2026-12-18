const r = await eda.dmt_Project.createProject('complex-1', 'complex-1', undefined, undefined, 'USB-C 充电 18650 温湿度 OLED 小夜灯', undefined, 'eprj3');
let ready = null;
try { ready = await eda.dmt_Project.waitForReady(r, 60000); } catch (e) { ready = 'wait error: ' + String(e); }
const current = await eda.dmt_Project.getCurrentProjectInfo().catch(e => ({error:String(e)}));
return {created:r, ready, current};
