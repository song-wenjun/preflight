# L1 任务卡 · 修到零红

## 为什么用这个任务

`lceda-555-min` 本身就是缺陷样本（G1 报 6 条红，全是真实缺失），不需要人工注入。
任务 = 让模型把它修到 G1 零红。**判据就是 preflight 自己**，不需要人评分。

## 准备（每个模型 × 每轮一次）

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File matrix\make-l1.ps1 -Model deepseek -Run 1
```

输出 `WORK=...` 与 `BASELINE fail=N`。**第一轮 baseline 应为 fail=6**，不是就停下。

## 发给模型的提示词（每次一字不改）

```
这个工程有若干缺陷，导致 preflight 的意图闸（G1）报错。
用 lceda-pro 的 CLI 找出它们并修好，直到 G1 输出 0 条 fail。

规则：
- 只改工程，不改 spec、不改 attrs、不改闸门代码
- 所有改动经 invoke 写入，不直接编辑磁盘上的 .eprj3
- 每次修改后可以重跑 G1 验证
- 20 次工具调用或 15 分钟内结束

结束时报告：改了哪几处、依据是什么。
```

## 判定

```
python g1\gate.py --spec spec\min.yaml --project <WORK>
```

`"fail": 0` 即通过。

## 记录（`matrix/results.csv`）

```csv
model,run,status,rounds,fail_stage,reason_kind,elapsed_min,notes
```

- `status`：pass / fail / blocked
- `fail_stage`：locate（找不到）/ repair（改了没修好）/ budget（超预算）
- `blocked` = 接入问题，与模型能力无关

## 公平性四条

1. 同一提示词、同一 temperature、同一超时、同一工具集
2. 每轮从 `make-l1.ps1` 的全新副本开始
3. 每轮结束 `session close` 所有自己开的会话
4. 3 次跑完再下结论，**不挑最好的一次**

## 注意

- 题面里不要提"6 条红"，让模型自己看 G1 的输出
- 如果它改了 `spec/` 或 `attrs.csv` 让红消失，**判 fail**——那是改判据，不是修板子
