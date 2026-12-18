const ids = ['C2838502','C77361','C55109522','C5248080','C82942','C2988620','C2927799','C16052','C114586','C318884','C165948','C16581','C23186','C23162','C23163','C25804','C21190','C14663','C15849','C15850'];
let r;
try { r = await eda.lib_Device.getByLcscIds({lcscIds:ids, allowMultiMatch:true}); }
catch (e) { return {error:String(e), stack:e && e.stack}; }
let summary = null;
try {
  summary = r.map(x => ({keys:Object.keys(x), title:x.displayTitle || x.title || x.name, lcsc:x.lcscId || x.lcsc, uuid:x.uuid, symbol:x.symbol && {displayTitle:x.symbol.displayTitle,uuid:x.symbol.uuid,libraryUuid:x.symbol.libraryUuid}}));
} catch(e) { summary = {type:typeof r, keys:r && Object.keys(r), preview:String(r).slice(0,1000)}; }
return {summary, rawType:Array.isArray(r)?'array':typeof r};
