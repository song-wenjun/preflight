# 兼容性与版本复现

当前实测环境：`lceda-pro` 客户端 **4.1.128.eafc08c8**，mode `HALF_OFFLINE`，Windows 11。

## 一、依赖面（代码里真正调用到的）

### EDA JS API

| 模块 | 接口 |
|---|---|
| `g0/gate0.py` | `dmt_Project.getAllProjectsUuid` · `getCurrentProjectInfo` · `getProjectInfo` · `getReadyState` · `sch_SourceDocument.getPersistState` · `sys_FileSystem.getProjectsPaths` |
| `g1/export_pins.py` | `dmt_EditorControl.openDocument` · `waitForDocumentReady` · `dmt_Project.getCurrentProjectInfo` · `dmt_Schematic.getAllSchematicPagesInfo` · `getAllSchematicsInfo` · `sch_PrimitiveComponent.getAll` · `sch_SourcePin.getGeometry` · `sch_SourcePrimitiveComponent.get` · `sys_Environment.getEditorCurrentVersion` |
| `g5/gate5.py` | `dmt_Board.getAllBoardsInfo` · `dmt_EditorControl.openDocument` · `waitForDocumentReady` · `dmt_Pcb.getAllPcbsInfo` · `dmt_Project.getReadyState` · `waitForReady` · `pcb_PrimitiveComponent.getAll` · `pcb_PrimitivePad.getAll` · `pcb_PrimitivePolyline.getAll` · `pcb_PrimitivePour.getAll` |
| `matrix/judge-l1.ps1` | `dmt_EditorControl.openDocument` · `waitForDocumentReady` · `dmt_Schematic.getAllSchematicPagesInfo` · `sch_Netlist.getNetlist` |

网表 JSON 字段：`components[uid].pinInfoMap[pin] = {name, number, net}`，
器件位号在 `props.Designator`。

### CLI 子命令

```
lceda-pro --help                # 版本取首行（没有 --version）
lceda-pro mode query            # 返回 HALF_OFFLINE（大写）
lceda-pro doctor                # connected / bridgeVersion / versionMatch
lceda-pro open --path <工程> [--headless true]
lceda-pro invoke --session <sid> --code-file <js> --timeout <ms>
lceda-pro session list|close|abort --session <sid>
lceda-pro doc api --search <词>|--class-name <类>
```

## 二、换版本复现步骤

没有第二台机器时，装一个旧版客户端即可：

1. 备份/记下当前版本：`lceda-pro --help` 首行 + `lceda-pro doctor` 的 `bridgeVersion`
2. 装旧版（装到独立目录，别覆盖现网版本）
3. 跑下面四条并**原样记录**

```powershell
lceda-pro --help
lceda-pro doctor
python g1\gate.py --selftest
powershell -NoProfile -ExecutionPolicy Bypass -File .\run-all.ps1 -Sample lceda-555-breath
```

4. 把结果填进文末记录表，写进 journal

**只跑这四条就够。** 若 `run-all` 失败，把汇总表整段抄下来——
关键看 `GATE SCOPE PASS FAIL SKIP EXIT VERDICT KEY METRICS` 那几行。

## 三、降级规矩（版本差异时必须遵守）

| 情况 | 应得行为 |
|---|---|
| 输入文件缺失 | `G1 INPUT ERROR: ...`，exit 2 |
| spec 缺必填段 | `G1 INPUT ERROR: spec missing required section(s)`，exit 2 |
| 字段/接口缺失 | 报 `missing_data`（**不猜、不默认**） |
| API 不存在或改名 | 该门 fail/skip，**不崩溃**；traceback 视为缺陷 |
| 版本不匹配 | `doctor` 的 `versionMatch=false` 要记，不静默继续 |

## 四、已知版本敏感点

- `sch_ManufactureData.getNetlistFile()` 返回 `{}`、不写文件 → 用 `sch_Netlist.getNetlist()` 替代
- `getNetlist()` 取**当前激活页**：必须只开 `pages[0]`
- headless 下 `getReadyState()` 恒 `notLoaded`，工程树 API 在无窗口时返回 undefined
- `session list` 的 JSON 有未转义反斜杠（不能 `ConvertFrom-Json`，用正则取 sessionId）
- `lceda-pro` 主进程会一直持有已打开工程的文件句柄，关闭会话也不释放 →
  闸门只打开**暂存副本**，不打开 `samples/` 里的 live 工程

## 五、记录表

| 日期 | 客户端版本 | mode | selftest | run-all (breath) | versionMatch 备注 |
|---|---|---|---|---|---|
| 2026-12-15 | 4.1.128.eafc08c8 | HALF_OFFLINE | PASSED | PASS exit 0 | — |
| 2026-12-16 | 3.2.215.975a0177 | —（无 CLI） | PASSED（离线 G1） | 不适用 | 实测无 `lceda-pro` CLI；`--help` 只打印版本表，`doctor`/`mode query` 被忽略并直接开 GUI |

## 六、版本结论（2026-12-16 实测 3.2.215）

- **CLI 桥接是 4.x 才有的**。3.2.215 运行 `--help` 只打印 Electron/版本表；
  `doctor`、`mode query` 被忽略，直接启动 GUI。**G0 / G5 / G6 / 网表导出在此版本上不适用。**
- **G1 是离线闸门**（输入是已导出的网表 + DRC + attrs），不依赖 EDA 版本：
  装旧版后 `python g1\gate.py --selftest` 仍 `SELFTEST PASSED`。
- 因此兼容性边界是清楚的：**要跑 G0/G5/G6，需要带 CLI 的 4.x 客户端；
  只看意图闸（G1），任何版本导出的网表都能判。**

复现步骤同第二节；3.2.215 这行按"CLI 不存在"记录即可。
