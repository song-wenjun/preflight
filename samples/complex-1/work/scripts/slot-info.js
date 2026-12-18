const arr=await eda.pcb_Document.getPrimitivesInRegion(950,1400,-780,-1080);
const out=[];for(const o of (arr||[])){if(!o)continue;let id='';try{id=o.getState_PrimitiveId()}catch(e){};let t='';try{t=o.getState_PrimitiveType()}catch(e){};if(id&&String(id).indexOf('d1582e8e')===0){const keys=Object.keys(o).filter(k=>k.startsWith('getState_')||k.startsWith('get')).slice(0,80);out.push({id,type:t,keys,vals:keys.slice(0,30).map(k=>{let v;try{v=o[k]()}catch(e){v='ERR'};return [k,v]})});}}
return {count:arr&&arr.length,out};
