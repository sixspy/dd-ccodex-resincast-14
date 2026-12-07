# 树脂冷铸模具台（resincast）

**所属领域**：应用开发 · 全栈  
**题材**：树脂冷铸浇注、固化房、硬度质检与料桶库存。

## 架构要点

- **前端**：指标仪表盘（KPI 瓦片：在浇注 / 固化中 / 待脱模 / 合格待出）+ 模态框动作（开浇注、占模具）；琥珀色树脂工业主题；非看板列、非时间轴、非侧栏向导。
- **后端模块**：`casting/jobs.py`、`cure/bays.py`、`qa/hardness.py`、`inventory/pails.py`、`portal/auth.py`
- **动作向 API**：`/api/metrics/summary`、`/api/jobs`、`/api/actions/pour`、`/api/actions/claim-mold`、`/api/qa/samples`

## 登录

- 工号 `cast01`，口令 `cast01`

## 一键起栈（交付）

```bash
docker compose up -d --build
```

浏览器访问：`http://localhost:13711`

## 本地开发

```bash
python -m venv .venv
.venv\\Scripts\\activate
pip install -r requirements.txt
set RESINCAST_DB=data\\resincast.sqlite3
uvicorn backend.main:app --reload --port 13711
```

## 测试

```bash
pytest -q
```

## 开切空桩

见 [CUTS.md](./CUTS.md) 与 `backend/open_cuts/`（15 项）。