# G1 判定 · vague-1

生成时间：2026-12-17T17:16:42+08:00
已实现规则：R1, R2, R3, R4, R5, R6 ｜ 预留：R7

> **数据缺失（fail-closed）**：C6(CL21A226MAQNNNE)
> 这些器件在 attrs.csv 里没有对应行，涉及它们的规则必须报红而不能猜。

## 失败项：2 条

**[R2] 有 2 个 IC 引脚悬空：U2 的 6；U2 的 7。（引脚全集 70 − 网表成员 62 − NC 6 = 悬空 2；DRC 报 0）**（violation）

     位置：U2/6，U2/7
     依据：spec.ics[*].required_pins ∩ (manifest 引脚全集 − 网表成员 − 生效 NC)（共检查 17 脚）
     改法：把这些脚接到对应网络，或在原理图里显式标 No-Connect

**[R3] 数据缺失：spec 声明的时基件 C6 在 attrs.csv 里没有对应行，无法确认类别。**（missing_data）

     位置：-
     依据：§3 fail-closed：规则需要的 C 号缺行即判不了
     改法：补抓这些器件的 LCSC 页面

## 告警：1 条（不改变判定）

- [R2] manifest 判为悬空、DRC 未报（可能漏检）：U2-6、U2-7

## 通过项：4 条

- [R1] CC1 经 R8 下拉到 GND，5100Ω，符合 5.1k±10%；CC2 经 R9 下拉到 GND，5100Ω，符合 5.1k±10%。
- [R4] led_forward 1.40–5.58mA ∈ [1.0, 15.0]（BAT_P (R4 -> D1 -> Q1 drain; Q1 gate driven by U1.OUT)）。
- [R5] BAT_P 10uF（C5=10uF）≥ 1uF；VBUS 10uF（C3=10uF）≥ 1uF。
- [R6] usb_c_in 的 VBUS 上有 TVS（D4）。
