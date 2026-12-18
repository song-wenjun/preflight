const arr=await eda.pcb_Document.getPrimitivesInRegion(1000,1400,-780,-1080);
const out=[];for(const o of (arr||[])){if(!o)continue;let id='',t='',props={};try{id=o.getState_PrimitiveId()}catch(e){};try{t=o.getState_PrimitiveType()}catch(e){};for(const k of Object.keys(o)){if(k.startsWith('getState_')){try{const v=o[k]();if(v===null||['string','number','boolean'].includes(typeof v))props[k]=v;}catch(e){}}}
out.push({id,type:t,props});}
return {count:arr&&arr.length,out};
