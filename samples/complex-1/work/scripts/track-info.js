const ids=['7f223c25a49dfbbe','2693d45768f1d33a','08bca1eb7783cb5d'];
const arr=await eda.pcb_PrimitiveLine.get(ids);
return (Array.isArray(arr)?arr:[arr]).filter(Boolean).map(l=>({id:l.getState_PrimitiveId(),net:l.getState_Net(),layer:l.getState_Layer(),x1:l.getState_StartX(),y1:l.getState_StartY(),x2:l.getState_EndX(),y2:l.getState_EndY(),w:l.getState_LineWidth()}));
