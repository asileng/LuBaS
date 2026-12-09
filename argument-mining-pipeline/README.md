# Argument Mining Pipeline

通用论点挖掘流水线，基于 *Logical Reasoning of Large Language Models* (ICLR Workshop 2026)。

## 文件结构

```
argument-mining-pipeline/
├── argument_mining.py      # 英文版：12个纯函数
├── argument_mining_cn.py   # 中文版：12个纯函数
├── example.py              # 使用示例
└── README.md               # 说明文档
```

## 快速使用

```python
# 英文版
from argument_mining import get_prompt, parse_json

# 中文版
from argument_mining_cn import get_prompt, parse_json

# 任意文本
text = "你的文本材料..."

# 获取提示词
prompt = get_prompt(1, input_text=text)

# 发送给LLM，解析返回的JSON
components = parse_json(llm_response)

# 继续后续步骤...
```

## 13步流水线

| 步骤 | 函数 | 输入 | 输出 |
|------|------|------|------|
| 1 | `step1_extract_components` | 原始文本 | 组件列表 |
| 2 | `step2_merge_components` | 组件JSON | 合并建议 |
| 3 | `step3_rewrite_components` | 原文 + 组件JSON | 改写后组件 |
| 4 | `step4_identify_conclusion` | 组件JSON | 主结论ID |
| 5 | `step5_identify_premises` | 组件JSON + 目标结论 | 支持/攻击关系 |
| 6 | `step6_attach_unvisited` | 边 + 未访问组件 | 附加关系 |
| 7 | `step7_classify_premises` | 结论 + 前提 | linked/convergent |
| 8 | `step8_find_implicit_premises` | 原文 + 推理关系 | 隐性前提 |
| 9 | `step9_classify_attack` | 攻击关系 | rebuttal/undercut |
| 10 | `step10_build_graph` | 组件 + 关系 | DAG图 |
| 11 | `step11_transitive_reduction` | 图JSON | 精简图 |
| 12 | `step12_generate_diagram_description` | 图JSON | 可视化描述 |
| 13 | `step13_generate_xml_dag` | 原文 + 组件 + 关系 | XML格式DAG（含原文和命名实体） |

## 适用场景

- 学术论文论证分析
- 法律文书论点提取
- 新闻评论立场识别
- 会议纪要观点梳理
- 任意文本的逻辑结构分析