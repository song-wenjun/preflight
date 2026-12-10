# G1 判定 · min-exempt-test

生成时间：2026-12-09T02:03:20+08:00
已实现规则：R1, R2, R3 ｜ 预留：R4, R5, R6, R7

## 失败项：3 条

**[R2] 有 8 个 IC 引脚悬空：U1 的 2；U1 的 4；U1 的 5；U1 的 6；U1 的 7；U2 的 1；U2 的 2；U2 的 6。（DRC 报了 17 个悬空脚，与 spec 要求的引脚取交集后剩 8 个，另有 1 个带 reason+ref_doc 的豁免已扣除）**（violation）

     位置：U1/2，U1/4，U1/5，U1/6，U1/7，U2/1，U2/2，U2/6
     依据：spec.ics[*].required_pins ∩ DRC CHECKFLOATPIN，扣除有效 exempt_pins（共检查 16 脚）
     改法：把这些脚接到对应网络，或在原理图里显式标 No-Connect

**[R1] Type-C 的 CC1 没有下拉电阻，主机不会给 5V，整条充电路径不上电。 Type-C 的 CC2 没有下拉电阻，主机不会给 5V，整条充电路径不上电。**（violation）

     位置：J1/CC1，J1/CC2
     依据：spec.interfaces[*].role=sink 要求 CC1/CC2 各一只 5.1k±10% 下拉
     改法：在 CC1/CC2 与 GND 之间各加一只 5.1k 电阻

**[R3] U1 的 TRIG/THRES/DISCH/CONT 全部悬空，没有时基网络，电路不会起振。**（violation）

     位置：U1/TRIG，U1/THRES，U1/DISCH，U1/CONT
     依据：v0.3 §9 要求这些定时脚所在网络上至少有一只 R 和一只 C
     改法：把定时脚接出来，并在这些网络上挂时基电阻与电容

## 通过项：0 条

