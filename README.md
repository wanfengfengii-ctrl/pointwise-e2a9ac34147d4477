# 双席打击乐教室课务服务

教师把口令拍谱登记为练习，课务员为两席开轮。席端取得派发后可以断联采记，回传可独立送达。课务结课时用两席完整的本窗凭据确定各自的第一击或缺拍。教师可以在重开后按原号复领，或按班次读取正式讲评件。

## 运行和回归

需要 Python 3.11，使用标准库。控制台物化工程后提供回归入口。

```sh
python3 -B check_project.py
python3 -B -m tests.test_workday
```

演练启动中心和两席 HTTP 服务，在独立临时目录建三份 SQLite 库，显式登记 `samples/workday.json` 中的拍谱。演练先查待核，再补交两席凭据，最后核对重开后的原首执和讲评册。`POINTWISE_SCENARIO` 行来自业务断言之后。`python3 -B shared_beat_demo.py --protected` 用同一试课输入跑限披露链路。

单独运行时，在三个终端使用同一个临时运行目录。把下例的 `RUN_DIR` 设为该目录的绝对路径。每次开课可选择已有库继续工作或用新目录开始。服务启动只建缺少的数据库对象，样例不会自动导入。

```sh
python3 -B -m app.scores.classroom_http --db "$RUN_DIR/classroom.sqlite3" --port 8000
python3 -B -m app.station.local_http --db "$RUN_DIR/left.sqlite3" --seat left --classroom http://127.0.0.1:8000 --port 8001
python3 -B -m app.station.local_http --db "$RUN_DIR/right.sqlite3" --seat right --classroom http://127.0.0.1:8000 --port 8002
```

## JSON HTTP 入口

各入口使用 POST，传 UTF-8 JSON 对象。服务绑定本机回环地址，用于受信任的教室进程。首次领用派发需要中心可达。已经领用的席端重开、采记及出件使用本地库，中心只凭实收记录办理结课。

| 中心入口 | 请求字段 | 结果 |
|---|---|---|
| `/save_score` | `name`, `beats`, `exercises`，每项为 `exercise_id`, `first`, `last` | 拍谱 `version` 及完整定义 |
| `/score_version` | `version` | 指定正式版本 |
| `/start_round` | `version`, `class_id`, `seats`（按呈现次序给两个不同的席名），可选 `protected_exercise` | `round_id`、冻结拍谱和两份派发 |
| `/round` | `round_id` | 本轮冻结定义及派发 |
| `/assignment` | `assignment_id` | 原派发及冻结拍谱 |
| `/receive` | 原样传入席端 `report` 对象 | 固定 `receipt_id` 与原报告 |
| `/submit_shared` | `submission_id`, `round_id`, `exercise_id`, `submission` | `submission_id`、`receipt_id` |
| `/reports` | `round_id`, `seat` | 该轮席的实收列表和按原序去重的 `strikes` |
| `/finish` | `request_id`, `round_id`, `exercise_id` | `pending` 或 `signed` |
| `/lookup` | `request_id` 或 `class_id`，择一 | 原请求状态或讲评册 |

| 席端入口 | 请求字段 | 结果 |
|---|---|---|
| `/open_station` | `round_id`, `assignment_id`, `station_id` | 本局部轮次、拍谱、当前位置和下一原序 |
| `/act` | `station_id`, `action_id`, `kind`（`advance` 或 `strike`）, `beat` | 原动作结果及可单独回传的 `report` |
| `/collect` | `station_id`, `first`, `last` | 稳定闭窗凭据 `report` |
| `/shared_window` | `station_id`, `exercise_id` | 本席闭窗原号 `window_id` 与可转交材料 `material` |
| `/prepare_shared` | `station_id`, `exercise_id`, `peer_material` | 可交课务台的完整 `submission` |

JSON 数值 `beats`、`beat`、`first`、`last` 和轮次、版本号均使用整数。拍窗首尾均含，必须满足 `1 <= first <= last <= beats`。练习号在同一版本内唯一。两席可在同拍各记多击，席端给每击分配独立原击打号 `strike_id` 和递增原序 `ordinal`。游标初始为 1，推进可跳过静默拍，也可停留当前拍，倒退非法。N+1 是最后一拍闭合的位置，实际敲击必须发生在当前可击打拍。相同动作号原参复领，即使已经过拍。窗口仅在游标严格超过尾拍后可收集。一次闭窗出件包含其闭区间内全部击打，空窗的 `strikes` 是空数组。

实收顺序只用于查阅。回传自带 `round_id`、`seat`、`assignment_id`、`station_id` 和 `report_id`。`strike` 类型携带单击，`progress` 类型携带游标观察，`window` 类型携带闭区间和完整击打数组。中心核对正式派发。原回传号重投保持原实收，改参或错归属拒绝。孤立击打、裸走拍、其他范围的凭据和只到一席的本窗凭据均不足以首次签发。中心在两席本窗材料都到达后分别按 `(beat, ordinal)` 取第一击，任一席确证空窗时结课结论为 `missing`，两席均有击打时为 `in_sync`。逐席结果引用用来裁决的实收号、原报告及原击打号。缺拍销项引用该席的空窗实收。

`pending` 只返回业务状态和原请求绑定，无 `receipt`。`signed` 附原 `receipt`、`verdict` 及逐席 `seats`，首次签发与入册原子完成。同号同参续办或复领，同号异参拒绝。班次讲评册按结课请求号排序，只包含已签件。未知轮次、练习、派发、查档号或班次返回 404。参数、拍窗及非法推进返回 400。归属与重投冲突返回 409。未闭窗返回 409 和 `not_ready`，首次开席时中心不可达返回 503。

开轮可带 `protected_exercise` 指定一个限披露练习，其窗与同轮其他练习以闭区间相交即整次开轮返回 409。该轮内两席经 `/shared_window` 各取稳定闭窗原号与材料，经 `/prepare_shared` 合成为完整交件，交 `/submit_shared` 核收。材料只由受信席端生成，调用方原样转交，中心可在课务台恢复后仅凭交件独立核收。结课用 `/finish` 原三字段：无有效双席交件时维持 `pending` 且不入册；齐备后签两席共同实击拍中的最早者，各取本席该拍原序第一击，结论 `in_sync`；无共同拍则 `no_shared_beat` 且采用明细为空。已签结果增加冻结谱版 `version`，`seats` 按派发顺序含 `seat`、`window_id` 与采用击的 `strike_id`、`beat`、`ordinal`（无共同拍时三者均为 `null`）。受保护窗内的原 `/receive` 单击、以及拍界与该窗相交的普通闭窗报件整份返回 409，不入账也不回显击打明细；普通走拍与不相交报件照旧。
