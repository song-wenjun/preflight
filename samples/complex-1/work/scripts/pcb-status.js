const lines=await eda.pcb_PrimitiveLine.getAllPrimitiveId();
const vias=await eda.pcb_PrimitiveVia.getAllPrimitiveId();
const rat=await eda.pcb_Document.getRatlines({limit:300});
let drc=null;try{drc=await eda.pcb_Drc.getDrcResult()}catch(e){}
let drcInfo=null;
try{drcInfo={keys:Object.keys(drc||{}),state:drc?.state,total:drc?.totalCount,preview:JSON.stringify(drc).slice(0,3000)};}catch(e){drcInfo=String(e);}
return {tracks:lines?.length,vias:vias?.length,ratTotal:rat?.total,ratCount:rat?.items?.length||rat?.data?.length,drc:drcInfo};
