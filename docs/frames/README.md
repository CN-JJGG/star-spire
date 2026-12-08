# 离线帧样本（docs/frames）

由 scripts/make-frames.py 生成。每行一个完整帧（JSON Lines），文件第一行是 ready 帧；
每帧的键名 / 嵌套 / 类型照 Archipelago 源码的构造点抄写，数值是虚构的合理值。

每帧带 sources 键 = 该帧照抄的函数与 文件:行号：

- 基线源代码/Archipelago/*.py：session / route_view / shop / facility / primal_chamber / inventory /
  rewards / event_copy / supply_cache（协议的唯一真源）
- 基线源代码/Backend/*.py：slay_mengsk_statecraft / slay_mission_briefing / slay_commanders /
  slay_raynor_bounty / slay_dehaka_genetics（Archipelago 中不存在，取本项目实现）
- _素材库/Runtime/Archipelago/slay_events.py：effect_history（Backend 那份行号已漂移，取其正常版本）
- 基线源代码/Desktop/*.cs：只作读取清单（BridgeWindow.xaml.cs 的 case 与 Field/GetProperty），
  字段以 Python 发射点为准；MengskStatecraft.cs / Market.cs / Briefing.cs 在 BridgeWindow.xaml.cs:1-197
  里只有分部类签名（其读取字段与 Python 一一对应，未逐行核对）

## ready.jsonl — 就绪（PORT-CONTRACT §3 的帧名；session.py 无发射点，字段为本项目自定的会话元数据）

- 第 1 行 event=ready：来源 基线源代码/Archipelago/session.py:132-409

## route.jsonl — 星图航线（session.report_snapshot 整帧）

- 第 1 行 event=ready：来源 基线源代码/Archipelago/session.py:132-409
- 第 2 行 event=route（commander=raynor）：来源 基线源代码/Archipelago/session.py:363-407、基线源代码/Archipelago/route_view.py:1-53、基线源代码/Desktop/BridgeWindow.xaml.cs:67-92

## shop.jsonl — 商店（Shop.snapshot）

- 第 1 行 event=ready：来源 基线源代码/Archipelago/session.py:132-409
- 第 2 行 event=shop（commander=raynor）：来源 基线源代码/Archipelago/session.py:582-589、基线源代码/Archipelago/shop.py:28-133、基线源代码/Archipelago/inventory.py:6-10、基线源代码/Desktop/BridgeWindow.xaml.cs:106

## inventory.jsonl — 背包（Inventory.snapshot）

- 第 1 行 event=ready：来源 基线源代码/Archipelago/session.py:132-409
- 第 2 行 event=inventory：来源 基线源代码/Archipelago/session.py:590-594、基线源代码/Archipelago/inventory.py:18-92、基线源代码/Desktop/BridgeWindow.xaml.cs:107-108

## facility.jsonl — 指挥官设施（Facility.snapshot，六个指挥官各一帧）

- 第 1 行 event=ready：来源 基线源代码/Archipelago/session.py:132-409
- 第 2 行 event=facility（commander=raynor）：来源 基线源代码/Archipelago/session.py:541-546、基线源代码/Archipelago/facility.py:89-143、基线源代码/Archipelago/facility.py:104-114、基线源代码/Backend/slay_raynor_bounty.py:441-454、基线源代码/Desktop/BridgeWindow.xaml.cs:102
- 第 3 行 event=facility（commander=kerrigan）：来源 基线源代码/Archipelago/session.py:541-546、基线源代码/Archipelago/facility.py:89-143、基线源代码/Archipelago/facility.py:129-133、基线源代码/Backend/slay_commanders.py:449-450、基线源代码/Backend/slay_commanders.py:452-468、基线源代码/Desktop/BridgeWindow.xaml.cs:102
- 第 4 行 event=facility（commander=artanis）：来源 基线源代码/Archipelago/session.py:541-546、基线源代码/Archipelago/facility.py:89-143、基线源代码/Archipelago/facility.py:134-137、基线源代码/Backend/slay_commanders.py:16、基线源代码/Backend/slay_commanders.py:138-151、基线源代码/Desktop/BridgeWindow.xaml.cs:102
- 第 5 行 event=facility（commander=mengsk）：来源 基线源代码/Archipelago/session.py:541-546、基线源代码/Archipelago/facility.py:89-143、基线源代码/Archipelago/facility.py:115-120、基线源代码/Backend/slay_mengsk_statecraft.py:673、基线源代码/Desktop/BridgeWindow.xaml.cs:102
- 第 6 行 event=facility（commander=stukov）：来源 基线源代码/Archipelago/session.py:541-546、基线源代码/Archipelago/facility.py:89-143、基线源代码/Archipelago/facility.py:121-128、基线源代码/Archipelago/facility.py:129-133、基线源代码/Backend/slay_commanders.py:452-468、基线源代码/Desktop/BridgeWindow.xaml.cs:102
- 第 7 行 event=facility（commander=dehaka）：来源 基线源代码/Archipelago/session.py:541-546、基线源代码/Archipelago/facility.py:89-143、基线源代码/Archipelago/facility.py:99-103、基线源代码/Desktop/BridgeWindow.xaml.cs:102

## primal.jsonl — 进化腔（PrimalChamber.snapshot）

- 第 1 行 event=ready：来源 基线源代码/Archipelago/session.py:132-409
- 第 2 行 event=primal：来源 基线源代码/Archipelago/session.py:487-513、基线源代码/Archipelago/primal_chamber.py:78-127、基线源代码/Backend/slay_dehaka_genetics.py:582-599、基线源代码/Backend/slay_dehaka_genetics.py:547-571

## mengsk_fiscal.jsonl — 帝国财政（ui_snapshot + running）

- 第 1 行 event=ready：来源 基线源代码/Archipelago/session.py:132-409
- 第 2 行 event=mengsk_fiscal：来源 基线源代码/Archipelago/session.py:514-535、基线源代码/Backend/slay_mengsk_statecraft.py:1547-1711、基线源代码/Backend/slay_mengsk_statecraft.py:848-867、基线源代码/Backend/slay_mengsk_statecraft.py:126-132、基线源代码/Desktop/MengskStatecraft.cs:36-140

## mengsk_policy.jsonl — 帝国政策（ui_snapshot + running）

- 第 1 行 event=ready：来源 基线源代码/Archipelago/session.py:132-409
- 第 2 行 event=mengsk_policy：来源 基线源代码/Archipelago/session.py:514-535、基线源代码/Backend/slay_mengsk_statecraft.py:1547-1711、基线源代码/Backend/slay_mengsk_statecraft.py:848-867、基线源代码/Backend/slay_mengsk_statecraft.py:126-132、基线源代码/Desktop/MengskStatecraft.cs:36-140

## choices.jsonl — 选项帧（事件场景 / 战后奖励 / 待领取物资 / 军需补给点）

- 第 1 行 event=ready：来源 基线源代码/Archipelago/session.py:132-409
- 第 2 行 event=choices：来源 基线源代码/Archipelago/session.py:709-738、基线源代码/Archipelago/event_copy.py:14-111、基线源代码/Archipelago/event_copy.py:117-124、基线源代码/Desktop/BridgeWindow.xaml.cs:109-110
- 第 3 行 event=choices：来源 基线源代码/Archipelago/session.py:316-320、基线源代码/Archipelago/rewards.py:23-110、基线源代码/Desktop/BridgeWindow.xaml.cs:127-154
- 第 4 行 event=choices：来源 基线源代码/Archipelago/session.py:470-476
- 第 5 行 event=choices：来源 基线源代码/Archipelago/session.py:699-701、基线源代码/Archipelago/supply_cache.py:6-23

## briefing.jsonl — 任务简报（show_briefing + mission_model + battle_rows）

- 第 1 行 event=ready：来源 基线源代码/Archipelago/session.py:132-409
- 第 2 行 event=briefing：来源 基线源代码/Archipelago/session.py:209-226、基线源代码/Backend/slay_mission_briefing.py:51-93、基线源代码/Desktop/BattleUI/effects.py:14-152、基线源代码/Backend/slay_mission_briefing.py:25-48、基线源代码/Desktop/BridgeWindow.xaml.cs:94-96

## event_detail.jsonl — 条目详情（event_copy.detail）

- 第 1 行 event=ready：来源 基线源代码/Archipelago/session.py:132-409
- 第 2 行 event=event_detail：来源 基线源代码/Archipelago/session.py:463-466、基线源代码/Archipelago/event_copy.py:126-140、基线源代码/Archipelago/inventory.py:6-10、基线源代码/Desktop/BridgeWindow.xaml.cs:97

## effects.jsonl — 效果历史（effect_history）

- 第 1 行 event=ready：来源 基线源代码/Archipelago/session.py:132-409
- 第 2 行 event=effects：来源 基线源代码/Archipelago/session.py:467-469、_素材库/Runtime/Archipelago/slay_events.py:588-604、基线源代码/Desktop/BridgeWindow.xaml.cs:98

## notice.jsonl — 提示（gui_error / 战斗锁定通告）

- 第 1 行 event=ready：来源 基线源代码/Archipelago/session.py:132-409
- 第 2 行 event=notice：来源 基线源代码/Archipelago/session.py:153、基线源代码/Archipelago/session.py:34-35、基线源代码/Desktop/BridgeWindow.xaml.cs:111-113

## console.jsonl — 控制台一行（processor.output / 自动存档）

- 第 1 行 event=ready：来源 基线源代码/Archipelago/session.py:132-409
- 第 2 行 event=console：来源 基线源代码/Archipelago/session.py:188、基线源代码/Archipelago/session.py:295

## save_prompt.jsonl — 存档命名（save_prompt）

- 第 1 行 event=ready：来源 基线源代码/Archipelago/session.py:132-409
- 第 2 行 event=save_prompt：来源 基线源代码/Archipelago/session.py:443-444、基线源代码/Archipelago/session.py:250-258、基线源代码/Desktop/BridgeWindow.xaml.cs:93

## launch.jsonl — 启动关卡（launch）

- 第 1 行 event=ready：来源 基线源代码/Archipelago/session.py:132-409
- 第 2 行 event=launch：来源 基线源代码/Archipelago/session.py:676-687、基线源代码/Desktop/BridgeWindow.xaml.cs:115

## error.jsonl — 错误（__main__ 兜底）

- 第 1 行 event=ready：来源 基线源代码/Archipelago/session.py:132-409
- 第 2 行 event=error：来源 基线源代码/Archipelago/session.py:804-816、基线源代码/Desktop/BridgeWindow.xaml.cs:114
