const projectId=(await eda.dmt_Project.getCurrentProjectInfo()).uuid;
const pages=await eda.dmt_Schematic.getAllSchematicPagesInfo();
const page=pages[0];
let tab=await eda.dmt_EditorControl.openDocument(page.uuid);
if(!(await eda.dmt_EditorControl.waitForDocumentReady(tab,60000))) throw new Error('sch not ready');
await eda.dmt_EditorControl.activateDocument(tab);
await eda.sch_Document.waitForAllDocsConsistent({timeoutMs:60000}).catch(e=>String(e));
const nettext=await eda.sch_Netlist.getNetlist();
const net=typeof nettext==='string'?JSON.parse(nettext):nettext;
const comps=Object.values(net.components||{}).map(c=>({des:c.props?.Designator||c.designator,pins:Object.values(c.pinInfoMap||{}).map(p=>({n:p.number||p.pinNumber,name:p.name,net:p.net}))}));
const byDes={}; for(const c of comps){byDes[c.des]=c;}
const checks={};
for(const [d,pins] of Object.entries({U1:['1','2','3','4','5','6','7','8','9'],U2:['1','2','3','4','5','6'],Q1:['1','2','3','4','5','6','7','8'],U3:['1','2','3','4','5'],U4:['1','2','3','6','8','11','12','18','19','20','21','22','23','30','31','36','53'],U5:['1','2','3','4','5','6','7','8','9'],U6:['1','2','3','4'],D1:['1','2','3','4'],BT1:['1','2'],J2:['1','2','3','4','5','6']})){
 const c=byDes[d]; if(!c){checks[d]='MISSING';continue;}
 checks[d]={}; for(const n of pins){const p=c.pins.find(x=>String(x.n)===n);checks[d][n]=p?p.net:'MISSING';}
}
return {componentCount:comps.length,designators:comps.map(c=>c.des).sort(),checks,netNames:Object.keys(net.nets||{}).sort()};
