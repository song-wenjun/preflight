# G1 判定 · breath-r4-demo

生成时间：2026-12-09T02:06:12+08:00
已实现规则：R1, R2, R3, R4 ｜ 预留：R5, R6, R7

> **数据缺失（fail-closed）**：D4(SMBJ10CA_C964889)
> 这些器件在 attrs.csv 里没有对应行，涉及它们的规则必须报红而不能猜。

## 失败项：1 条

**[R4] led_forward 最坏情况只有 0.23mA（U1.OUT=2.50V − Vf_max=2.40V）/430Ω，低于 1.0mA，会暗到看不出。**（violation）

     位置：None/None
     依据：§5 R4：I_min=(V_drive_min−Vf_max)/R ≥ min_ma，I_max=(V_drive_max−Vf_min)/R ≤ max_ma
     改法：调整串联限流电阻或更换驱动方式，使电流落在 window 内

## 通过项：3 条

- [R2] spec 列出的 16 个 IC 引脚都不在 DRC 悬空列表里（DRC 悬空脚共 0 个，有效豁免 0 个）。
- [R1] CC1 经 R8 下拉到 GND，5100Ω，符合 5.1k±10%；CC2 经 R9 下拉到 GND，5100Ω，符合 5.1k±10%。
- [R3] 时基共网 N_CONT/N_TRIG 落在定时脚网络 N_CONT/N_DIS/N_TRIG 上，R(R1/R3/R6/R8/R7/R5/R4/R2/R9)/C(C3/C4/C2/C5/C6/C7/C1) 齐备。
