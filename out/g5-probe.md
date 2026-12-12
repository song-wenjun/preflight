# G5 第二步 · PCB 覆铜/孤铜只读探测报告（修正版）

> **更正上一轮的一个误判**：样本 `samples/lceda-555-breath` 是能 headless 打开的。之前 `getAllBoardsInfo()` 返回空，不是“样本在工程根外不能加载”，而是 **`getReadyState=ready` 之后还必须 `await dmt_Project.waitForReady(path, 30000)`**；树没建好就读 board 列表会得到空数组。本轮全部数据直接在样本上实测（PCB SHA256 `3F73828C…E263F3`，探测前后未变）。

## 1. 接口检索（doc api）

| 关键词 | 命中 | 关键类（注释 / 可见性） |
|---|---|---|
| `Pour` | 10 | `IPCB_PrimitivePour`（覆铜边框图元 / public）、`IPCB_PrimitivePoured`（覆铜填充图元 / public）、`IPCB_PrimitivePouredPourFill`（覆铜填充区域 / public）、`PCB_PrimitivePour`（覆铜边框图元类 / public）、`PCB_PrimitivePoured`（覆铜填充图元类 / public）、`EPCB_PrimitivePourFillMethod`（填充方法 / public）；`IPCB_PrimitiveFill/Polyline/Region` 有 `convertToPour` |
| `Copper` | 4 | `TPCB_LayersOfCopper`（铜箔层 / public）、`IPCB_PrimitivePour`（`getCopperRegion`/`rebuildCopperRegion`）、`PCB_Layer`（铜层数）、`PCB_PrimitivePour`（`rebuildAllCopperRegions`/`rebuildCopperRegionsByLayer`） |
| `Zone` | 0 | 编辑器不用 “Zone”，统一叫 Pour/Poured |
| `Region` | 20 | `PCB_PrimitiveRegion`（禁止/约束区域 / public）、`TPCB_LayersOfRegion`、`IPCB_PrimitiveRegion`、`PCB_Document.getPrimitivesInRegion`、`PCB_Drc.getRegionRules`、`IPCB_PrimitivePour.convertToRegion` 等 |

**可见性**：四个搜索命中的类全部是 `public`，没有 `@alpha` 类；但 `getAll`/`get`/`create` 这类方法多为 `beta`。`IPCB_PrimitivePour` 的 `getState_*` 是 public，`setState_*` 是 beta。

## 2. 五项实测（全部在 breath 样本上）

### a) 覆铜区清单 + 网络名

- **接口**：`eda.pcb_PrimitivePour.getAll(net?, layer?, primitiveLock?)` → `IPCB_PrimitivePour[]`；读 `getState_PrimitiveId / Net / Layer / PourName / PreserveSilos / PourFillMethod / PourPriority`。
- **实测**：能。2 块，均为 `GND`：`GND_POUR_L1`（layer 1）、`GND_POUR_L2`（layer 2），`preserveSilos=false`，`fillMethod=solid`。
- **样例（≤200）**：
  ```
  GND_POUR_L1|layer=1|net=GND|silos=false; GND_POUR_L2|layer=2|net=GND|silos=false
  ```

### b) 几何 / 面积 / 顶点数

- **接口**：`IPCB_PrimitivePour.getState_ComplexPolygon()` → `IPCB_Polygon`，`.getSource()` 取 `L`/`ARC` 源数组；`pcb_Primitive.getPrimitivesBBox([id])` 取 bbox；面积/顶点数需自己解析 source。
- **实测**：能，但有三个必须处理的坑：
  1. `IPCB_Polygon.discretize({step})` 实测直接 `ERR:Error: Not implemented`，不能依赖；
  2. **`pourFill.path` 坐标约为数据坐标的 1/10**，×10 后才与焊盘/板框对齐（fill bbox `-6.59..160.59` ×10 = `-65.9..1605.9`，板框 `-80..1620`，内缩约 14 mil 合理）；
  3. 78 条 `pourFill` 里 **72 条是零面积的 2 点路径**（如 `[6.802,-39.82,"L",6.802,-36.25]`），必须过滤。
- **实测数**：板框/覆铜边框 5 点，bbox 1700×1270，面积 **2,159,000 mil²**；L1 63 条 fill（58 零面积，5 真岛），最大 495 点、面积 ≈ **1,436,527 mil²**；L2 15 条（14 零面积，1 真岛），198 点、面积 ≈ **1,830,224 mil²**。
- **样例（≤200）**：
  ```
  border 5pts bbox=(-80,-1330)-(1620,-60) area=2,159,000 mil²; fill0 495pts area≈1,436,527（path需×10）
  ```

### c) 覆铜是否“孤立”

