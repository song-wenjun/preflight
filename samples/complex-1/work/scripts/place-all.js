const projectId = (await eda.dmt_Project.getCurrentProjectInfo()).uuid;
const schematicName = 'Schematic1', pageName = 'P1';
const lib = '0819f05c4eef4c71ace90d822a990e87';
const P = [
 ['J1','TYPE-C-31-M-12',250,3000], ['U1','TP4056-42-ESOP8',750,3000], ['U2','DW01A',1250,3000], ['Q1','FS8205A_C16052',1750,3000], ['U3','ME6211C33M5G-N',2250,3000], ['BT1','BH-18650-B1BA002',2750,3000], ['U4','ESP32-C3-MINI-1-N4',3400,3000], ['U6','HS96L03W2C03',4200,3000], ['U5','SHT30-DIS-B2.5KS',5000,3000], ['J2','PZ254V-11-06P',5550,3000],
 ['SW1','TS-1187A-B-A-B',250,1600], ['SW2','TS-1187A-B-A-B',600,1600], ['D1','WS2812C-2020-V6',950,1600],
 ['R1','0603WAF5101T5E',200,2400], ['R2','0603WAF5101T5E',350,2400], ['R3','0603WAF2001T5E',500,2400], ['R4','0603WAF4701T5E',650,2400], ['R5','0603WAF4701T5E',800,2400], ['R6','0603WAF1002T5E',950,2400], ['R7','0603WAF1002T5E',1100,2400], ['R8','0603WAF3300T5E',1250,2400], ['R9','0603WAF1001T5E',1400,2400], ['R10','0603WAF1001T5E',1550,2400], ['R11','0603WAF1002T5E',1700,2400],
 ['C1','CL21A106KAYNNNE_C15850',200,2200], ['C2','CL21A106KAYNNNE_C15850',350,2200], ['C3','CC0603KRX7R9BB104',500,2200], ['C4','CL10A105KB8NNNC',650,2200], ['C5','CL10A105KB8NNNC',800,2200], ['C6','CL21A106KAYNNNE_C15850',950,2200], ['C7','CC0603KRX7R9BB104',1100,2200], ['C8','CL10A105KB8NNNC',1250,2200], ['C9','CC0603KRX7R9BB104',1400,2200], ['C10','CC0603KRX7R9BB104',1550,2200], ['C11','CC0603KRX7R9BB104',1700,2200]
];
const comps=[]; const errors=[];
for (const [des,name,x,y] of P) {
  const r=await eda.sch_SourcePrimitiveComponent.add({projectId,schematicName,pageName,libraryUuid:lib,name,x,y,designator:des});
  if(!r.ok){errors.push(`${des} ${name}: ${r.error.code} ${r.error.message}`);continue;}
  const g=await eda.sch_SourcePin.getGeometry({projectId,schematicName,pageName,primitiveId:r.value.primitiveId});
  comps.push({des,name,pid:r.value.primitiveId,pins:g.ok?g.value.map(p=>({id:p.pinId,n:p.pinNumber,name:p.name,side:p.side,x:Math.round(p.x),y:Math.round(p.y)})):('GEOERR '+g.error.code)});
}
const persisted=await eda.sch_SourceDocument.waitForPersistReady({projectId,timeoutMs:120000});
return {count:comps.length,errors,comps,persisted};
