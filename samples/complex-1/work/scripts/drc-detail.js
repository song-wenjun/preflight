let drc=await eda.pcb_Drc.getDrcResult();
return {state:drc?.state,total:drc?.totalCount,violations:(drc?.violations||[]).map(v=>({type:v.errorType,rule:v.ruleName,pos:v.position,obj1:v.obj1,obj1Type:v.obj1Type,obj2:v.obj2,obj2Type:v.obj2Type,expl:v.explanation,extra:v}))};
