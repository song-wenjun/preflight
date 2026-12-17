# G1 判定 · complex-1

生成时间：2026-12-17T22:50:08+08:00
已实现规则：R1, R2, R3, R4, R5, R6 ｜ 预留：R7

> **数据缺失（fail-closed）**：BT1(BH-18650-B1BA002)，C4(CL10A105KB8NNNC)，C5(CL10A105KB8NNNC)，C8(CL10A105KB8NNNC)，D1(WS2812C-2020-V6)，J2(PZ254V-11-06P)，Q1(FS8205A)，R11(0603WAF1002T5E)，R3(0603WAF2001T5E)，R4(0603WAF4701T5E)，R5(0603WAF4701T5E)，R6(0603WAF1002T5E)，R7(0603WAF1002T5E)，R8(0603WAF3300T5E)，SW1(TS-1187A-B-A-B)，SW2(TS-1187A-B-A-B)，U2(DW01A)，U3(ME6211C33M5G-N)，U4(ESP32-C3-MINI-1-N4)，U5(SHT30-DIS-B2.5KS)，U6(HS96L03W2C03)
> 这些器件在 attrs.csv 里没有对应行，涉及它们的规则必须报红而不能猜。

## 失败项：2 条

**[R2] 有 2 个 IC 引脚悬空：U1 的 6；U1 的 7。（引脚全集 174 − 网表成员 143 − NC 6 = 悬空 25；DRC 报 0）**（violation）

     位置：U1/6，U1/7
     依据：spec.ics[*].required_pins ∩ (manifest 引脚全集 − 网表成员 − 生效 NC)（共检查 51 脚）
     改法：把这些脚接到对应网络，或在原理图里显式标 No-Connect

**[R6] usb_c_in 没有 TVS/ESD 保护：VBUS 直接暴露到连接器，静电会直打座子和芯片。**（violation）

     位置：nets=['VBUS']
     依据：§5 R6：protection.tvs=required 的接口，其电源网络上必须有 class=tvs 的器件
     改法：在接口电源网络与 GND 之间加一只 TVS/ESD

## 告警：1 条（不改变判定）

- [R2] manifest 判为悬空、DRC 未报（可能漏检）：D1-1、U1-6、U1-7、U3-4、U4-10、U4-12、U4-13、U4-15、U4-16、U4-17、U4-24、U4-25、U4-26、U4-27、U4-28、U4-29、U4-32、U4-33、U4-34、U4-35、U4-4、U4-5、U4-7、U4-9、U5-3

## 通过项：4 条

- [R1] CC1 经 R1 下拉到 GND，5100Ω，符合 5.1k±10%；CC2 经 R2 下拉到 GND，5100Ω，符合 5.1k±10%。
- [R3] spec 没有声明 kind=oscillator 的功能，本条不适用。
- [R4] spec 没有声明 current_budget，本条不适用。
- [R5] VBUS 10uF（C1=10uF）≥ 1uF；BAT_P 10uF（C2=10uF）≥ 1uF；3V3 10.4uF（C6=10uF/C7=0.1uF/C9=0.1uF/C10=0.1uF/C11=0.1uF）≥ 1uF。
