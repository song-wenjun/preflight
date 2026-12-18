const out={};
for (const [k,fn] of Object.entries({system:'getSystemLibraryUuid',personal:'getPersonalLibraryUuid',project:'getProjectLibraryUuid',favorite:'getFavoriteLibraryUuid'})) {
  try { out[k]=await eda.lib_LibrariesList[fn](); } catch(e) { out[k]='ERR '+String(e); }
}
return out;
