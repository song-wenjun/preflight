const projectId=(await eda.dmt_Project.getCurrentProjectInfo()).uuid;
const schematicName='Schematic1', pageName='P1';
const netMap={
 J1:{A1B12:'GND',B1A12:'GND','1':'GND','2':'GND','3':'GND','4':'GND',A4B9:'VBUS',B4A9:'VBUS',A5:'CC1',B5:'CC2',B8:'NC',B7:'NC',A6:'NC',A7:'NC',B6:'NC',A8:'NC'},
 U1:{'1':'GND','2':'CHG_PROG','3':'GND','4':'VBUS','5':'BAT_P','6':'NC','7':'NC','8':'VBUS','9':'GND'},
 U2:{'1':'N_OD','2':'DW_CSI','3':'N_OC','4':'BAT_N','5':'DW_VDD','6':'BAT_N'},
 Q1:{'1':'N_DRAIN','2':'BAT_N','3':'BAT_N','4':'N_OD','5':'N_OC','6':'GND','7':'GND','8':'N_DRAIN'},
 U3:{'1':'BAT_P','2':'GND','3':'BAT_P','4':'NC','5':'3V3'},
 U4:{'1':'GND','2':'GND','3':'3V3','4':'NC','5':'NC','6':'LED_CTRL','7':'NC','8':'EN','9':'NC','10':'NC','11':'GND','12':'NC','13':'NC','14':'GND','15':'NC','16':'NC','17':'NC','18':'BTN_DIM','19':'BTN_BRI','20':'I2C_SDA','21':'I2C_SCL','22':'BOOT_STRAP','23':'BOOT','24':'NC','25':'NC','26':'NC','27':'NC','28':'NC','29':'NC','30':'UART_RX','31':'UART_TX','32':'NC','33':'NC','34':'NC','35':'NC','36':'GND','37':'GND','38':'GND','39':'GND','40':'GND','41':'GND','42':'GND','43':'GND','44':'GND','45':'GND','46':'GND','47':'GND','48':'GND','49':'GND','50':'GND','51':'GND','52':'GND','53':'GND'},
 U5:{'1':'I2C_SDA','2':'GND','3':'NC','4':'I2C_SCL','5':'3V3','6':'3V3','7':'GND','8':'GND','9':'GND'},
 U6:{'1':'GND','2':'3V3','3':'I2C_SCL','4':'I2C_SDA'},
 D1:{'1':'NC','2':'GND','3':'LED_DIN','4':'3V3'},
 BT1:{'1':'BAT_P','2':'BAT_N'},
 J2:{'1':'3V3','2':'GND','3':'UART_TX','4':'UART_RX','5':'EN','6':'BOOT'},
 SW1:{'1':'BTN_DIM','2':'BTN_DIM','3':'GND','4':'GND'},
 SW2:{'1':'BTN_BRI','2':'BTN_BRI','3':'GND','4':'GND'},
 R1:{'1':'CC1','2':'GND'},R2:{'1':'CC2','2':'GND'},R3:{'1':'CHG_PROG','2':'GND'},R4:{'1':'I2C_SDA','2':'3V3'},R5:{'1':'I2C_SCL','2':'3V3'},R6:{'1':'EN','2':'3V3'},R7:{'1':'BOOT','2':'3V3'},R8:{'1':'LED_CTRL','2':'LED_DIN'},R9:{'1':'BAT_P','2':'DW_VDD'},R10:{'1':'DW_CSI','2':'GND'},R11:{'1':'BOOT_STRAP','2':'3V3'},
 C1:{'1':'VBUS','2':'GND'},C2:{'1':'BAT_P','2':'GND'},C3:{'1':'DW_VDD','2':'BAT_N'},C4:{'1':'BAT_P','2':'GND'},C5:{'1':'3V3','2':'GND'},C6:{'1':'3V3','2':'GND'},C7:{'1':'3V3','2':'GND'},C8:{'1':'EN','2':'GND'},C9:{'1':'3V3','2':'GND'},C10:{'1':'3V3','2':'GND'},C11:{'1':'3V3','2':'GND'}
};
const errors=[];let wires=0,labels=0,ncs=0;
const comps={};
for(const des of Object.keys(netMap)){
 const r=await eda.sch_SourcePrimitiveComponent.get({projectId,schematicName,pageName,designator:des});
 if(!r.ok){errors.push(`${des} GET ${r.error.code}`);continue;}
 const g=await eda.sch_SourcePin.getGeometry({projectId,schematicName,pageName,primitiveId:r.value.primitiveId});
 comps[des]=r.value;
 comps[des].sideMap={};
 if(g.ok){for(const gp of g.value)comps[des].sideMap[gp.pinId]=gp.side;}
}
async function addWire(des,pin,line,net){const w=await eda.sch_SourcePrimitiveWire.add({projectId,schematicName,pageName,line,net});if(!w.ok){errors.push(`${des}:${pin} wire ${w.error.code} ${w.error.message}`);return false;}wires++;return true;}
async function addLabel(des,pin,net,x,y){const l=await eda.sch_SourcePrimitiveAttribute.addNetLabel({projectId,schematicName,pageName,net,x,y});if(!l.ok){errors.push(`${des}:${pin} label ${l.error.code} ${l.error.message}`);return false;}labels++;return true;}
async function markNC(des,pinId,pin){const n=await eda.sch_SourcePin.setNoConnect({projectId,schematicName,pageName,primitiveId:pinId,pinId:pin.pinId,noConnect:true});if(!n.ok)errors.push(`${des}:${pin.pinNumber} NC ${n.error.code} ${n.error.message}`);else ncs++;}
for(const [des,map] of Object.entries(netMap)){
 const comp=comps[des];if(!comp)continue;
 // special: U4 GND groups
 const gndGroup = des==='U4' ? comp.pins.filter(p=>p.pinName==='GND') : [];
 for(const pin of comp.pins){
  const net=map[pin.pinNumber];
  if(net===undefined){errors.push(`${des}:${pin.pinNumber} no mapping`);continue;}
  if(net==='NC'){await markNC(des,comp.primitiveId,pin);continue;}
  if(des==='U4'&&pin.pinNumber!=='11'&&pin.pinNumber!=='14'&&pin.pinName==='GND'){
    continue; // handled as buses below
  }
  const d=20;let x2=pin.x,y2=pin.y;
  const side=comp.sideMap[pin.pinId]||'';
  if(side==='left')x2-=d;else if(side==='right')x2+=d;else if(side==='top')y2+=d;else if(side==='bottom')y2-=d;else{x2+=d;}
  if(await addWire(des,pin.pinNumber,[[pin.x,pin.y],[x2,y2]],net)) await addLabel(des,pin.pinNumber,net,x2,y2);
 }
}
// U4 GND group buses: left pins 1,2; right pins 36..53
if(comps.U4){
 const gp=comps.U4.pins.filter(p=>p.pinName==='GND');
 const left=gp.filter(p=>p.x<=3355&&p.pinNumber!=='11'&&p.pinNumber!=='14');
 const right=gp.filter(p=>p.x>3355);
 if(left.length){
  const bx=Math.min(...left.map(p=>p.x))-20; const ys=left.map(p=>p.y);
  for(const p of left) await addWire('U4',p.pinNumber,[[p.x,p.y],[bx,p.y]],'GND');
  await addWire('U4','GNDL',[[bx,Math.min(...ys)],[bx,Math.max(...ys)]],'GND');
  await addLabel('U4','GNDL','GND',bx,Math.min(...ys));
 }
 if(right.length){
  const bx=Math.max(...right.map(p=>p.x))+20; const ys=right.map(p=>p.y);
  for(const p of right) await addWire('U4',p.pinNumber,[[p.x,p.y],[bx,p.y]],'GND');
  await addWire('U4','GNDR',[[bx,Math.min(...ys)],[bx,Math.max(...ys)]],'GND');
  await addLabel('U4','GNDR','GND',bx,Math.min(...ys));
 }
}
const persisted=await eda.sch_SourceDocument.waitForPersistReady({projectId,timeoutMs:120000});
return {wires,labels,ncs,errors,persisted};
