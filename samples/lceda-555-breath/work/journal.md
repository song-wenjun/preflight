# work/journal.md — lceda-555-breath（25 器件版）

## 2026-12-09 · 交付时点记录

状态：原理图完成并落盘，网表已导出，PCB 已从原理图导入并自动布线，图元证据齐。**未导出任何制造文件**（Gerber / 制造 BOM / 贴装坐标已按要求删除）。

### A. 确定的（有 API 回读或落盘证据）

| 项 | 证据 |
|---|---|
| 25 个器件全部 `add` 成功，位号 J1/J2/U1/U2/Q1/D1-D4/R1-R9/C1-C7 | `place` 返回 primitiveId，见各轮 invoke 输出 |
| 16 个网络的连通性 | `work/555breath.net`，逐网节点数人工核对（BAT_P 9 / VBUS 9 / GND 23 / N_TRIG 4 / N_DIS 3 / N_OUT 3 / N_CONT 3 / 其余 2） |
| 原理图 DRC 只剩 1 条 warn:ATTRMATCHCODE | `work/drc-sch-raw.json` |
| PCB DRC 只剩 1 条 Clearance:Slot Region to Track | `work/drc-pcb-raw.json`（**按用户要求保留，不修**） |
| PCB 有 308 段导线 + 42 过孔 + 双面 GND 覆铜 | `pcb_PrimitiveLine/Via.getAll()` 计数 |
| 已排除 `PCB_Source*` alpha 类，走 canvas API | — |

### B. 看起来对、但**没有验证过**的

| 项 | 为什么没验 |
|---|---|
| R1/R6/R7 用的 0603WAF1001T5E，其 C 号 C21190 是**事后**在最小工程里补验的 | 放置时按 MPN 直接放，没当场 getByLcscIds；同料号，风险低但流程不合规 |
| LED 实际电流（红灯 Vf≈1.9V，R4=430Ω，4.2V 时约 5mA） | 未做工作点计算/仿真，亮度可能偏暗 |
| 555 呼吸效果（R3=100k + C2=10uF 调制 CONT） | 未仿真、未实测，只按教科书拓扑搭 |
| TP4056 充电电流 1A（R5=1.2k）与 SOP-8 散热 | 未算热，1A 下 ESOP-8 可能过热降额 |
| 无电池保护（过放/过流） | 设计里就没有，TP4056 不含保护 |
| TEMP 直接接地（关闭 NTC 检测） | 有意为之，但等于放弃温度保护 |
| 自动布线的电气质量（回流路径、线宽载流） | 只看了 DRC，没做载流/EMC 评估 |
| 工程 manifest 里 `content` 字段是乱码（`555 鍛煎惛鐏?…`） | `modifyProjectDescription` 三次都返回 false，未修 |

### C. 已知失败样本（保留）
`Clearance Error | Slot Region to Track @ (29.24, -44.82)mm`，obj1=Track(VBUS) obj2=J1 的 Slot Region，`minDistance 0mil < 11.8mil`。这是原生 DRC 判定出的真实失败样本，按要求保留不修。