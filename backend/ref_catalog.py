"""模具型谱、行业旁路与只读手册片段（加厚母仓）。"""
from __future__ import annotations

from typing import Any

MOLD_SERIES: list[dict[str, Any]] = [
    {
        "series": "RC-A",
        "name": "叶轮冷铸系列",
        "cavities": ["A1双叶面", "A2单叶面", "A3导流圈"],
        "vacuum_min_kpa": 90,
        "cure_hours": 6,
    },
    {
        "series": "RC-B",
        "name": "阀体冷铸系列",
        "cavities": ["B1三通", "B2弯通", "B3直桶"],
        "vacuum_min_kpa": 88,
        "cure_hours": 8,
    },
    {
        "series": "RC-C",
        "name": "罩壳冷铸系列",
        "cavities": ["C1上盖", "C2下座", "C3围框"],
        "vacuum_min_kpa": 85,
        "cure_hours": 5,
    },
]

RESIN_NOTE_BLOCKS: list[str] = [
    "聚氨酯浇材在低于15摄氏度时黏度上升，搅拌时间须按配方表延长两到三分钟。",
    "填料占比超过百分之三十五时真空排气时间不得少于九十秒。",
    "透明件浇铸须使用脱气料桶并在浇注前复检真空计零点。",
    "试铸批次须在库页单独打标，禁止与量产出库混戳。",
    "脱模剂喷涂后须等待表面溶剂挥发再进行合模，否则合模传感器误判到位。",
    "固化房探头每班次零点校准，断线状态禁止开启计时器。",
    "余料回称与浇注重量须同一称台同一笔事务内落账。",
    "硬度试样至少等待四小时方可从随模样条取样。",
    "影子隔离批次须转入隔离货架并保留可追工单号。",
    "整模报废须同步释放模具占用并清空固化房位绑定。",
]


def handbook_sections() -> list[dict[str, str]]:
    sections: list[dict[str, str]] = []
    for i, block in enumerate(RESIN_NOTE_BLOCKS, start=1):
        sections.append({"id": f"note-{i:02d}", "title": f"浇铸须知 {i}", "body": block})
    for spec in MOLD_SERIES:
        body = (
            f"系列 {spec['series']} {spec['name']}，型腔包括"
            f"{'、'.join(spec['cavities'])}；"
            f"真空下限 {spec['vacuum_min_kpa']} kPa，"
            f"标称固化 {spec['cure_hours']} 小时。"
        )
        sections.append(
            {
                "id": spec["series"],
                "title": spec["name"],
                "body": body,
            }
        )
    return sections


def mold_series_for_code(mold_code: str) -> dict[str, Any] | None:
    prefix = mold_code.split("-")[0] if "-" in mold_code else mold_code[:4]
    for spec in MOLD_SERIES:
        if prefix.startswith(spec["series"].replace("RC", "MOLD")):
            return spec
    if mold_code.startswith("MOLD-A"):
        return MOLD_SERIES[0]
    if mold_code.startswith("MOLD-B"):
        return MOLD_SERIES[1]
    if mold_code.startswith("MOLD-C"):
        return MOLD_SERIES[2]
    return None


def vacuum_hint_for_mold(mold_code: str) -> float:
    spec = mold_series_for_code(mold_code)
    return float(spec["vacuum_min_kpa"]) if spec else 85.0