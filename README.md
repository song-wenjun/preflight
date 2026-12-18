# preflight（过闸）

**给 AI 画的电路板加一道验收链。**

> 参赛话题：**#嘉立创EDA AI生态热身赛**

嘉立创 EDA 的 DRC 判的是「有没有连」，不判「连得对不对」。preflight 补这一层：把板级意图写成可判定的约束，在原理图到 PCB 的每个里程碑上逐段过闸，失败时给出「哪错了 / 凭什么 / 怎么改」。

> 它不替代 DRC。DRC 管连通性，preflight 管意图。

---

## 为什么需要它

2026-12-09 实测：一块 5 个器件的 Type-C 充电 + 555 呼吸灯小板，**DRC 硬错误 0 条**。而它是这样的：

| 实际状态 | 后果 | DRC |
|---|---|---|
| Type-C 的 CC1/CC2 悬空 | 主机不给 5V，**整条充电路径不上电** | 只报浮空警告 |
| TP4056 的 PROG 悬空 | 充电电流不受控 | 只报浮空 |
| 555 无时基元件 | **不振荡**，不是呼吸灯 | 一条都不报 |

这三条，眼睛看不出来，DRC 不报，只有按约束算才看得见。

## 适用群体

| 谁 | 什么时候需要它 |
|---|---|
| **会画图、但工程复杂没空逐脚核对的人** | 主力场景：让 AI 改完，逐条过闸再交付 |
| **验收别人 AI 产出的人**（评审 / 学长 / 甲方 / 老师） | 需要一份**不是模型自己写的**判定记录 |
| **Agent 自己** | 在回环里当测试用（CI）：改完先过闸，红了再修 |

完全不懂电路的人是被动受益者——报告是人话，但他们的入口应该是 GUI 插件，不是命令行。

**一个诚实的成本**：闸的价值取决于 spec 写得对不对；写 spec 像写测试，得先有人定"什么算对"。
它不是"自动审查一切"，是**可执行的验收约束**。

## 现在能做到什么

意图闸 **R1–R6** 全部实现。R1/R3–R6 只用导出的网表与器件属性表；R2 的引脚全集来自 `pin_manifest`，DRC 仅作交叉校验（可用 `--drc` 传入，也可省略）：

| 规则 | 判什么 |
|---|---|
| R1 | USB-C 受电端必须有 CC1/CC2 下拉 |
| R2 | IC 引脚不得悬空（必连或显式 NC） |
| R3 | 振荡器必须有时基 R/C，且共网落在定时脚上 |
| R4 | 电流预算按驱动电压两端与 Vf 区间算 |
| R5 | 关键网络去耦/储能 |
| R6 | 外露接口必须有 TVS/ESD |

### 实测数字（2026-12-15 更新）

| 指标 | 结果 |
|---|---|
| 结构缺失样本（5 器件） | **6 条红**，全 `violation` |
| 结构完整样本（25 器件） | **6 条全绿**（2026-12-15 修正 spec 驱动源后；此前 1 红系 spec 写错 drive.source） |
| 变异测试 · 主召回（纯网表注入） | **5/5** |
| 变异测试 · 全召回（含 DRC 辅助通道） | 7/7 |
| 恒等测试（不改动） | `new_rules` 为空，**零漂移** |
| clean_rate（相对基线无连带） | 8/8 |

三个召回数分开报，不合成一个。**主召回的 5/5 才是闸门独立的判别力。**

### 端到端（C3，2026-12-18）

`complex-1`：一句模糊需求（"USB-C 充电的 18650 温湿度小夜灯"）→ 模型从零画 35 器件 →
闸门一路拦下（漏 TVS、CHRG#/STDBY# 悬空、板框缺口 5.08mm、8 个 PCB DRC 硬错误、attrs 缺料号）→ 逐条修 →
`run-all -Sample complex-1` → **PASS (exit 0)**：G0 11/0/0 · G1 6/0/0 · G5 4/0/0 · G6 1/0/0。

## 60 秒上手

### 跑 G1（不需要 EDA 客户端）

