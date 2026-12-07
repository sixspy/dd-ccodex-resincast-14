"""开切空桩：浇注重量与余料回称须同笔对齐（resincast-14 主链路）。

规则主实现落在 ``backend.weighing`` / ``backend.actions_svc``：
甲写法同事务整包对齐、乙写法影子差重后原子升正。本注册项保留
``/api/open-cuts`` 清单锚点，并在拿到 conn/job_id 上下文时
直接执行同一道对齐门禁，避免空桩与主链路两套口径。
"""
from __future__ import annotations

from backend.open_cuts import register


@register("pour_return_same_pen")
def enforce_stub(ctx: dict) -> None:
    conn = ctx.get("conn")
    job_id = ctx.get("job_id")
    if conn is not None and job_id is not None:
        from backend import weighing

        weighing.assert_job_aligned(conn, int(job_id))


def describe() -> str:
    return "浇注重量与余料回称须同笔对齐"
