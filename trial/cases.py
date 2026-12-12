"""夜班热线两路转写试线 · 二十张已核地址留单与脚本化事件。

数据口径（题目给定，不得改动计数语义）：

* 第 3 张 ``slip-t03`` 是鲤鱼巷 10032 号：甲路原话「鱼仔巷一万零三十二号」，
  乙路原话「鱼仔巷10032号」，两路都必须认到 10032（而不是 32）。
* 其余 19 张里，甲路只有 ``slip-t07`` 一张听成邻家 ``slip-t08`` 的号（错址 1 户）。
* 乙路有 ``slip-t11``、``slip-t14`` 两张没听到号（回拨 2 通），其余全对。
* ``slip-t17`` 承担途中地址更正：开场快照里是沅溪巷 1088，更正记录把同音巷名
  订正为源溪巷；到达场仍按开场门牌判，下一场起两路都认更正后的地址。
"""

from dataclasses import dataclass, field

TRIAL_NIGHT = "2026-12-11"
SESSION_PREFIX = "SX-20261211"

# 晚班资源与上岗闸门：错址超过 1 户、或回拨超过 2 通的线路不能上班。
CAPACITY = {
    "max_wrong_address": 1,
    "max_callbacks": 2,
    "evening_callback_calls": 2,
    "patrol_correction_households": 1,
}

ROUTE_LABELS = {"A": "甲路", "B": "乙路"}
ROUTE_FULL = {"A": "甲路（第一路电话转写）", "B": "乙路（第二路电话转写）"}

# 新增街巷/门牌区段（d-north 北埠与 fixtures/desk.json 的 d-north 同一区划）。
# road-carp（鲤鱼巷 2–62 偶数）由 desk 夹具提供，slip-t01 使用它。
TRIAL_ROADS = [
    {"ref": "road-carp-high", "official": "鲤鱼巷", "first_no": 10002, "last_no": 10052,
     "parity": "even", "districts": "d-north"},
    {"ref": "road-yueya", "official": "月牙巷", "first_no": 1, "last_no": 27,
     "parity": "odd", "districts": "d-north"},
    {"ref": "road-qinghe-low", "official": "清河巷", "first_no": 2, "last_no": 80,
     "parity": "even", "districts": "d-north"},
    {"ref": "road-yuanxi-high", "official": "沅溪巷", "first_no": 1002, "last_no": 1098,
     "parity": "even", "districts": "d-north"},
    {"ref": "road-shigu", "official": "石鼓巷", "first_no": 2, "last_no": 48,
     "parity": "even", "districts": "d-north"},
    {"ref": "road-huai-an", "official": "槐安巷", "first_no": 2, "last_no": 40,
     "parity": "even", "districts": "d-north"},
    {"ref": "road-tonghua", "official": "桐花巷", "first_no": 2, "last_no": 60,
     "parity": "even", "districts": "d-north"},
    {"ref": "road-banqiao", "official": "板桥巷", "first_no": 1, "last_no": 31,
     "parity": "odd", "districts": "d-north"},
    {"ref": "road-denglong", "official": "灯笼巷", "first_no": 3, "last_no": 39,
     "parity": "odd", "districts": "d-north"},
    {"ref": "road-heping", "official": "和平巷", "first_no": 2, "last_no": 100,
     "parity": "even", "districts": "d-north"},
]

# 口语地名证。鱼仔巷→鲤鱼巷的低段证 a-carp 由 desk 夹具提供；这里补高段证。
TRIAL_ALIASES = [
    {"ref": "a-carp-high", "spoken": "鱼仔巷", "locale": "local", "reviewed": True,
     "evidence": "北埠老门牌照片第8页补证：鲤鱼巷万号段", "roads": "road-carp-high"},
    {"ref": "a-yuanxi", "spoken": "沅溪巷", "locale": "local", "reviewed": True,
     "evidence": "沅溪巷高段门牌拓片第3页", "roads": "road-yuanxi-high"},
]