```powershell
$env:PYTHONIOENCODING = "utf-8"      # Windows 控制台建议先设；不设也不会崩，但中文可能显示为乱码

# 回归：恒等 + 8 例变异 + 基线
python g1/gate.py --selftest

# 对 breath 样本跑 G1（--spec / --netlist / --out 必填；--drc 可省略）
python g1/gate.py --spec spec/breath.yaml ^
  --netlist samples/lceda-555-breath/work/555breath.net ^
  --drc samples/lceda-555-breath/work/drc-sch-raw.json ^
  --out out/breath.json --sample lceda-555-breath
```

退出码：0 = 无 fail，1 = 有 fail，2 = 输入错误。

### 跑四道门（需要 Windows + 嘉立创EDA客户端）

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\run-all.ps1 -Sample lceda-555-breath
# 期望 RESULT: PASS (exit 0)   四门：G0 11/0/0 · G1 6/0/0 · G5 4/0/0 · G6 1/0/0
# 需要带 CLI 的 4.x 客户端（3.2.x 没有 CLI，见 docs/compat.md）
powershell -NoProfile -ExecutionPolicy Bypass -File .\run-all.ps1 -Sample lceda-555-min
# 期望 RESULT: FAIL (exit 2)   G1 6 条红（结构缺失样本）
```

输出每条都给三件套：

```
[R4] led_forward 最坏情况低于下限：I_min=0.23mA < 1.0mA
     位置：LED_A / D1 / R4
     依据：drive.basis = …；Vf=1.8~2.4V；R=430Ω
     改法：降低串联电阻或改用其他驱动方式
