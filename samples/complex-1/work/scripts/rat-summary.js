const rat=await eda.pcb_Document.getRatlines({limit:300});
const items=rat?.items||rat?.ratlines||rat?.data||[];
const by={};
for(const r of items){const n=r.net||r.netName||r.name||JSON.stringify(Object.keys(r));by[n]=(by[n]||0)+1;}
return {keys:Object.keys(rat||{}),sample:items.slice(0,3),by};