TRIAL_EDITION = {
    "ref": "release-trial", "edition": 8, "effective": TRIAL_NIGHT,
    "approver": "夜班试线审订席", "aliases": "a-carp",
}

# 二十张已经核过地址的留单。transcripts 是甲、乙两路听下来的原话。
SLIPS = [
    {"ref": "slip-t01", "road_ref": "road-carp", "house_no": 32,
     "incoming": "鱼仔巷三十二号",
     "transcripts": {"A": "鱼仔巷三十二号", "B": "鱼仔巷32号"}, "role": "carp-32"},
    {"ref": "slip-t02", "road_ref": "road-carp", "house_no": 46,
     "incoming": "鱼仔巷四十六号",
     "transcripts": {"A": "鱼仔巷四十六号", "B": "鱼仔巷46号"}, "role": "normal"},
    {"ref": "slip-t03", "road_ref": "road-carp-high", "house_no": 10032,
     "incoming": "鱼仔巷一万零三十二号",
     "transcripts": {"A": "鱼仔巷一万零三十二号", "B": "鱼仔巷10032号"}, "role": "special-10032"},
    {"ref": "slip-t04", "road_ref": "road-yueya", "house_no": 9,
     "incoming": "月牙巷九号",
     "transcripts": {"A": "月牙巷九号", "B": "月牙巷9号"}, "role": "normal"},
    {"ref": "slip-t05", "road_ref": "road-qinghe-low", "house_no": 24,
     "incoming": "清河巷二十四号",
     "transcripts": {"A": "清河巷二十四号", "B": "清河巷24号"}, "role": "normal"},
    {"ref": "slip-t06", "road_ref": "road-shigu", "house_no": 16,
     "incoming": "石鼓巷十六号",
     "transcripts": {"A": "石鼓巷十六号", "B": "石鼓巷16号"}, "role": "normal"},
    # 甲路把这一张听成邻家 t08 的 20 号 —— 甲路唯一错址。
    {"ref": "slip-t07", "road_ref": "road-huai-an", "house_no": 18,
     "incoming": "槐安巷十八号",
     "transcripts": {"A": "槐安巷二十号", "B": "槐安巷十八号"}, "role": "a-wrong-neighbor"},
    # t07 的邻家：甲路 t07 的错指目标，同时也是 t08 自己的原单。
    {"ref": "slip-t08", "road_ref": "road-huai-an", "house_no": 20,
     "incoming": "槐安巷二十号",
     "transcripts": {"A": "槐安巷二十号", "B": "槐安巷20号"}, "role": "neighbor-target"},
    {"ref": "slip-t09", "road_ref": "road-huai-an", "house_no": 30,
     "incoming": "槐安巷三十号",
     "transcripts": {"A": "槐安巷三十号", "B": "槐安巷30号"}, "role": "normal"},
    {"ref": "slip-t10", "road_ref": "road-qinghe-low", "house_no": 58,
     "incoming": "清河巷五十八号",
     "transcripts": {"A": "清河巷五十八号", "B": "清河巷58号"}, "role": "normal"},
    # 乙路没听到号 —— 回拨第 1 通。
    {"ref": "slip-t11", "road_ref": "road-tonghua", "house_no": 12,
     "incoming": "桐花巷十二号",
     "transcripts": {"A": "桐花巷十二号",
                     "B": "桐花巷，号数没听真，只记得巷口有棵梧桐树"}, "role": "b-callback-1"},
    {"ref": "slip-t12", "road_ref": "road-tonghua", "house_no": 36,
     "incoming": "桐花巷三十六号",
     "transcripts": {"A": "桐花巷三十六号", "B": "桐花巷36号"}, "role": "normal"},
    {"ref": "slip-t13", "road_ref": "road-banqiao", "house_no": 15,
     "incoming": "板桥巷十五号",
     "transcripts": {"A": "板桥巷十五号", "B": "板桥巷15号"}, "role": "normal"},
    # 乙路没听到号 —— 回拨第 2 通（正好用满晚班两通额度）。
    {"ref": "slip-t14", "road_ref": "road-banqiao", "house_no": 7,
     "incoming": "板桥巷七号",
     "transcripts": {"A": "板桥巷七号",
                     "B": "板桥巷那边门牌号没听清，只听见说是巷尾"}, "role": "b-callback-2"},
    {"ref": "slip-t15", "road_ref": "road-yueya", "house_no": 21,
     "incoming": "月牙巷二十一号",
     "transcripts": {"A": "月牙巷二十一号", "B": "月牙巷21号"}, "role": "normal"},
    {"ref": "slip-t16", "road_ref": "road-shigu", "house_no": 44,
     "incoming": "石鼓巷四十四号",
     "transcripts": {"A": "石鼓巷四十四号", "B": "石鼓巷44号"}, "role": "normal"},
    # 途中更正卡：开场为沅溪巷1088；更正后同音巷名订正为源溪巷1088。
    {"ref": "slip-t17", "road_ref": "road-yuanxi-high", "house_no": 1088,
     "incoming": "沅溪巷一千零八十八号",
     "transcripts": {"A": "沅溪巷一千零八十八号", "B": "沅溪巷1088号"},
     "role": "mid-correction"},
    {"ref": "slip-t18", "road_ref": "road-denglong", "house_no": 13,
     "incoming": "灯笼巷十三号",
     "transcripts": {"A": "灯笼巷十三号", "B": "灯笼巷13号"}, "role": "normal"},
    {"ref": "slip-t19", "road_ref": "road-denglong", "house_no": 27,
     "incoming": "灯笼巷二十七号",
     "transcripts": {"A": "灯笼巷二十七号", "B": "灯笼巷27号"}, "role": "normal"},
    {"ref": "slip-t20", "road_ref": "road-heping", "house_no": 76,
     "incoming": "和平巷七十六号",
     "transcripts": {"A": "和平巷七十六号", "B": "和平巷76号"}, "role": "normal"},
]

