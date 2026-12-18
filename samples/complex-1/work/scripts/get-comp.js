const projectId=(await eda.dmt_Project.getCurrentProjectInfo()).uuid;
const out={};
for(const d of ['U4','U1','U2','Q1','U3','U5','U6','D1','SW1','BT1','J2']) {
  const r=await eda.sch_SourcePrimitiveComponent.get({projectId,schematicName:'Schematic1',pageName:'P1',designator:d});
  if(!r.ok){out[d]='ERR '+r.error.code;continue;}
  out[d]={keys:Object.keys(r.value),props:r.value.properties,pins:r.value.pins&&r.value.pins.map(p=>({keys:Object.keys(p),...p}))};
}
return out;
