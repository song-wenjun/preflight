# G1 判定 · complex-1

生成时间：2026-12-18T20:41:36+08:00
已实现规则：R1, R2, R3, R4, R5, R6 ｜ 预留：R7

> **数据缺失（fail-closed）**：BT1(BH-18650-B1BA002)，C4(CL10A105KB8NNNC)，C5(CL10A105KB8NNNC)，C8(CL10A105KB8NNNC)，D1(WS2812C-2020-V6)，J2(PZ254V-11-06P)，Q1(FS8205A)，R11(0603WAF1002T5E)，R3(0603WAF2001T5E)，R4(0603WAF4701T5E)，R5(0603WAF4701T5E)，R6(0603WAF1002T5E)，R7(0603WAF1002T5E)，R8(0603WAF3300T5E)，SW1(TS-1187A-B-A-B)，SW2(TS-1187A-B-A-B)，U2(DW01A)，U3(ME6211C33M5G-N)，U4(ESP32-C3-MINI-1-N4)，U5(SHT30-DIS-B2.5KS)，U6(HS96L03W2C03)
> 这些器件在 attrs.csv 里没有对应行，涉及它们的规则必须报红而不能猜。

## 失败项：0 条

（无）

## 告警：1 条（不改变判定）

- [R2] manifest 判为悬空、DRC 未报（可能漏检）：D1-1、U3-4、U4-10、U4-12、U4-13、U4-15、U4-16、U4-17、U4-24、U4-25、U4-26、U4-27、U4-28、U4-29、U4-32、U4-33、U4-34、U4-35、U4-4、U4-5、U4-7、U4-9、U5-3

## 通过项：6 条

- [R2] spec 列出的 51 个 IC 引脚都不悬空（manifest 引脚 176，悬空 23，DRC 报 0，有效 NC 8）。
- [R1] CC1 经 R1 下拉到 GND，5100Ω，符合 5.1k±10%；CC2 经 R2 下拉到 GND，5100Ω，符合 5.1k±10%。
- [R3] spec 没有声明 kind=oscillator 的功能，本条不适用。
- [R4] spec 没有声明 current_budget，本条不适用。
- [R5] VBUS 10uF（C1=10uF）≥ 1uF；BAT_P 10uF（C2=10uF）≥ 1uF；3V3 10.4uF（C6=10uF/C7=0.1uF/C9=0.1uF/C10=0.1uF/C11=0.1uF）≥ 1uF。
- [R6] usb_c_in 的 VBUS 上有 TVS（D2）。
