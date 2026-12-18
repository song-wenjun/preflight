const paths = await eda.sys_FileSystem.getProjectsPaths();
const mode = await eda.sys_Environment.isHalfOfflineMode();
const current = await eda.dmt_Project.getCurrentProjectInfo().catch(e => ({error:String(e)}));
return {paths, mode, current};