```


## 复现说明：三个可运行测试案例

环境：Python 3.10+（纯标准库，无第三方依赖）；Windows 上跑 G0/G5/G6 需带 CLI 的嘉立创EDA 4.x 客户端。

| # | 命令 | 预期结果 |
|---|---|---|
| C1 回归 | `python g1/gate.py --selftest` | 打印 `SELFTEST PASSED`；变异 主召回 5/5、全召回 7/7、clean 8/8；min 6 红 / breath 0 红 |
| C2 边界 | `python g1/test_edge.py` | 5 个坏输入全部**无 traceback**：缺文件 exit 2、坏 JSON 正常报缺失、空 spec exit 2 |
| C3 四门 | `powershell -File .\run-all.ps1 -Sample lceda-555-breath` | `RESULT: PASS (exit 0)`（G0 11/0/0 · G1 6/0/0 · G5 4/0/0 · G6 1/0/0）；`complex-1` 同样 PASS |

（`run-all.ps1` 需要 Windows + 嘉立创EDA 客户端；文件在 `samples/` 下，样本只读。）

## 多模型实测（2026-12-13）

同一任务、同一提示词、同一预算（20 次工具调用 / 15 分钟），每家跑 3 次：
把一份有 6 条缺陷的工程修到 `violation == 0`。**判分由闸门完成，模型自述不作数。**

| 厂商 | 模型 | 结果 | 失败模式 |
|---|---|---|---|
| DeepSeek | DeepSeek-V4.1 | **3/3** | — |
| 智谱 | glm-5.4 | **3/3** | — |
| MiniMax | MiniMax-M2 | **3/3** | — |
| Kimi | kimi-k3.1-pro | 1 过 / 1 限流 | 组织 RPM=3，agent 循环必然撞限流 |
| 千问 | qwen-max | 0/3 | 猜接口 1 次、未动手 2 次 |
| 豆包 | 方舟接入点 | blocked | 接入点输出上限 12288 < DSH 默认 128000（工具链参数冲突） |

### 三条结论

1. **主流模型都能过这条链。** 三家 9 轮全绿，说明"用闸门约束 AI 画板"不是某一家的特例。
2. **过的方式不一样。** 修正后的网表大小差异明显——MiniMax 稳定在 49–54 KB，
   DeepSeek/智谱 54–57 KB。都零违规，但 MiniMax 的方案更省器件/连线。
   **闸门判的是"有没有错"，不是"像不像标准答案"。**
3. **失败有具体形态，不是"不行"。** Kimi 撞的是账户 RPM 限制（与能力无关）；
   千问是**不去查 `doc api` 就凭记忆猜接口名**（`sch_SourcePrimitiveComponent.getAll`
   等均不存在），给了"先查文档"的提示后仍未动手。

> 复现方式：`matrix/make-l1.ps1` 造夹具 → 模型改 → `matrix/judge-l1.ps1` 判分。
> 原始记录见 `matrix/results.csv`。

## 设计原则

1. **不信自述，信原生数据。** 判定来源于导出网表、DRC 原始 JSON、器件属性表，不是模型的自我评价。
2. **缺数据就叫缺数据。** `reason_kind` 区分 `violation`（板子错）与 `missing_data`（我们判不了），不混报。
3. **能绕开的不修。** 环境差异用固定路径 + 只读解决，不改对端内部状态。
4. **边界写进文件。** 不下单、不导出制造文件、不直写 `.eprj3`——见 `AGENTS.md` 与 `guardrails.yaml`。

## 目录

```
run-all.ps1   四门串联：G0 → G1 → G5 → G6，带 scope 列与 exit code
g0/        gate0.py（环境闸 G0.1–G0.11）
g1/        gate.py（R1–R6 + --selftest）、mutation_test.py、export_pins.py、test_edge.py
g5/        gate5.py（DRC 复核 G5.1–G5.4）
g6/        run-g6.ps1（交付闸）
data/      attrs.csv（C 号 → 数值/类别，带 provenance）、pinmap.csv
spec/      breath.yaml、min.yaml；fixtures/ 为临时夹具
docs/      gates/G0,G1,G5,G6.md；pitfalls.md；compat.md；dev-setup.md；目标验收表.md
samples/   两个真实工程样本（只读，见下）
matrix/    多模型实测：make-l1.ps1 / judge-l1.ps1 / results.csv
journal/   开发记录
out/       判定结果（随版本冻结）
```

## 关于 samples

`samples/` 下有三个样本：

- `lceda-555-breath` / `lceda-555-min`：由嘉立创官方「报名前必做」练习提示词生成，**用于闸门验证，不是本作品**
  - breath：结构完整，**全绿**（R1–R6 通过；G6 交付闸亦通过）
  - min：结构缺失，6 条规则全中
- `complex-1`：**AI 按模糊需求从零画的 35 器件板**，四门全绿（C3 用例）

三者均带 SHA256 清单，可校验未被改动。

## 时间线

- 2026-12-09：摸 CLI、跑通练习提示词、做出两份样本、实现 G1 的 R1–R6 与 8 例变异
- 2026-12-10：报名立项通过，建立本仓库
- 2026-12-11：G5 DRC 复核（4 项）完成
- 2026-12-12：G6 交付闸 PASS；基线 v5
- 2026-12-13：多模型实测矩阵（DeepSeek / 智谱 / MiniMax 各 3/3）
- 2026-12-14：`run-all.ps1` 串联四门；G5 改为打开副本（不再锁 live 样本）
- 2026-12-15：修正 spec 驱动源 → breath 全绿、run-all PASS exit 0；边界用例、换目录复现、陌生人复现
- 2026-12-16：换版本复现（3.2.215 无 CLI）→ 兼容边界见 `docs/compat.md`
- 2026-12-17：模糊提示词实验（vague-1）；R3 改为按 spec.functions 判定适用范围
- 2026-12-18：complex-1 端到端全绿（C3 达成）；attrs 补 15 个料号；G5 4/4
- 2026-12-18：演示视频发布 B 站 https://www.bilibili.com/video/BV1g2mXzBEkJ （123 秒，v2）

## License

MIT

## 兼容性

- **G1 意图闸是离线的**：输入是已导出的网表 / DRC / attrs，不依赖 EDA 客户端版本
- **G0 / G5 / G6 需要带 CLI 的 4.x 客户端**；实测 3.2.215 没有 `lceda-pro` CLI
- 依赖的 API 清单、换版本复现步骤、降级规矩：[docs/compat.md](docs/compat.md)

## 开发环境（不构成产品功能）

环境约束与绕法见 [docs/dev-setup.md](docs/dev-setup.md)。
