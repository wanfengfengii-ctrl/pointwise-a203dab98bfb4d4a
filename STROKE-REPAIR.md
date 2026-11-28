# 逐笔返修

现有入口和普通整片业务见 `API.md`。下面的办理约定用于新增逐笔返修。网页可从片样修订续描，从冻结出样分别选择各面的原笔，再到返修页看现用面和领单。诊断与验收可用同一办理入口读取 JSON。

## 续描

`POST /patterns` 沿用原字段。续描时另交 `source_revision_id` 和 `stroke_sources`。前者是同一片样下所用的来源修订号，后者与本次 `strokes` 逐行对应，填来源修订中从 1 开始的笔次，填 `null` 表示新笔。表单中的 `stroke_sources` 和 `strokes` 一样用 JSON 数组文本。普通录入省略这两个字段，其中的每笔都是新笔。

同一来源笔在一次续描中至多承接一笔。承接笔可保持原样，或沿同向缩短在来源笔上。缺失的来源修订返回 404。跨片、重用同一来源笔、改变方向或越出来源笔等非法续描返回 422，整次录入不增修订。原区间始终以该笔最初的有向端点为 0 和 1。装配选择的实际修订决定哪些原区间仍在，另录一个尚未用于工作的新版不会改变现况。

## 从出样选线

`GET /proofs/{id}/stroke-choices?face=front` 返回 `proof_id`、`face` 和 `segments`。`face` 可为 `front` 或 `back`。每段含字符串 `segment`、线段 `line` 和 `options`。每个选项含字符串 `option`、稳定原笔号 `stroke`、`slot`、`revision_id`、当时的笔次 `position`、`interval` 和有方向的 `directed_line`。选项号与段号按该出样和面使用。页面用可区分的选项列出片位、笔次、方向和原区间，同片同形的笔也可分别选择。线段坐标沿用 `API.md` 的精确分数字符串，区间两端也使用该表示。

选线段在同一支持线上按正长度的可见原笔集合变化分开。相接处若更换了可见原笔，也要分开。交叉而不共线的笔仍各自成线。选项只列在该段可见的原笔。完全被裁掉或只接触端点的笔不构成该段选项。`directed_line` 从 `interval` 的低端走向高端，反面镜像也保留原笔方向的含义。

## 保存、看现况与签出

`POST /stroke-repairs` 接收 `proof_id`、`face`、`segment`、`option`、`opinion`，保存后以 201 返回 `note` 和 `placement`。`GET /stroke-repairs/{id}` 返回同样的两部分。`note` 包含 `id`、`work`、所选 `proof_id`、`face`、`segment`、`option`、`slot`、`revision_id`、`stroke`、`interval` 和 `opinion`。`placement` 包含当前 `layout_version`、`face`、`status` 和 `segments`。网页显示这条笔在当前图样上的可见落点及状态，其他同形笔仍属于图样背景。

状态为 `visible`（全部可见）、`partial`（部分遮挡）、`hidden`（全遮挡）或 `missing`（原笔或原区间缺失）。原区间有缺失时用 `missing`，落点只包括仍在且可见的部分。`segments` 给出正长度的可见落点，坐标仍用精确分数，每段端点及段列表按坐标排序。提交只校验首次所见的选项和当前原区间存续。错选项或当前原区间缺失返回 409，`current` 给出当前装配，页面可回到当前校样，无新增意见。意见为空等格式错误沿用 422，未知编号沿用 404。

`POST /stroke-repairs/{id}/issue` 无业务输入。它依据同一次所用的当前装配核定资格并冻结结果。遮挡或缺失返回 409，回显 `placement`，无新单。成功以 201 返回 `ticket`，其中 `id` 为单号，`note` 为固定的首次所见与意见，`placement` 为固定的实签面、版次和落点。`GET /stroke-tickets/{id}` 按单号返回同一 `ticket`。网页可分别查看实时返修页和已签原单。逐笔签单的办理范围到签出和领取为止，整片返修的完工、复核和留样仍按原入口办理。

## 重影样例

`samples/stroke-repair.json` 中每个片样条目可用于录入，续描条目的 `source_revision_id` 取实际办理所得编号。两个片位初始平移均为 0。

1. A 用 `a_original`，B 用 `b_original`，令正面上层为 A，出正面校样。图的横线从 0 到 8。选段 0 到 2 上，A 的原区间为 [0,1]，B 为 [3/4,1]。保留师傅选 B 的网页表单。错把该选项提交给其他段或另一面应返回 409。
2. 助教将 A 换成 `a_partial`，正面上层改为 B，当前面改为反面。此时 A 在所看面的上层。提交原表单应给 B 留下意见，落点仅有 (-1,0) 至 (0,0)，此时不能签。改用 `a_hidden` 后状态为全遮挡。改用 `a_clear` 后 B 的所选段完整露出，才可签出。三次反面的普通合成图都显示从 -8 到 0 的横线。
3. B 先以 `b_original` 为来源续到 `b_half`，再以 `b_half` 为来源续到 `b_quarter`。使用 `b_quarter` 时，从第 1 步所见仍可首次登记，现用区间是 B 的整段 2 到 0。若由 `b_quarter` 续到 `b_shorter` 并换用它，原选段缺一截。换成独立录入的 `b_replacement` 时，尽管形状与 `b_quarter` 一样，原笔也已缺失。这两次旧表单均返回 409。已保存意见的返修页也应显示缺失，不能产出新单。还可从原笔直接续一份 `b_quarter`，检验两份同源修订之间按所选区间承接。
4. 将 B 恢复为合法续描的 `b_quarter`，在 A 无遮片时签出。单上反面落点从 -2 到 0，保留第 1 步所见及原意见。随后平移 B 并重开服务，凭号查回实签落点与来源原样保存。

`python3 -B check_stroke_fixture.py` 核对样例在原几何口径下的合成和遮挡。`python3 -B check_project.py` 运行完整回归。交付时让 `.pointwise-runtime.json` 的核验保留这两项并覆盖新增的网页办理，让演示走过选 B、翻面保存意见、露齐签出和查回。清单使用现有版本 1 的 `kind`、`setup`、`start`、`readiness_path`、`verify` 和 `demo` 约定，命令均为 argv 数组，`setup` 是 argv 数组的列表。启动沿用清单中的回环地址和端口参数。