- **原生接口**：**不可用**。`IPCB_PrimitivePoured` 只暴露 `getState_PourFills`，没有连通性；`IPCB_PrimitiveComponentPad.getConnectedPrimitives(false)` 返回类型只有 `Line | Arc | Via`（不含 pour）；`IPCB_PrimitiveVia.getAdjacentPrimitives()` 也只返回 `Line | Arc`。搜 `Island` 为 0，`Silo` 只命中 `getState_PreserveSilos`。
- **几何近似（实测可跑）**：真岛按同网络检查：过孔中心是否在多边形内；焊盘中心到多边形边界的最小距离是否 ≤ 焊盘半径 + 2 mil（热焊盘/辐条会贴到焊盘边）；同网络走线端点是否在多边形内。
- **实测结果**：6 条真岛，**0 条被判为孤立**。L1 大岛：4 过孔、4 焊盘贴近、37 个 GND 走线端点；L2 大岛：6 过孔、5 焊盘贴近、11 个走线端点；4 个小岛各有 1 个焊盘贴近或 1 个过孔/3 个走线端点。
- **关键坑**：**不能用“焊盘中心是否在覆铜多边形内”判连接**。实测 GND 焊盘 `7364a37d1885b55fe14 @ (837.9,-1024.1)` 命中 0 个岛（焊盘在 clearance 孔里），会全部误判为孤立；必须用“到边界距离”。
- **样例（≤200）**：
  ```
  L1 63条→58零面积/5真岛: big vias=4 padsNear=4 tracks=37; L2 15条→14零面积/1真岛 vias=6 padsNear=5; isolated=0
  ```
- **替代来源**：`.epcb2` 的 `POURED.pourFill` + `PAD_NET` + `VIA` + `LINE`，离线做同样几何；没有发现任何“孤立铜”DRC 规则/code，DRC 推不出来。

### d) pad→net 映射（PCB 侧）

- **接口**：`eda.pcb_PrimitivePad.getAll()` → `IPCB_PrimitivePad`，读 `getState_Net / X / Y / Layer / PadNumber / Hole / Pad`；过孔用 `eda.pcb_PrimitiveVia.getAll()` 读 `getState_Net / X / Y / Diameter`。
- **实测**：能，五项里最干净。78 焊盘、42 过孔；网络计数 `GND 23 / VBUS 9 / BAT_P 9 / "":6 / N_TRIG 4 / N_CONT 3 / N_OUT 3 / N_DIS 3 / …`；焊盘形状如 `["RECT",31.5,35.4,0]`。
- **样例（≤200）**：
  ```
  pad 7364a37d1885b55fe14 net=GND (837.9,-1024.1) L1; GND23 VBUS9 BAT_P9 ""6
  ```
- 注意：`getAll()` 不含封装内嵌图元（如 USB-C 定位孔内的 FILL），全量统计要另取 scope 或解析 `.epcb2`。

### e) 板框闭合信息

- **原生接口**：**没有直接给“板框闭合”字段的 API**。`PCB_Primitive.getPrimitiveBoardLine(primitiveId, layers?)` 算的是“某个图元的边框”，不是板框；其文档示例还明确警告“实测返回 Promise，当前版本 Promise 不 settle”。`PCB_Document.zoomToBoardOutline()` 只缩放。
- **实际路径**：板框是 `BOARD_OUTLINE` 层（`EPCB_LayerId.BOARD_OUTLINE = 11`）上的 `POLY`/折线。`pcb_PrimitivePolyline.getAll()` 过滤 `getState_Layer() == 11`，读 `getState_Polygon().getSource()`；闭合 = 首尾点相同。
- **实测**：1 条，id `65d35a0b4c74344c`，5 点，首尾都是 `[-80,-1330]`，**closed=true**，bbox 1700×1270，面积 2,159,000 mil²，线宽 10。
- **样例（≤200）**：
  ```
  layer11 poly 65d35a0b4c74344c 5pts closed=true bbox=1700x1270 area≈2.159e6 mil²
  ```
- 闭合是**推导**的，不是原生字段；若板框由多段 LINE/ARC 组成，还需按端点归并。

## 3. 结论：哪几项能做成判据

| 项 | 能否做判据 | 结论 |
|---|---|---|
| a) 覆铜清单 + 网络 | **能（硬判据）** | API 稳定，2 块 GND 全部可读 |
| b) 几何/面积/顶点 | **能，但要带修正** | 顶点数、bbox 可靠；面积是弦近似；必须 ×10 且过滤零面积 fill |
| c) 孤立铜 | **不能做原生硬判据** | 无连通性 API；几何近似含焊盘距离阈值等假设，建议只做 **warn**，或离线用成熟多边形/连通性引擎重做 |
| d) pad→net | **能（硬判据）** | 78 焊盘/42 过孔全部带 net/坐标/层 |
| e) 板框闭合 | **能（推导判据）** | 层 11 折线首尾点判闭合可行；无原生 closed 字段 |

**给 G5.3/G5.4 的建议**：
- G5.3 可做：解析 `.epcb2` 的 `POUR` / `POURED` / `PAD_NET` / `VIA` / `LINE` / `POLY layerId 11`，或走上面的 live API；两者数据一致。live 路径必须按序：`open --path` → 等 `getReadyState` → **`waitForReady(path, 30000)`** → `getAllBoardsInfo()` → `openDocument(pcbUuid)` → `waitForDocumentReady(tabId, 30000)`。
- G5.4 暂不要做 fail 判据：原生不可用，近似判据在 breath 上得到“0 孤立”，但 72/78 条 fill 是零面积脏数据，且焊盘连接不能用“中心在内”。要么只报 warn，要么先补离线多边形/连通性引擎。

## 4. 只读与清理

- 未改任何代码；`g5/`、`spec/`、`samples/` 均未动；样本 PCB SHA256 探测前后相同。
- 会话全部 `session close --destroy`，当前 alive=0。
- 临时探针脚本与输出已从 `%TEMP%` 删除。
- 仓库里仍有一条**与本轮无关**的未提交改动 `M docs/pitfalls.md`，我没有碰它。
