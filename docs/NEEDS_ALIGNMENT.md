# 需求对齐与项目资产盘点

## 一、项目层级结构

```
LuBaS (HCI-AI-教育大计划)
└── LuBP (英语BP辩论自动分析子项目)
    ├── 模块1: 自动语音识别 (ASR) — 未开发
    ├── 模块2: 自动辩论分析 — 当前会话已完成 75%
    └── 模块3: 自动可视化 — 当前会话已完成 60%
```

## 二、文件分类盘点

### A. 管线类资产（具备输入-输出稳定性，可直接复用）

#### A1. 12步论证挖掘 Prompt 管线
- **文件**: `kowledge-base/prompts_AM.md`
- **输入规格**: 辩手发言原始文本（字符串），或标准化逐字稿 `{topic, transcripts: [{speaker, content}]}`
- **输出规格**: 12步结构化 JSON，每步独立字段 `step1_*`-`step12_*`，顶部含 speaker/side/topic 元数据
- **接口规格**: 每步独立 prompt，支持单步调用和流水线串联
- **复用场景**: 任何论证性文本的结构化分析（学术论文、法律文书、政策辩论）

#### A2. 论证角色标注管线
- **文件**: `argument-mining/role-tagging-prompt.md`
- **输入**: Step1 输出的组件 JSON + 原文
- **输出**: position/claim/mechanism/impact 四角色标注 + claim_line 分组 + stakeholder 标记
- **接口规格**: 接收 components JSON，输出带 role/claim_line/stakeholder 字段的 JSON
- **复用场景**: 任何已提取论证组件的角色分类

#### A3. SVG 论证图可视化模板
- **文件**: `argument-mining/OG1_argument_graph.html`（单辩手）、`argument-mining/argument_graphs.html`（多辩手Tab切换）、`argument-mining/argument_interactions.html`（跨辩手交互）
- **输入**: JSON 格式的 nodes + edges 数据（内嵌在 HTML 的 `<script>` 中）
- **输出**: 可交互的 SVG 论证图（含 tooltip、legend、颜色编码）
- **设计模式**: 纯前端，数据-视图分离，数据以 JS 对象注入
- **复用场景**: 任何 DAG 结构的可视化

### B. 策略资产（指导价值，不可直接挪用）

#### B1. 递归BFS分解
- **做法**: Step5 从主结论出发，逐层展开 premises，每次只处理一个 target
- **原则**: 大任务拆小步 — 复杂结构推导不应一次性输出，应设计为增量构建

#### B2. 访问标记防环
- **做法**: Step5 引入 `visited_ids` 参数，防止重复展开
- **原则**: 状态追踪 — 多步递归任务需显式维护已处理状态

#### B3. 可选步骤标记
- **做法**: Steps 2/3/6/7/8/9/11/12 标记为 optional
- **原则**: 模块化设计 — 流水线应允许跳过非必要步骤，适应不同精度需求

#### B4. 显式/隐式区分
- **做法**: Step1 增加 `explicit` 字段，Step8 区分 wholly unstated vs partially implied
- **原则**: 粒度可控 — 标注体系应支持多级置信度或显隐式区分

#### B5. 条件前提特殊处理
- **做法**: Step7 将 if-then 对分类为 LINKED
- **原则**: 领域规则内化 — 将论证理论中的分类规则直接写入 prompt 指令

#### B6. 原文回溯验证
- **做法**: Role tagging 要求同时阅读原文和改写文本
- **原则**: 双源校验 — 关键标注步骤需同时参考原始输入和中间结果

#### B7. 形状编码角色
- **做法**: Diamond=Claim, Rect=Mechanism, Hexagon=Impact
- **原则**: 视觉通道分离 — 形状编码类别，颜色编码分组，透明度编码显隐

#### B8. Claim Line 颜色分组
- **做法**: 同一因果链的节点同色
- **原则**: 语义分组着色 — 逻辑相关的元素使用同色系

#### B9. 暗色主题
- **做法**: 背景 #1a1a2e，强调色 #e94560
- **原则**: 深色优先 — 信息密度高的可视化优先使用暗色背景

#### B10. Tab 切换多辩手
- **做法**: `argument_graphs.html` 用 tab 切换 OG1/OG2/OO1
- **原则**: 多视图整合 — 相关数据用 tab/面板整合在同一页面

#### B11. 四象限交互图
- **做法**: `argument_interactions.html` 将四辩手放在四象限
- **原则**: 空间编码关系 — 用物理位置编码逻辑关系（同方/对方）

#### B12. Step字段分离
- **做法**: 每步结果存为独立字段 `step1_*`, `step2_*`
- **原则**: 步骤级可追溯 — 每步中间结果独立存储，支持单步调试和回溯

#### B13. 元数据头部
- **做法**: JSON 顶部包含 speaker/side/topic
- **原则**: 上下文自包含 — 每个数据文件自带元数据，不依赖外部上下文

### C. 避坑记录

#### C1. 过度合并组件
- **任务**: Step2 合并组件 + Step5 前提识别
- **问题**: 把独立 claim（如"合同模型"）降级为 mechanism，只看图论结构（入度/出度），忽略语义独立性
- **解决**: 在 role-tagging-prompt 中增加规则：必须同时阅读原文和改写文本，不能仅凭图结构判断
- **建议**: 组件合并和角色标注时，应依据 mechanism 和 claim 的工作定义进行显性区分，而非仅凭图论拓扑结构

#### C2. Impact 判定过于严格
- **任务**: Step1 角色标注
- **问题**: 只看改写后的命题文本，忽略了原文中已有的 stakeholder 描述
- **解决**: 增加"回溯原文"规则，要求同时检查原文中的群体利益描述
- **建议**: 标注类任务的判定标准应同时参考原始输入和中间结果，避免信息丢失

#### C3. Position 与 Claim 混淆
- **任务**: Step1 角色标注
- **问题**: major_claim 应标记为 position 而非 claim
- **解决**: 在标注指南中明确区分 position（辩手持方）和 claim（核心判断）
- **建议**: 标注体系的顶层类别必须有明确的定义边界，避免交叉

#### C4. Status quo 被吞入链条
- **任务**: Step5 前提关系构建
- **问题**: 现状描述（status quo）是独立 claim，不应被吞入其他链条作为 mechanism
- **解决**: 在标注指南中增加规则：status quo 是独立 claim
- **建议**: 识别"现状描述"类组件的独立地位，不因因果关系而降级

#### C5. BFS 遍历顺序未强制
- **任务**: Step5 前提关系识别
- **问题**: 模型未按广度优先顺序展开，导致遗漏或重复
- **解决**: 在 prompt 中增加 `visited_ids` 参数和显式 BFS 指令
- **建议**: 递归图构建任务必须在 prompt 中强制遍历顺序和状态追踪

#### C6. 条件前提分类不清
- **任务**: Step7 Linked/Convergent 分类
- **问题**: if-then 对的分类没有明确指导
- **解决**: 增加特殊规则：条件对（if-then）分类为 LINKED
- **建议**: 对于理论上有明确分类的特殊情况，直接写入 prompt 作为规则

#### C7. 隐式前提边界模糊
- **任务**: Step8 隐式前提识别
- **问题**: 部分在文中暗示的前提被错误标记为隐式
- **解决**: 区分 wholly unstated（完全未陈述）vs partially implied（部分暗示），只有前者标记为 implicit
- **建议**: 隐式/显式的边界需要在 prompt 中给出正反例

