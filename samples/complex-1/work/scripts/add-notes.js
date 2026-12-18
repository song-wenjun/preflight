const projectId=(await eda.dmt_Project.getCurrentProjectInfo()).uuid;
const base={projectId,schematicName:'Schematic1',pageName:'P1'};
const notes=[
 [200,3560,'温湿度小夜灯 | USB-C 5V 充电 | 1S 18650 | 3.3V 系统'],
 [200,3360,'USB-C / TP4056 充电'], [1150,3360,'DW01A + FS8205A 电池保护'], [2150,3360,'ME6211 3.3V LDO'], [3050,3360,'ESP32-C3-MINI-1-N4'], [4050,3360,'0.96寸 I2C OLED + SHT30'], [5200,3360,'PROG 接口'],
 [200,2740,'去耦 / 上拉'], [200,1760,'按键调光 / WS2812 夜灯'],
 [2450,1900,'I2C: IO6=SDA, IO7=SCL'], [2450,1800,'KEY: IO4=DOWN, IO5=UP'], [2450,1700,'LED: IO3 -> 330R -> WS2812 DI'],
 [2450,1600,'UART: IO20=RXD, IO21=TXD; BOOT=IO9'], [2450,1500,'充电电流: R3=2k -> 约600mA'], [2450,1400,'电池保护: DW01A VCC 经 R9 1k, CSI 经 R10 1k 到 GND']
];
const ids=[];const errs=[];
for(const [x,y,text] of notes){const r=await eda.sch_SourcePrimitiveText.add({...base,text,x,y});if(!r.ok)errs.push(`${text}: ${r.error.code} ${r.error.message}`);else ids.push(r.value);}
const persisted=await eda.sch_SourceDocument.waitForPersistReady({projectId,timeoutMs:60000});
return {count:ids.length,errs,persisted};