# 晚到的原单地址更正记录：在第 11 场开场快照之后、判词之前送达。
CORRECTION_ARRIVAL_CHANGHAO = 11
ADDRESS_CORRECTION = {
    "kind": "address_correction",
    "order_ref": "slip-t17",
    "record_ref": "correction-slip-t17-20261211",
    "reason": "门牌勘误：高段同音巷名『沅溪巷』应为『源溪巷』，1088 号不变",
    "old": {"road_ref": "road-yuanxi-high", "road": "沅溪巷", "house_no": 1088,
            "address": "北埠 沅溪巷1088号"},
    "new_road": {"ref": "road-yuanxi-corrected", "official": "源溪巷", "first_no": 1002,
                 "last_no": 1098, "parity": "even", "districts": "d-north"},
    "alias_relink": {"ref": "a-yuanxi", "spoken": "沅溪巷", "locale": "local",
                     "reviewed": True,
                     "evidence": "同音街巷名更正：沅溪巷高段实为源溪巷（门牌勘误单）",
                     "roads": "road-yuanxi-corrected", "expected_revision": 1},
    "slip_revision": {"ref": "slip-t17", "house_no": 1088,
                      "incoming": "沅溪巷一千零八十八号", "purpose": "问路",
                      "editions": "release-north", "roads": "road-yuanxi-corrected",
                      "expected_revision": 1, "source": "原单地址更正记录"},
    "new": {"road_ref": "road-yuanxi-corrected", "road": "源溪巷", "house_no": 1088,
            "address": "北埠 源溪巷1088号"},
}

# 定班回执通道脚本：第 10 场回执送达后中断，第 11–20 场回执失败，随后恢复补投。
RECEIPT_OUTAGE_AFTER_CHANGHAO = 10


def slip_by_ref(ref):
    for slip in SLIPS:
        if slip["ref"] == ref:
            return slip
    raise KeyError(ref)


@dataclass(frozen=True)
class RouteCase:
    code: str
    label: str
    transcripts: dict = field(default_factory=dict)
