const ids = ['C2838502','C77361','C55109522','C5248080','C82942','C2988620','C2927799','C16052','C114586','C318884','C165948','C16581','C23186','C23162','C23163','C25804','C21190','C14663','C15849','C15850'];
const out = [];
for (const id of ids) {
  try {
    const d = await eda.lib_Device.getByLcscIds({lcscIds:id});
    out.push({id, d});
  } catch (e) { out.push({id, error:String(e)}); }
}
return out;
