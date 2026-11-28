# HTTP 接口

浏览器默认接收 HTML。程序请求用 `Accept: application/json` 读取相同业务结果。提交支持 `application/json` 对象及 `application/x-www-form-urlencoded`。表单的 `strokes`、`masks`、`points` 为 JSON 文本，JSON 请求中它们是数组。数字编号与版次使用十进制整数，装配平移和几何以毫米计。片样号、工作号和配准点名称采用去首尾空白后的文字。浏览器上的写入表单与以下接口相同。

| 操作 | 方法与路径 | 输入与返回 |
| --- | --- | --- |
| `pattern_import` | `POST /patterns` | `pattern`, `strokes`, `masks`, `points`。`strokes` 非空，每笔四个整数且两端不同；`masks` 中每个矩形四个整数且两边为正；`points` 中每组为名称和两个整数且没有重名。后两项可省略。续描另交 `source_revision_id`（同片来源修订号，缺失返回 404）和 `stroke_sources`（与 `strokes` 等长的数组，逐项填来源修订中从 1 开始的笔次或 `null`）。同来源笔至多承接一笔，承接笔须同向、共线且不越出来源笔，否则 422 且整次不增修订；`null` 表示新笔。201 返回 `revision`，内含全局 `id`、片样 `pattern`、片样内 `number`、几何和每笔 `stroke_origins`（稳定原笔号 `stroke` 与原区间 `interval`）。 |
| 片样查询 | `GET /patterns?pattern=A`、`GET /revisions/1` | 按原号列 `revisions` 或按修订号返回 `revision`；省略原号列全体。 |
| `layout_write` | `POST /layout` | `work`, `version`, `face`, `front`, `a_revision_id`, `a_dx`, `a_dy`, `b_revision_id`, `b_dx`, `b_dy`。`face` 为 `front` 或 `back`，`front` 为正面上层片位 A 或 B。以 0 创建得 201，编辑得 200。返回 `layout`，其 `placements` 按正面从前至后排列。 |
| 装配查阅与配准 | `GET /layout?work=willow`、`POST /layout/alignment` | 查阅返回当前 `layout`、`proof_ids`、`repairs` 和 `release_ids`。未建立的工作显示创建表单，`layout` 为 null。配准提交装配表单的全部字段以及 `fixed_slot` 和 `point`。返回拟保存 `layout`、`moving_slot`、`world` 和 `offset`，预览不保存。 |
| 校样预览 | `GET /preview?work=willow` | 返回同版的 `layout` 与 `faces`。`faces` 含 `front` 与 `back`，各有无向 `segments` 和按片位的 `visible_counts`。一条线为两个端点，端点坐标是规范分数字符串。 |
| `proof_issue` | `POST /proofs`、`GET /proofs/1` | 提交 `work`, `version`, `face`。201 返回 `proof`，内含 `id`、冻结 `layout`、`reviewed_face` 与 `faces`。查阅按出样号读取同一内容。 |
| `rework_submit` | `POST /repairs`、`GET /repairs/1` | 提交 `proof_id`, `slot`, `opinion`。201 返回 `repair`。目标片样和修订取自原出样，原样晚于当前装配编辑前生成也可正常派修。 |
| `rework_review` 报完工 | `POST /repairs/1/complete` | 提交 `revision_id`。200 返回 `repair`，从 `pending_completion` 推进到 `pending_review`。修订须同原片且晚于原修订。 |
| `rework_review` 复核 | `POST /repairs/1/review` | 提交 `proof_id`。200 返回 `repair`，从 `pending_review` 推进到 `reviewed`。使用同工作号、同片位、同修后修订的较晚出样。 |
| `archive_release` | `GET /archive/new?proof_id=1`、`POST /archive` | 查阅留样资格，提交 `proof_id`。201 返回 `release`，内含新 `id`、完整冻结 `proof`、适用的 `repairs`。 |
| `archive_lookup` | `GET /archive/1` | 按定样号返回同一 `release`。修改工作或服务重开后仍以原号领取。 |
| 逐笔选线 | `GET /proofs/1/stroke-choices?face=front` | 返回 `proof_id`、`face` 和 `segments`。每段含 `segment`、正长度 `line` 和 `options`；选项含 `option`、稳定原笔号 `stroke`、`slot`、`revision_id`、当时笔次 `position`、有向原区间 `interval` 和 `directed_line`。段在同支持线上按可见原笔集合变化分开，只列该段正长度可见的原笔。面别非法 422，出样未知 404。 |
| 逐笔返修登记 | `POST /stroke-repairs` | 交 `proof_id`、`face`、`segment`、`option`、`opinion`。201 返回 `note`（固定的首次所见）与 `placement`（当前落点）。选项与该出样面别/段不符或当前原区间已缺失返回 409，`current` 给当前装配且不留新意见；意见为空等 422，未知出样 404。 |
| 逐笔返修现况 | `GET /stroke-repairs/1` | 返回同一 `note` 与实时 `placement`。`placement` 含 `layout_version`、`face`、`status`（`visible`/`partial`/`hidden`/`missing`）和按坐标排序的正长度可见 `segments`。 |
| 逐笔签出 | `POST /stroke-repairs/1/issue` | 无业务输入。按当前装配核定，整段可见才 201 返回 `ticket`（含单号 `id`、固定 `note` 与固定实签 `placement`）；遮挡或缺失 409 并回显 `placement`，不产新单。 |
| 逐笔原单领取 | `GET /stroke-tickets/1` | 按单号返回同一 `ticket`。改稿、移位或服务重开后仍按号领回固定的实签面、版次、落点、所见出处和意见。未知单号 404。 |

无效输入 422，未知工作、修订、出样、返修或定样等引用 404。过期装配或出样及不符当前审阅面的出样返回 409，`current` 提供当前装配。完工或复核的状态及证据冲突返回 409，`repair` 提供未变的记录。留样遇欠项返回 409，`pending` 为按号排序的欠项，含待完工和待复核两种。缺少具名配准点返回 422，该工作位置保持。每个错误响应包含 `error`。

装配写入、出样、返修及留样分别在一个 SQLite 写事务中完成。独立调用 Python 业务写函数时，调用方先开启 SQLite 写事务并负责提交或回滚；HTTP 入口与样例装载负责这项边界。装配、出样、返修及定样使用独立的业务编号或工作号。
