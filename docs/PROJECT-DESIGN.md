# Lineage Split

### 功能模块

| 模块 | 输入及输出 | 职责 | 核心路径 | 测试路径 |
|---|---|---|---|---|
| M1 来源目录 | record、ancestor | 目录验证、稳定内容指纹和来源信息 | `lineage/source/catalog.py` `lineage/source/fields.py` `lineage/source/origin.py` `lineage/source/representative.py` | `tests/test_catalog.py` |
| M2 清单与发布 | offer、publication | 清单核对、按模型发布和读回快照 | `lineage/release/offers.py` `lineage/release/ledger.py` | `tests/test_offers.py` `tests/test_publication.py` |
| M3 消费与对账 | export、archive | 残差统计和精确结果导出及归档校对 | `lineage/consumer/exports.py` `lineage/consumer/verify.py` `lineage/consumer/archive.py` | `tests/test_exports.py` `tests/test_archive.py` |
| M4 会话 | request、reply | 请求格式、进程内会话、活管道回放 | `lineage/protocol/session.py` `lineage/protocol/wire.py` `lineage/protocol/replay.py` | `tests/test_protocol.py` `tests/test_replay.py` |

UTF-8 序列化属于公共传输层。目录不依赖发布状态。采用服务可从准备端之外接收公开清单。消费者读取当前发布快照，并从目录重新取得正文和对应数值。运行期间的模型状态随会话隔离。

### 边界条件

| ID | 业务输入 | 群体不变量 | 位置 | 测试 |
|---|---|---|---|---|
| TRAP-33 | 负残差 | 训练保留符号，盲评先在单行求平方 | `lineage/consumer/exports.py` | `tests/test_exports.py::TestExport::test_negative_and_positive_residuals_are_per_record` |
| TRAP-31 | 有符号标签端点 | 残差及其平方用精确整数 | `lineage/consumer/exports.py` | `tests/test_exports.py::TestExport::test_holdout_square_is_exact_at_opposite_endpoints` |
| TRAP-58 | 回执尾项指纹损坏 | 整份拒绝并保留既有发布 | `lineage/release/ledger.py` | `tests/test_publication.py::TestPublication::test_manifest_failure_preserves_both_views` |
| TRAP-54 | 断网管道尚未关闭 | 完整命令须先产生对应回执 | `lineage/protocol/session.py` | `tests/test_replay.py::TestReplay::test_normal_process_replies_before_pipe_close` |
| TRAP-55 | 正文恰到 UTF-8 字节上限 | 回执须含完整正文 | `lineage/source/fields.py` | `tests/test_catalog.py::TestCatalog::test_exact_text_bytes_and_one_over` |
| TRAP-57 | 复读同一批已收记录 | 导出统计不能重复记一次 | `lineage/release/ledger.py` | `tests/test_publication.py::TestPublication::test_repeat_keeps_first_publication_order` |
| TRAP-61 | 改写与翻译多层挂接 | 回执来源沿父链走到原始记录，中间记录不得冒充来源 | `lineage/source/origin.py` `lineage/release/offers.py` | `tests/test_lineage.py::TestOrigins::test_root_walks_every_ancestry_level_to_the_original` |
| TRAP-62 | 同一原始来源的训练与盲评清单 | 一个来源只能交付一端，冲突项按请求顺序进入 `withheld`，非冲突项全部发布 | `lineage/release/ledger.py` | `tests/test_lineage.py::TestRootExclusivity` |
| TRAP-63 | 长会话连续多轮与拒绝恢复 | 同一进程至少 256 轮准备、采用、读回，拒绝后合法清单仍可采用 | `lineage/protocol/session.py` | `tests/test_endurance.py::TestEndurance` |
