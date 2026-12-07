"""模具型谱细目：按系列列举型腔参数（只读参考）。"""
from __future__ import annotations

from typing import Any

CAVITIES: list[dict[str, Any]] = [
    {'code': 'MOLD-A-01', 'series': 'RC-A', 'family': '叶轮', 'index': 1, 'nominal_kg': 0.95, 'vacuum_kpa': 86, 'cure_h': 5, 'surface': '布纹'},
    {'code': 'MOLD-A-02', 'series': 'RC-A', 'family': '叶轮', 'index': 2, 'nominal_kg': 1.1, 'vacuum_kpa': 87, 'cure_h': 6, 'surface': '光面'},
    {'code': 'MOLD-A-03', 'series': 'RC-A', 'family': '叶轮', 'index': 3, 'nominal_kg': 1.25, 'vacuum_kpa': 88, 'cure_h': 7, 'surface': '布纹'},
    {'code': 'MOLD-A-04', 'series': 'RC-A', 'family': '叶轮', 'index': 4, 'nominal_kg': 1.4, 'vacuum_kpa': 89, 'cure_h': 4, 'surface': '光面'},
    {'code': 'MOLD-A-05', 'series': 'RC-A', 'family': '叶轮', 'index': 5, 'nominal_kg': 1.55, 'vacuum_kpa': 85, 'cure_h': 5, 'surface': '布纹'},
    {'code': 'MOLD-A-06', 'series': 'RC-A', 'family': '叶轮', 'index': 6, 'nominal_kg': 1.7, 'vacuum_kpa': 86, 'cure_h': 6, 'surface': '光面'},
    {'code': 'MOLD-A-07', 'series': 'RC-A', 'family': '叶轮', 'index': 7, 'nominal_kg': 1.85, 'vacuum_kpa': 87, 'cure_h': 7, 'surface': '布纹'},
    {'code': 'MOLD-A-08', 'series': 'RC-A', 'family': '叶轮', 'index': 8, 'nominal_kg': 2.0, 'vacuum_kpa': 88, 'cure_h': 4, 'surface': '光面'},
    {'code': 'MOLD-A-09', 'series': 'RC-A', 'family': '叶轮', 'index': 9, 'nominal_kg': 2.15, 'vacuum_kpa': 89, 'cure_h': 5, 'surface': '布纹'},
    {'code': 'MOLD-A-10', 'series': 'RC-A', 'family': '叶轮', 'index': 10, 'nominal_kg': 2.3, 'vacuum_kpa': 85, 'cure_h': 6, 'surface': '光面'},
    {'code': 'MOLD-A-11', 'series': 'RC-A', 'family': '叶轮', 'index': 11, 'nominal_kg': 2.45, 'vacuum_kpa': 86, 'cure_h': 7, 'surface': '布纹'},
    {'code': 'MOLD-A-12', 'series': 'RC-A', 'family': '叶轮', 'index': 12, 'nominal_kg': 2.6, 'vacuum_kpa': 87, 'cure_h': 4, 'surface': '光面'},
    {'code': 'MOLD-B-01', 'series': 'RC-B', 'family': '阀体', 'index': 1, 'nominal_kg': 0.95, 'vacuum_kpa': 86, 'cure_h': 5, 'surface': '布纹'},
    {'code': 'MOLD-B-02', 'series': 'RC-B', 'family': '阀体', 'index': 2, 'nominal_kg': 1.1, 'vacuum_kpa': 87, 'cure_h': 6, 'surface': '光面'},
    {'code': 'MOLD-B-03', 'series': 'RC-B', 'family': '阀体', 'index': 3, 'nominal_kg': 1.25, 'vacuum_kpa': 88, 'cure_h': 7, 'surface': '布纹'},
    {'code': 'MOLD-B-04', 'series': 'RC-B', 'family': '阀体', 'index': 4, 'nominal_kg': 1.4, 'vacuum_kpa': 89, 'cure_h': 4, 'surface': '光面'},
    {'code': 'MOLD-B-05', 'series': 'RC-B', 'family': '阀体', 'index': 5, 'nominal_kg': 1.55, 'vacuum_kpa': 85, 'cure_h': 5, 'surface': '布纹'},
    {'code': 'MOLD-B-06', 'series': 'RC-B', 'family': '阀体', 'index': 6, 'nominal_kg': 1.7, 'vacuum_kpa': 86, 'cure_h': 6, 'surface': '光面'},
    {'code': 'MOLD-B-07', 'series': 'RC-B', 'family': '阀体', 'index': 7, 'nominal_kg': 1.85, 'vacuum_kpa': 87, 'cure_h': 7, 'surface': '布纹'},
    {'code': 'MOLD-B-08', 'series': 'RC-B', 'family': '阀体', 'index': 8, 'nominal_kg': 2.0, 'vacuum_kpa': 88, 'cure_h': 4, 'surface': '光面'},
    {'code': 'MOLD-B-09', 'series': 'RC-B', 'family': '阀体', 'index': 9, 'nominal_kg': 2.15, 'vacuum_kpa': 89, 'cure_h': 5, 'surface': '布纹'},
    {'code': 'MOLD-B-10', 'series': 'RC-B', 'family': '阀体', 'index': 10, 'nominal_kg': 2.3, 'vacuum_kpa': 85, 'cure_h': 6, 'surface': '光面'},
    {'code': 'MOLD-B-11', 'series': 'RC-B', 'family': '阀体', 'index': 11, 'nominal_kg': 2.45, 'vacuum_kpa': 86, 'cure_h': 7, 'surface': '布纹'},
    {'code': 'MOLD-B-12', 'series': 'RC-B', 'family': '阀体', 'index': 12, 'nominal_kg': 2.6, 'vacuum_kpa': 87, 'cure_h': 4, 'surface': '光面'},
    {'code': 'MOLD-C-01', 'series': 'RC-C', 'family': '罩壳', 'index': 1, 'nominal_kg': 0.95, 'vacuum_kpa': 86, 'cure_h': 5, 'surface': '布纹'},
    {'code': 'MOLD-C-02', 'series': 'RC-C', 'family': '罩壳', 'index': 2, 'nominal_kg': 1.1, 'vacuum_kpa': 87, 'cure_h': 6, 'surface': '光面'},
    {'code': 'MOLD-C-03', 'series': 'RC-C', 'family': '罩壳', 'index': 3, 'nominal_kg': 1.25, 'vacuum_kpa': 88, 'cure_h': 7, 'surface': '布纹'},
    {'code': 'MOLD-C-04', 'series': 'RC-C', 'family': '罩壳', 'index': 4, 'nominal_kg': 1.4, 'vacuum_kpa': 89, 'cure_h': 4, 'surface': '光面'},
    {'code': 'MOLD-C-05', 'series': 'RC-C', 'family': '罩壳', 'index': 5, 'nominal_kg': 1.55, 'vacuum_kpa': 85, 'cure_h': 5, 'surface': '布纹'},
    {'code': 'MOLD-C-06', 'series': 'RC-C', 'family': '罩壳', 'index': 6, 'nominal_kg': 1.7, 'vacuum_kpa': 86, 'cure_h': 6, 'surface': '光面'},
    {'code': 'MOLD-C-07', 'series': 'RC-C', 'family': '罩壳', 'index': 7, 'nominal_kg': 1.85, 'vacuum_kpa': 87, 'cure_h': 7, 'surface': '布纹'},
    {'code': 'MOLD-C-08', 'series': 'RC-C', 'family': '罩壳', 'index': 8, 'nominal_kg': 2.0, 'vacuum_kpa': 88, 'cure_h': 4, 'surface': '光面'},
    {'code': 'MOLD-C-09', 'series': 'RC-C', 'family': '罩壳', 'index': 9, 'nominal_kg': 2.15, 'vacuum_kpa': 89, 'cure_h': 5, 'surface': '布纹'},
    {'code': 'MOLD-C-10', 'series': 'RC-C', 'family': '罩壳', 'index': 10, 'nominal_kg': 2.3, 'vacuum_kpa': 85, 'cure_h': 6, 'surface': '光面'},
    {'code': 'MOLD-C-11', 'series': 'RC-C', 'family': '罩壳', 'index': 11, 'nominal_kg': 2.45, 'vacuum_kpa': 86, 'cure_h': 7, 'surface': '布纹'},
    {'code': 'MOLD-C-12', 'series': 'RC-C', 'family': '罩壳', 'index': 12, 'nominal_kg': 2.6, 'vacuum_kpa': 87, 'cure_h': 4, 'surface': '光面'},
]


def lookup(code: str) -> dict[str, Any] | None:
    for row in CAVITIES:
        if row['code'] == code:
            return row
    return None


def list_by_series(series: str) -> list[dict[str, Any]]:
    return [c for c in CAVITIES if c['series'] == series]


def suggest_vacuum(code: str) -> float:
    row = lookup(code)
    return float(row['vacuum_kpa']) if row else 85.0
