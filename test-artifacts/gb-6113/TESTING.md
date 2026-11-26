# gb-6113 验收记录：压雪班同步写入窗口 · 维护窗更正交班

验收日期：2026-11-26
验收方式：本机无 Docker，使用独立 Python 3.11 虚拟环境（FastAPI/SQLAlchemy/PyJWT/httpx）+ SQLite 文件库 + 假 Redis；前端用 Node 22 + jsdom 冒烟。生产目标仍为 docker-compose 中的 PostgreSQL 16。

## 需求对应

| 规则 | 实现位置 |
|---|---|
| 回放用入队时的版本，更正期间照常接单 | `runs.snapshot_payload/snapshot_seq`；`services/runs.py` 入队冻结；`services/execution.py` 用快照回放 |
| 故障前维护窗有变化的批次先暂停交班 | `domain/correction.py:maintenance_changed`（故障点截断比对）；`services/handoff.py:plan_wave` 置 `paused` |
| 再用最新版重算 | `services/handoff.py` + worker 重算队列；`domain/correction.py:recompute` |
| 答复路径或可恢复凭条变了就撤回交班，原批次和签字留档 | `recompute` 按写入号比对「答复路径」「恢复时缺失」；`withdrawn` 不删原 result/review，重算结果存 `recomputes` 表 |
| 两份更正同时提交以登记顺序为准 | `corrections.seq` 单调递增；PG 咨询锁 + seq 唯一约束 + 控制器整事务重试 |
| 旧版核验晚完成也不能放行 | `handoff._process` 发现更新 seq 即标 `skipped`，结论只由最新版给出 |
| 运行结果标明能否交班及原因 | `runs.handoff`(cleared/paused/renewed/withdrawn) + `handoff_reason`；前端证据页横幅、批次页、更正页均展示 |

## 自动化验证结果

### 后端领域单测 `test_domain_correction.py`（14 项）

- 故障后维护窗变化不触发；故障时刻收口的窗按「等于故障时刻计入已发生」截断
- 拆窗等等效覆盖触发重算但结果无差异；缩短故障前窗产生 SN-108/109/110 差异
- 非维护窗字段（flush_ms、promotion）不算维护窗变化
- 重算差异按写入号匹配，不依赖数组顺序

### 后端端到端 `e2e_correction.py`（51 项，8 个场景）

1. 更正前完成批次：暂停 → 重算 → 撤回，原结果与重算结果分别留档，原因含变化写入号
2. 更正期间接单：新批次冻结最新 seq，按入队版本回放，不被旧更正重算
3. 两份更正同批：产生 seq=1/2 两条排队任务，旧版 `skipped`（原因指向更新版本），最终结论只由最新版给出
4. 仅故障后变化不触发；等效窗重算无差异 → `renewed` 恢复交班
5. 排队期间登记更正：批次照常按冻结版本完成，完成后自动挂入最新版重算并暂停
6. 撤回后原签字留档、禁止新签署（409）；暂停也禁止签署；`renewed` 后可签署
7. 非法更正（维护窗重叠）422 拒绝，序号不跳号
8. HTTP API 冒烟：登录、提交批次、登记更正、查询交班状态、重算历史、导出含 handoff/recomputes、撤回签署 409

### 并发登记 `test_concurrent_seq.py`

8 线程并发登记更正，seq 落库为 1..8 唯一且连续，无 IntegrityError 外泄。

### 前端冒烟 `frontend_smoke.mjs`（15 项，jsdom）

- 更正页：登记顺序表、交班总览（撤回/暂停/放行徽章与原因）、登记表单（只读角色不可见）、重算留档含跳过原因
- 证据页：撤回横幅且不渲染签署表单、重算留档展示；renewed 状态可签署
- 批次页：交班结论、入队冻结版本、重算留档表

全部合计 80 项检查通过（14 + 51 + 1 并发 + 15，含 Python 编译检查与 24 个前端模块导入解析）。

## 典型运行结论（基线剧本，北坡窗 [40,120]→[40,80]，timeout=25，crash=105）

- 交班状态：`withdrawn`（撤回交班）
- 原因：更正 #1 重算发现答复路径或可恢复凭条变化（SN-108、SN-109、SN-110），撤回交班，原批次与签字留档
- 原批次 result/digest 保持不变；重算结果与新 digest 存于 `recomputes` 表并随导出证据下载

## 待真实环境复核

- PostgreSQL 下 `pg_advisory_xact_lock` 串行化与 v002 幂等迁移（SQLite 无法验证咨询锁，已用唯一约束+重试在 SQLite 等价验证）
- `docker compose up -d --build --wait` 全栈健康探针与前端 Nginx 路由
