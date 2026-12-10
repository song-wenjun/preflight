# G1 判定 · 01-del-D4

生成时间：2026-12-09T21:52:03+08:00
已实现规则：R1, R2, R3, R4, R5, R6 ｜ 预留：R7

## 失败项：2 条

**[R4] led_forward 在最坏情况下根本不导通：U1.OUT=1.50V < Vf_max=2.40V，LED 一点电流都没有（不只是偏暗）。**（violation）

     位置：None/None
     依据：§5 R4：I_min=(V_drive_min−Vf_max)/R ≥ min_ma，I_max=(V_drive_max−Vf_min)/R ≤ max_ma
     改法：调整串联限流电阻或更换驱动方式，使电流落在 window 内

**[R6] usb_c_in 没有 TVS/ESD 保护：VBUS 直接暴露到连接器，静电会直打座子和芯片。**（violation）

     位置：None/None
     依据：§5 R6：protection.tvs=required 的接口，其电源网络上必须有 class=tvs 的器件
     改法：在接口电源网络与 GND 之间加一只 TVS/ESD

## 通过项：4 条

- [R2] spec 列出的 16 个 IC 引脚都不在 DRC 悬空列表里（DRC 悬空脚共 0 个，有效豁免 0 个）。
- [R1] CC1 经 R8 下拉到 GND，5100Ω，符合 5.1k±10%；CC2 经 R9 下拉到 GND，5100Ω，符合 5.1k±10%。
- [R3] 时基共网 N_TRIG 落在定时脚网络 N_CONT/N_DIS/N_TRIG 上，R(R1/R2)/C(C1) 齐备。
- [R5] BAT_P 10.2uF（C5=10uF/C6=0.1uF/C7=0.1uF）≥ 1uF；VBUS 10.1uF（C3=10uF/C4=0.1uF）≥ 1uF。
