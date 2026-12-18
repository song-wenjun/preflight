const projectId=(await eda.dmt_Project.getCurrentProjectInfo()).uuid;
const schematicName='Schematic1', pageName='P1';
const comp=(await eda.sch_SourcePrimitiveComponent.get({projectId,schematicName,pageName,designator:'BT1'}));
if(!comp.ok) throw new Error('BT1 get '+comp.error.code);
const sid='0819f05c4eef4c71ace90d822a990e87';
const g=await eda.sch_SourcePin.getGeometry({projectId,schematicName,pageName,primitiveId:comp.value.primitiveId});
if(!g.ok) throw new Error('BT1 geo '+g.error.code);
const sideMap={};for(const gp of g.value)sideMap[gp.pinId]=gp.side;
const errs=[];const removed=[];
for(const p of comp.value.pins){
  const r=await eda.sch_SourcePrimitiveWire.removePinWires({projectId,schematicName,pageName,primitiveId:comp.value.primitiveId,pinId:p.pinId});
  if(!r.ok)errs.push('remove '+p.pinNumber+' '+r.error.code);else removed.push(r.value);
}
const want={ '1':'BAT_N', '2':'BAT_P' }; // holder pin 2 is + (left), pin 1 is - (right)
for(const p of comp.value.pins){
  const side=sideMap[p.pinId];let x2=p.x,y2=p.y;const d=40;
  if(side==='left')x2-=d;else if(side==='right')x2+=d;else if(side==='top')y2+=d;else if(side==='bottom')y2-=d;else x2+=d;
  const net=want[p.pinNumber];if(!net){errs.push('no net for '+p.pinNumber);continue;}
  const w=await eda.sch_SourcePrimitiveWire.add({projectId,schematicName,pageName,line:[[p.x,p.y],[x2,y2]],net});
  if(!w.ok)errs.push('wire '+p.pinNumber+' '+w.error.code);else{
    const l=await eda.sch_SourcePrimitiveAttribute.addNetLabel({projectId,schematicName,pageName,net,x:x2,y:y2});
    if(!l.ok)errs.push('label '+p.pinNumber+' '+l.error.code+' '+l.error.message);
  }
}
const persisted=await eda.sch_SourceDocument.waitForPersistReady({projectId,timeoutMs:60000});
return {errors:errs,removed,persisted};
