let d=await eda.pcb_Drc.getDrcResult();return (d?.violations||[]).map(v=>({type:v.errorType,rule:v.ruleName,pos:v.position,o1:v.obj1,t1:v.obj1Type,o2:v.obj2,t2:v.obj2Type}));
