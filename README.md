# Lineage Split

训练端和盲评端从同一个语料目录领取导出。每次 `session` 持有同一模型的一轮数据发布状态。`cases/catalog.ndjson` 一行是一个记录，有 `id`、`parent`、`role`、`text`、`label` 和 `prediction`。目录不要求父记录先于子记录出现。`parent: null` 是原始记录。参与导出的叶记录预先指定训练或盲评用途，无导出用途的来源记录仅供查证。正文上限为 65,536 个 UTF-8 字节。

启动交互入口。一个请求占一行，`seq` 由客户端分配。每行响应对应同一个 `seq`。关闭 stdin 结束本轮。

```sh
python3 -B split_cli.py --catalog cases/catalog.ndjson
```

输入以下请求准备一份同时供训练和盲评消费的清单。输出的 `offers` 可以持有并稍后提交，也可以由其他准备端通过同一目录独立生成。

```json
{"seq":1,"op":"prepare","ids":["train-aug","eval-aug"]}
```

把回执中的 `offers` 原样作为下一条 `{"seq":2,"op":"adopt","offers":[...]}` 的数组，然后分别输入以下命令读取已发布材料。训练端和盲评端共享同一本台账：一个原始来源只能交付给一方，同一清单里先出现的用途取得来源，冲突记录进入 `withheld`，互不冲突的来源照常发布。训练端回执中的 `numerator` 为 `label - prediction` 的和。盲评端的对应值为残差平方和。`count` 为实际发布记录数，`records` 包含完整正文与原始记录标识（沿 `parent` 链走到 `null` 根节点，而非中间改写记录）。读回不消费交付内容。

```json
{"seq":3,"op":"read","role":"train"}
{"seq":4,"op":"read","role":"holdout"}
```

对于先前已发布材料的回放，可先用同一会话准备并采用 `prior-eval`，再采用双用途清单。`train-standalone` 和 `eval-standalone` 是另外两条互不相干的导出样本。

## 代表回放

在项目根运行下列命令。`generate` 创建 8,704 条目录记录及带 4,608 个待发布 ID 的请求。`replay` 启动真实会话、转交完整准备清单、实际采用并回读两个导出，保存四行完整回执后退出。`verify` 对归档执行记录级完整性和数值核对，并报告两个导出各自声称的来源。`CPU` 取当前进程可用的一个逻辑 CPU。生成和核对在计时之外。

```sh
python3.11 -B tools/profile.py generate /tmp/lineage-profile
unshare -Urn -- taskset -c "$CPU" /usr/bin/time -f '%e %M' python3.11 -B tools/profile.py replay /tmp/lineage-profile /tmp/lineage-profile/round.ndjson
python3.11 -B tools/profile.py verify /tmp/lineage-profile /tmp/lineage-profile/round.ndjson
```

运行示例请给 `split_cli.py` 传入 `--catalog cases/catalog.ndjson`。`make test` 运行仓库自带的标准库单测。`docs/SPEC.md` 给出正常接口及可读回字段。

训练和盲评的读回归档可进一步转成模型输入文件。该步骤核对正文和统计后写出每条样本及其标签和预测值，回执返回文件字节数及 SHA-256。

```sh
python3.11 -B tools/consume.py holdout /tmp/lineage-profile/catalog.ndjson /tmp/lineage-profile/round.ndjson /tmp/lineage-profile/holdout.ndjson
```
