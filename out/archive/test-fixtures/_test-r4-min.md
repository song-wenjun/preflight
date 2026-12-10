# G1 判定 · min-r4-demo

生成时间：2026-12-09T02:06:12+08:00
已实现规则：R1, R2, R3, R4 ｜ 预留：R5, R6, R7

## 失败项：4 条

**[R2] 有 9 个 IC 引脚悬空：U1 的 2；U1 的 4；U1 的 5；U1 的 6；U1 的 7；U2 的 1；U2 的 2；U2 的 6；U2 的 7。（DRC 报了 17 个悬空脚，与 spec 要求的引脚取交集后剩 9 个）**（violation）

     位置：U1/2，U1/4，U1/5，U1/6，U1/7，U2/1，U2/2，U2/6，U2/7
     依据：spec.ics[*].required_pins ∩ DRC CHECKFLOATPIN，扣除有效 exempt_pins（共检查 16 脚）
     改法：把这些脚接到对应网络，或在原理图里显式标 No-Connect

**[R1] Type-C 的 CC1 没有下拉电阻，主机不会给 5V，整条充电路径不上电。 Type-C 的 CC2 没有下拉电阻，主机不会给 5V，整条充电路径不上电。**（violation）

     位置：J1/CC1，J1/CC2
     依据：spec.interfaces[*].role=sink 要求 CC1/CC2 各一只 5.1k±10% 下拉
     改法：在 CC1/CC2 与 GND 之间各加一只 5.1k 电阻

**[R3] U1 的 TRIG/THRES/DISCH/CONT 全部悬空，没有时基网络，电路不会起振。**（violation）

     位置：None/None
     依据：§5 R3 要求 RC 共网落在定时脚所在网络上
     改法：把定时脚接出来，并在这些网络上挂时基电阻与电容

**[R4] 数据缺失：led_forward：path 里的 R4 不在网表中。**（missing_data）

     位置：None/None
     依据：§5 R4 要求 spec 显式给 drive.source/v_at_bat_min/v_at_bat_max/basis
     改法：在 spec.current_budget 里补全 drive 块（含 basis 出处）

## 通过项：0 条

