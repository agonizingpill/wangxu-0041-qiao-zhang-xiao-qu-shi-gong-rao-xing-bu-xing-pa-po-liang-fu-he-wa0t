# 桥账 · 小区施工绕行步行爬坡量复核

南庭里小区修理第六院步道时，物业与巡查员要复核实际绕行。过去的图纸坡度与手持仪表抄表分开，路线可能踩到临时封闭的连线，超过设备量程时抄表会将截尾视为实测。桥账把封闭点、逐段核路、量程补测和绕行告示串起来。

```sh
cp .env.example .env
docker compose up -d --build --wait
docker compose exec -T backend python -m scripts.seed_demo
curl http://127.0.0.1:18620/health
```

网关 18620、HTTP API 19620、数据库 18120。参数见 `GET /openapi.json`。向 `POST /auth/login` 登录，随后使用 Bearer token。管理员 `admin/admin-wangxu-demo` 登工作许可和签署告示，值班员 `operator/operator-wangxu-demo` 登坡段、派发估计和现场核路，阅读员 `viewer/viewer-wangxu-demo` 核对凭据。

1. 08:10 第六院工作准入 `WORK-S6` 记录 `GATE-SOUTH` 到 `HALL-LOW` 的直连封闭。
2. 08:30 丈量人员提报绕经 `STAIR-WEST` 的两段连接。第一段 35 m，实读 150 cm。
3. 第二段 60 m，图纸约 8.40% 坡度。仪表达到 450 cm 的上限，标为右删失。
4. 派发 worker 拟合。模型保持第一段 150 cm，用条件尾值估测第二段并给出试验数据摘要。
5. 09:20 从起点走完全程。第二段用长量程读数补得 680 cm。封闭点闯入、证据只记半段或未补测任一删失段均拒签。
6. 值班主管核认可走的独立巡查凭据，用 830 cm 的实际总爬升核对方案 900 cm 上限，并签发绕行告示。

Tobit 用标准正态似然拟合恰测高度，对达到 450 cm 的观测使用超过上限的概率。特征是图纸坡度乘坡段长度。删失预测取超过 450 cm 的条件期望。最终告示采用实测补录值，保留预测和原截断表示供复核。

五服务由 Python 3.11/FastAPI、PostgreSQL 16、Redis、worker 和 Nginx 组成。业务在 `backend/domain`，表约束在 `backend/migrations`，种子在 `backend/scripts/seed_demo.py`。角色见 `001_core.sql` 及 API 依赖，流转见 `010_road_closures.sql`、`grade_profiles.py`、`notice_gate.py`。本地开发通过 `pip install -r backend/requirements.txt` 安装，配置数据库、Redis、JWT，在 `backend` 启动 `uvicorn main:app` 和 `python -m core.queue_worker`。所有路线与阈值均为模拟班次。许可证见 [LICENSE](LICENSE)。
