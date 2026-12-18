const opts = [{supplierId:'C23164'},{supplierId:'C23165'},{supplierId:'C23166'},{supplierId:'C23167'},{supplierId:'C23168'},{name:'0603WAF2401T5E'},{name:'0603WAF3300T5E'},{supplierId:'C23138'},{supplierId:'C22975'},{supplierId:'C23162'}];
const out=[];
for (const o of opts) {
  try {
    const r=await eda.lib_Device.searchByProperties(o, undefined, undefined, undefined, 3, 1);
    out.push({q:o, items:r.map(x=>({name:x.name, title:x.otherProperty&&x.otherProperty['LCSC Part Name'], c:x.otherProperty&&x.otherProperty['Supplier Part'], mfr:x.otherProperty&&x.otherProperty['Manufacturer Part'], value:x.otherProperty&&x.otherProperty['Value'], fp:x.otherProperty&&x.otherProperty['Supplier Footprint']}))});
  } catch(e) { out.push({q:o,error:String(e)}); }
}
return out;
