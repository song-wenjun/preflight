const groups = await eda.lib_Device.batchSearchDevices({queries:[{wd:'ESP32-C3-MINI-1-N4',limit:3},{wd:'SHT30-DIS-B',limit:3},{wd:'ME6211C33M5G-N',limit:3}]});
const out = groups.map(g => ({wd:g.wd,total:g.total,devices:g.devices.map(d => ({keys:Object.keys(d), uuid:d.uuid, displayTitle:d.displayTitle, lcscId:d.lcscId, supplierPartNumber:d.supplierPartNumber, manufacturerPartNumber:d.manufacturerPartNumber, name:d.name, symbol:d.symbol&&{displayTitle:d.symbol.displayTitle,uuid:d.symbol.uuid,libraryUuid:d.symbol.libraryUuid}}))}));
return out;
