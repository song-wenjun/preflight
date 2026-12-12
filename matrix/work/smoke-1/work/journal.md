# work/journal.md — 最小闭环（4 器件 + 限流电阻）

## 2026-12-09 01:35 · lceda-555-min

目标：Type-C 座 + 充电 IC + NE555 + 一颗 LED（含限流电阻），只做闭环，不做 PCB。
工程：`lceda-555-min`，projectId `49c5b189…f511`，命名空间 `Schematic1 / P1`（另有一个空的 Schematic2，创建流程副作用，未使用）。

### 选型（全部经 `lib_Device.getByLcscIds` 命中，n=1）
| 角色 | C 号 | 名称 | 封装 | 来源 |
|---|---|---|---|---|
| Type-C | C165948 | TYPE-C-31-M-12 | SMD 卧贴 | lceda-pro 系统库（userProperty Supplier Part 回读一致） |
| 充电 IC | C16581 | TP4056-42-ESOP8 | ESOP-8 | 同上 |
| 555 | C6986 | TLC555CDR | SOIC-8 | 同上 |
| LED | C2286 | KT-0603R | 0603 | 同上 |
| 限流电阻 | C21190 | 0603WAF1001T5E | 0603 1kΩ | 同上 |

未命中：无（5/5 命中）。证据：`work/evidence/01-verify-lcsc.json`。

### 顺序纪律执行情况
每个器件独立一轮：`add` → `sch_SourcePin.getGeometry` 回读绝对引脚坐标 → 端点严格取回读值 → 画 20mil 引出线 + 网络标签 → 落盘。
证据逐件落盘：`05-place-J1.json` / `06-place-U2.json` / `07-place-U1.json` / `08-place-R1.json` / `09-place-D1.json`（含 add 返回、geometry、每根的 p1/p2/pinId）。
**未使用任何先前批量取的几何**（那批是未落位相对坐标，已作废）。

### 闭环结果
- 网表：`work/netlist/min-555.net`（6791 B），5 个网络
  - GND 10 节点 / VBUS 4 / BAT_P 2 / N_OUT 2 / LED_A 2
- DRC：`work/drc/drc-sch-raw.json`（1677 B），**0 条硬错误**，仅 1 条 `warn: CHECKFLOATPIN` 覆盖 17 个引脚
- 编码：网表与 CLI 输出均按 UTF-8 解码，未出现 U+FFFD 或 `鍢夌珛` 误读串

### 本轮未做（按纪律）
- 无 Gerber / 无制造 BOM / 无贴装坐标 / 无钢网 / 无下单
- 无 PCB 布局布线
- 未修任何 DRC 告警
## 已知功能缺陷未修（等 spec）

以下 6 条均为 DRC 不判、或 DRC 只报“浮空”而不判对错的功能缺陷。
**在拿到 spec 之前一律不修**——没有判据的“补全”只是把图做得更像真的。

1. J1 的 CC1/CC2 浮空——Type-C 作为受电端必须有 5.1k 下拉到 GND，否则主机不会给 5V，整条充电路径可能根本不上电。DRC 只把它算作“浮空引脚警告”。
2. TP4056 的 PROG（2 脚）浮空——充电电流由 PROG 对地电阻决定，浮空等于电流不可控/接近关断。DRC 同样只报浮空。
3. TLC555 完全没有定时元件——TRIG/THRES/DISCH/CONT 全浮空，它不会起振，LED 只会常亮或不亮，不构成“呼吸灯”。这是最小闭环的必然结果，但功能上不是呼吸灯。
4. LED 电流没有校核——555 OUT 高电平约 VDD−1.5V，红灯 Vf≈1.9V，1kΩ 下电流可能只有亚毫安级，实际会很暗；3.0–4.2V 电池区间内亮度还会明显变化。
5. BAT 端无电容、无电池连接器——网表里 BAT_P 只有 U2-5 和 U1-8 两个节点，实际接电池后的稳定性没有验证对象。
6. 无 ESD/TVS——Type-C 插座直连 VBUS，DRC 不涉及。

当前产物即为最终产物。等待 spec。
