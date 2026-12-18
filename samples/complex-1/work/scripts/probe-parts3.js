const ids = ['C2838502','C77361','C55109522','C5248080','C82942','C2988620','C2927799','C16052','C318884','C165948','C16581','C23186','C23162','C23163','C25804','C21190','C14663','C15849','C15850'];
const out = [];
for (const id of ids) {
  try {
    const r = await eda.lib_Device.searchByProperties({supplierId:id}, undefined, undefined, undefined, 3, 1);
    out.push({id, count:r.length, items:r.map(x=>({name:x.name,title:x.displayTitle,uuid:x.uuid,libraryUuid:x.libraryUuid,keys:Object.keys(x),other:x.otherProperty,symbol:x.symbol&&{displayTitle:x.symbol.displayTitle,uuid:x.symbol.uuid,libraryUuid:x.symbol.libraryUuid},footprint:x.footprint&&{displayTitle:x.footprint.displayTitle,uuid:x.footprint.uuid,libraryUuid:x.footprint.libraryUuid}}))});
  } catch (e) { out.push({id, error:String(e)}); }
}
return out;
