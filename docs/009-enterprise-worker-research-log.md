# 企业版调研与决策记录

> 支撑设计文档 `010-enterprise-worker-and-storage.md`。

本文件保存调研事实、方案取舍、已确认约束和待确认问题。它不是实现规范；稳定后的设计写在主文档中。

最后更新：2026-12-30。调研对象为本仓库原型（0.1.0）和本机 DSH 0.4.0-rc.2。

## 1. 已确认约束

- **H1：首个支持的 harness 是 DSH。** 测试环境只需要一套 DSH 安装，不需要为了跑通测试额外安装 Codex、Claude Code 或其他 ACP agent。
- **H2：性能优势包括异步工具受理快和端到端并发执行。** 实测中原版 Superagent 明显快于未做同等并发调优的 DSH 直接使用；除了受理不等待，它还让前台工具快速转后台、完成后主动唤醒，并把工具执行与模型思考、其他子代理和 worker 重叠。设计不能把 worker 执行、模型响应、下游消费、外部进程启动或长数据库操作放进工具受理路径，也不能丢失这套执行策略。
- **H3：除 GitHub 外，需要本地 Chat 来源直接提交任务。** 它首先是测试入口，同时也是不依赖外部聊天服务的任务入口；测试不应被迫模拟 GitHub Issue、评论或第三方机器人事件。

## 2. 本提案采用的方案选择

以下是为实现 H1/H2 采用的设计选择，不是用户另行确认的产品决策：

| ID | 选择 | 主要理由 |
| --- | --- | --- |
| D1 | Worker 从“目录 + DSH Session”改为 `WorkerBinding + Run + WorkspaceLease`，执行运行时通过 Adapter 接入。 | 领域状态不能依赖 DSH 会话事件；更换运行时不应改工单规则。 |
| D2 | DSH 原生进程内模式为默认运行时，性能与能力基线都以它为准。 | 当前已有且没有跨进程协议成本，完整保留 DSH 工具、追问和审批。 |
| D3 | 首个非原生模式仍是 DSH：用同版本 DSH 的 SDK JSON-RPC 服务端启动独立 worker host。 | 用同一套 DSH 验证 Adapter、Session 恢复和控制通道；不引入第二个 harness。 |
| D4 | 使用 DSH SDK 而不是 ACP 作为首个 DSH 对等协议。 | SDK 有会话事件、恢复、审批和用户提问；ACP 的自动化面更窄。ACP 可后续作为通用协议适配。 |
| D5 | DSH SDK 对等体使用长驻 worker host 承载多个 Session，不以每次 Run 启一个 DSH 进程。 | 避免把进程启动成本放进任务执行和后续回合，也便于复用。 |
| D6 | 不把 `ctx.subagents` 当作持久 worker 的会话层；首期也不启用外部 subagent。 | 外部 subagent 是一次性执行，不支持追加输入、恢复或询问；等 DSH 两种模式稳定后再考虑委派型增强。 |
| D7 | SQLite 保持默认；首个外部存储只实现 PostgreSQL；不先做通用 SQL 方言层。 | SQLite 专有 SQL 分布广；PostgreSQL 的 JSONB、行锁、`SKIP LOCKED`、通知和运维能力足以支撑首个企业实现。 |
| D8 | 命令边界异步化，领域规则保持同步；用工作单元原子提交领域写入、回执和队列行。 | 网络数据库客户端是异步的，不能用同步假象或 sync-over-async 拖住进程。 |
| D9 | 队列用数据库租约和 fencing，先做单活 PostgreSQL，多实例放在后续。 | 单进程目录锁和内存调度不跨实例；只换数据库不能解决归属、重放和工作区问题。 |
| D10 | 领域的领域库、DSH Session 日志、工作区三个平面分别设计；不在领域库中存完整轨迹和大产物。 | 三者生命周期、归属和扩展方式不同；共享 Session 日志也不自动解决活 Session 的唯一归属。 |
| D11 | 新增一等本地 Chat Source，提供管理面板 Chat 页和本地管理 API；不依赖 GitHub、外部聊天服务或 bot CLI。 | 测试可以只启动 DSH 和 Superagent，直接输入任务并在同一线程看到回复；脚本通过本地 API 驱动。 |
| D12 | Chat 不绕过 Policy/Eval，不直接写 Ticket；测试 profile 预置允许的本地 `tester` 身份，生产 profile 默认关闭或仅本机操作者。 | 保留单一工单状态机和授权路径，避免出现只对测试有效的旁路。 |
| D13 | GitHub 不是全局启动前提；部署检查拆成执行环境和来源两层，GitHub 失败只暂停 GitHub。 | 否则“不用 GitHub 的 Chat 测试”仍会被 GitHub CLI/仓库检查卡住。 |
| D14 | Chat 会话是线程容器；新根消息建 Thread，回复落到同一 Thread。工单状态、消息和回复仍以 Trigger、Thread、Outbox 为准。 | 不能把一个会话的全部消息混作一个线程，也不能在 Chat 侧复制第二套任务状态。 |
| D15 | 把工具等待转后台、完成唤醒、子代理/worker 并发和容量计数作为 WorkerProfile 的执行策略；原生和 SDK 对等体使用同一套调优预设，并在压测中按“执行策略”和“编排开销”分层比较。 | 实测的速度优势来自并发重叠，不只是异步数据库回执；Adapter 或 SDK 默认配置若退回同步等待，会直接损失端到端性能。 |

## 3. 待确认问题

- **多租户边界**：企业版是“一企业一套部署/schema”，还是共享数据库多租户？若共享，租户键必须从第一天进入主键、唯一约束、队列分区和查询。
- **DSH 对等体首期范围**：先同机独立进程，还是同时做远程 worker host？建议先同机，远程执行与其工作区/服务发现问题放到后续阶段。
- **运行中人工介入**：DSH SDK 对等体哪些提问/审批走协议原生事件，哪些走控制工具或静态策略？不支持时产品如何展示降级？
- **数据保留与合规**：是否要求完整工具轨迹、长期审计、BYO 数据库/对象存储/KMS？这影响 Session 持久化和对象存储的优先级。
- **多实例时间点**：近期只需要外部库、备份和运维可控，还是必须横向扩容？若必须，共享 Session 日志、共享/远程工作区和任务租约必须一起进入范围。
- **目标负载和预算**：并发 Ticket 数、工具调用分布、可接受的 p95/p99 与队列等待。P0 测出基线后锁定数值；当前数值只是设计目标。
- **对照配置**：对比 DSH 直连时必须写明 preset、shell/job 等待阈值和并发设置；把“未调优的 DSH 默认”与“相同执行策略的 DSH”分开测，否则结果混入了策略差异而不是产品编排差异。
- **其他数据库**：是否有必须支持的 MySQL 部署？当前方案不把 MySQL 纳入首个实现。
- **首个非 DSH harness**：待 DSH 原生和 SDK 对等体都稳定后再决定，不提前为一组 harness 写适配器。
- **Chat 的生产暴露范围**：测试 profile 仅本机操作者；生产是否允许登录用户、如何映射用户身份与租户、是否需要附件，待企业身份方案确定。首期只为纯文本、本地管理入口。

## 4. 调研依据

### 4.1 DSH 的连接能力

- DSH 的 `ctx.subagents` 是统一的委派入口，已有 ACP、Codex、Claude Code、DSH SDK 等外部 provider。官方 provider 文档都明确写明：每次委派启动新的进程/会话，执行一次，不接受后续输入或恢复；返回最终助手文本或安全诊断，不把工具轨迹复制给父会话。
- 据此，外部 subagent 适合“子任务委派”，不能直接充当 superagent 的持久 worker。把它包在 DSH supervisor 里（B 档）能跑整单，但多一层 agent 与启动成本，且外部执行中途仍不可追问，不建议作为长期结构。
- 反方向的能力不同：DSH 的 ACP 服务端和 SDK JSON-RPC 服务端允许外部控制器创建、恢复、提示、取消会话并接收事件。ACP 支持 `session/list`、`session/resume`、`session/close` 和多轮 `prompt`；SDK 支持 `session/resume`、事件与状态流，并可在配置后转发审批和用户提问。这是控制面驱动 DSH 的可行路径。
- DSH SDK 服务端可以按 `sessionId` 管理多个会话；它不提供远程工作区服务，默认传输是本机 stdio。长期运行时需要由控制面管理进程、归属和恢复。

### 4.2 当前安装与依赖事实

- 本机 DSH 版本是 `0.4.0-rc.2`；本仓库 `package.json` 的 `engines.dsh` 和 peer 依赖仍指向 `0.2.1-alpha.2`。说明原型与当前安装版本需要额外的兼容性核对，不能直接把本机所有新能力当成仓库已经编译通过的依赖。
- 当前安装中，`dsh-acp` 和 `dsh-sdk-jsonrpc-server` 包可以解析；`dsh-subagent-acp`、`dsh-subagent-codex`、`dsh-subagent-claude-code`、`dsh-subagent-dsh-sdk` 不能直接解析，需官方 bundle 或对应包安装后启用。DSH-first 路线不依赖后四个 provider。
- 官方文档提到，Codex 和 Claude Code subagent 使用固定的原生 CLI 版本，不支持多轮、恢复或池化；ACP subagent 每个 Run 启动新进程；DSH SDK subagent 每次启动完整子 DSH。它们都不能作为“已有持久会话”使用。

### 4.3 原型的 Worker 耦合

- `workerSessionId(ticketId)` 直接生成 `worker-<ticketId>`；`ticketExecution` 根据配置生成目录；工单、Session 和目录一一对应。
- `Executor` 端口只有 `start`、`deliver`、`stop`，隐含“运行中可以继续投递输入”的假设。
- 输入已送达和已读取、轮次结束、失败等状态，由 DSH 的 `agent/status`、`agent/inbox/claimed`、`session/event`、`agent/error` 驱动。
- worker 通过 DSH 工具 `orchestrator_report` 报告状态和提问；其他 harness 没有这些工具，必须用协议控制通道或降级映射。
- `WorkerSlots` 是进程内计数；启动/取消和 turn 恢复依赖本进程对象；DSH 会话由 `context.agents` 取得并操作。容量、恢复和取消不能自然跨实例。

### 4.4 原型的存储耦合

- 一个 `Store` 同时管理领域聚合、设置、提示词版本、Outbox 回执和 KV；Engine 的 `Repositories` 只是它的一部分能力。
- `Effects` 绕过 `Store` 直接操作 `store.db`；`store-read` 直接接收 SQLite `DatabaseSync`；`migration` 直接执行 SQL。只有四项 `Repositories` 接口并不足以替换数据库。
- 使用了 SQLite 专属能力：生成列（`json_array_length`、`->>`）、`json_extract`、`json_each`、`json_patch`、`rowid` 排序、`INDEXED BY`、`INSERT OR IGNORE`、`SAVEPOINT`、`PRAGMA` 以及迁移中的 raw SQL。
- Engine 命令和仓储访问是同步的；Effects 执行和队列运行集在内存中；运行时用整个 `stateDir` 的目录锁保证只有一个进程进入。`afterCommit` 还会直接取消本进程的 DSH 会话 turn。
- 因此改造包括事务 API/边界、幂等与并发控制、队列租约、迁移和读模型；不能只新增一个数据库驱动。

### 4.5 SQLite 瓶颈判断

- 当前是一个活跃进程、一个写者。SQLite WAL 能提供并发读，写者串行；中等写入量未必是 SQLite 先成为瓶颈。若规模仍在一个进程内，应先看长事务、查询设计、备份、单机和运维需求。
- 外部数据库的直接价值是集中备份/PITR、外部运维、跨进程协调和解除单机存储依赖。把 SQLite 换成 PostgreSQL 不自动提供多实例执行吞吐。
- 真正的横向扩展需要持久任务租约、领域行锁或版本、Session 单一归属、共享 Session 日志和可用工作区。应作为独立阶段验证。

### 4.6 三个持久化平面

- 领域库包含 Trigger、Thread、Ticket、Assignment、Outbox、队列和设置。
- DSH Session 日志走独立的 `sessionPersistence` 接缝：官方说明随附 profile 默认用 JSONL，SQLite 是可选 provider，第三方也可实现同一服务契约。当前原型的 `stateDir` 中存在领域 SQLite，不代表 DSH 会话日志就在同一个库里。
- 工作区是本机目录或后续的远程工作区。前两者即使迁到 PostgreSQL，分布式 worker 仍然需要远程/共享工作区；git 目录直接放共享盘存在锁和一致性问题，不推荐作为首选。
- 共享 Session 日志并不等于可同时驱动同一会话；仍需要每 Session 单一归属、恢复时先取得归属并核对中断轮次。

### 4.7 性能事实与判断

- 当前 `Effects` 的入队在提交后通过微任务 kick；`Passes` 的 intake/eval 等仍以固定两秒的 pass 推进。因此不能把关键唤醒都交给定时轮询，也不能误以为所有路径当前都有两秒延迟。
- 现有 worker 工具的耗时必须区分“工具受理”和“后续消费”：报告工具返回回执时不应等待主 Session 模型回合；外部 subagent subagent 的启动、模型推理和最终答案往往占据任务完成时间的大部分。
- 长驻 DSH SDK 进程、会话恢复和连接复用可降低重复启动成本；但进程内原生会话始终是最短路径，对等体应只在隔离、恢复或远程收益能覆盖成本时使用。
- 尚无当前原型的正式压测基线。设计文档中的 20 ms、100 ms、250 ms 和 200 ms 是目标预算，需要 P0 测出基线后校准，不能对外当作已达成指标。
- **实测反馈：原版 Superagent 明显快于 DSH 本身。** 没有统一任务、模型和并发配置下的具体数字，但代码支持这一方向：`cordis.patch.yml` 中 worker 和主 Session 的 bash/pwsh 前台等待、job 等待都设为 5 秒（`timeoutMs`/`maxTimeoutMs`/`waitTimeoutMs`/`maxWaitTimeoutMs`），长工具到点转后台，worker 继续思考或启动子代理；后台作业/子代理结束时主动唤醒 worker，期间工单保持 working 并占容量。`docs/003-execution.md` 还记录了不结束当前轮次的子代理沿用 `standard` 预设的 60 秒阈值，以及后台工作 30 分钟上限。直接用 DSH 时如果没有这套调优和调度，就会把等待留在模型回合里。
- 之前把“直连 DSH 单任务最快”当作结论只计算了编排步骤，没有计入工具等待造成的串行空等，因此不成立。应把“受理快”“开工快”和“整单 wall-clock 快”分开；在包含长命令或可并行子任务的任务上，后者可以因重叠而反转。

### 4.8 为什么测试需要本地 Chat Source

- 通过 GitHub Issue/评论或飞书机器人驱动测试需要外部账号、仓库、CLI、网络和轮询；测试难以稳定、快速，且一个外部故障会看起来像编排失败。
- 当前运行时的启动以 GitHub 部署检查为全局前提：`Setup.resolve()` 解析 GitHub 仓库和账号，`Runtime.initialize()` 在 setup 未完成时不安装 worker 事件、不启动 pass 和 effect。来源配置、提示词和环境变量也直接读取 GitHub 仓库/账号。因此只加一个 Chat Source 不足以得到“没有 GitHub 也能测试”的路径，必须同时把来源就绪拆开（D13）。
- 现有领域模型已经提供了 Chat 需要的全部结构：Source 产生 Trigger，Thread 承载消息，Eval 产生 Decision/Ticket，Subscription/Input 处理追问与恢复，Outbox/Channel 发送回执和结果，Trigger 和回执都按稳定 ID 幂等。Chat 不需要另建消息表或工单状态机（D14）。
- `prompts/admission.md` 明确说明明确请求不走规则评估而是由主 Session 路由；因此允许名单内的本地用户以明确（direct）方式提交任务时，主 Session 可以按正常路由接单，不需要为了 Chat 绕过 Eval 或伪造匹配规则。
- 当前管理 API 只在 loopback 上注册并检查同源请求头，面板已有轮询和路由机制。Chat 复用这一本地边界、以及现有线程/工单/回执读模型，可以同时服务面板和脚本；不需要额外搭建一个聊天服务器。
- Chat 入口应直接提交给运行时，不做文件队列轮询或外部消息体轮询：消息落为 Trigger 后立即请求 pass，通道没有独立轮询间隔；同时入口不等待 Eval、模型、worker 或回复结果。

### 4.9 原型的设计优点及其加速作用

原型的速度不只来自“工具转后台”。下面是代码和文档中相互配合的机制，按作用分为四组；企业版改造最容易在抽象层把它们抹平。

**A. 减少模型回合与等待**

- 前台等待 5 秒转后台、后台完成主动唤醒；worker 在命令运行期间可以在下一步收到新消息，而不是被一次长工具调用占住（`docs/003-execution.md`）。
- 追问不经过 Eval：订阅线程上人的消息直接成为工单 Input；已结束且未被人工停止的工单按原 Mandate 恢复，不重新评估（`src/core/intake.ts` 只把没有工单负责的消息排入 Eval）。
- 明确请求与推断候选分流：允许发送者的明确请求用一次 `orchestrator_route` 决定，只有推断候选才走只读的 `orchestrator_eval`（`prompts/dispatch.md`）。
- 批处理、去重与一次多决定：同一线程排队的 Trigger 合成一次 Eval，已产生工单的 Trigger 不再派生新工单（`src/core/evals.ts`）；多个已可判定的候选在一次路由调用里逐项决定，需要的读取并行发出。
- 上下文经济：候选卡与工单卡只带 160 字预览，Trigger 600 字、派工说明 1500 字封顶并附读取指针（`src/app/cards.ts`、`src/executor/dsh.ts`）；评估窗口只取线程前五条和触发前后各五条；worker 预设带上下文压缩与工具结果裁剪。路由回合更短，模型返回更快。
- 角色分模型：主 Session 与 worker 可分别配置模型（`src/app/sessions.ts` 读取 `eval.model` 与 `executor.model`），路由可以用更小更快的模型。
- worker 自决追问：范围内的请求自己处理，范围外的交回；主 Session 只在人要求时停止工作，减少路由回合。

**B. 容量与状态按真实活动计量**

- turn 结束不等于工作结束：后台作业或子代理仍在运行时，工单继续占槽并保持 working，完成后唤醒 worker。
- 交接即释放：ready、blocked 或提问之后立即释放容量；留给人的作业（例如供人预览的服务器）不占容量。
- 人的消息有一个超出上限的额外容量，并且唤醒优先于新启动，人不会被新工单排队挡住。
- 主 Session 不被 worker 占住：路由工具集很小，不自行调查代码。
- 效果队列按 kind 与 key 合并待执行工作，并用 `generation` 防止旧尝试覆盖新内容（`src/app/effects.ts`）；报告突发不会堆成积压。

**C. 不浪费已完成的工作**

- 通过性失败分类：网络和供应商类失败三次退避重试，确定性失败（例如 prepare 命令失败）不重试。
- 策略变更不取消运行中的工单，而是记录并送达变更（`docs/001-domain.md` 的否决概念表）。
- 幂等受理：Trigger ID 由来源消息 ID 派生，accept 按 Trigger ID 幂等，重放不会重复派工。
- 回复按工单与会话保序，而不是全局保序；一个会话卡住不拖累其他工单。

**D. 默认安静**

- 进展报告只在内部记录（`orchestrator_report progress` 不通知主 Session）；只有人必须行动或可以使用结果时才产生对外消息。更少的消息意味着更少的模型回合、更少的 Outbox 工作，以及更少占用人的注意力（`docs/000-philosophy.md`）。

企业版改造中最容易丢掉这些优点的方式：把 turn 结束当作 Run 结束；每条消息都重新经过路由或评估；每个事件一次模型调用；把完整轨迹塞进路由上下文；只用一个模型配置；用固定超时或 turn 结束来计量容量；队列为每个事件保留一行并全局保序；对所有失败一律重试或一律取消；用更多通知来解释状态。

## 5. 备选方案与否决理由

| 备选 | 处理 |
| --- | --- |
| 直接用 `ctx.subagents` 的 DSH SDK/Codex/Claude Code provider 当持久 worker | 否决。一次激活只执行一次，不能追加输入、恢复或交互；结果多为最终文本。未来可保留为 worker 内部的委派能力。 |
| DSH supervisor 包住外部子 agent 执行整单 | 不作为长期架构。多一个 agent 和启动成本，外部执行仍无法中途追问；只可作为后续验证形态。 |
| 只替换数据库驱动或使用 ORM 生成两套 SQL | 否决。队列、读模型、迁移、同步事务和单活假设都依赖 SQLite；驱动层抽象无法掩盖行为差异。 |
| 先做通用 SQL 层/MySQL 支持 | 不优先。没有明确需求前，PostgreSQL 完整实现比多数据库最低公分母更可靠。 |
| 用线程或 worker thread 做同步数据库桥 | 否决。网络 I/O 仍是异步的，阻塞桥会把等待转嫁给线程和连接；事务边界应显式异步。 |
| 加 PostgreSQL 后立即运行多个控制面实例 | 否决。缺少行锁/版本、任务租约、Session 归属和工作区方案时会出现重复执行和无法恢复。 |
| 第一个外部协议选 ACP | 暂不采用。ACP 面更窄；DSH-first 用 SDK 能验证更完整的会话、恢复和交互能力。ACP 留作通用适配协议。 |
| 先支持多个外部 harness | 不采纳。当前约束是 DSH-first 且测试只依赖 DSH；先把手上的 DSH 原生与 SDK 对等体做扎实。 |
| 拆成微服务以解决扩展 | 不采用。当前需要的是模块化单体和持久协调；在没有规模证据前拆服务会增加会话归属和部署复杂度。 |
| 把原版的速度优势只归因于“异步工具返回快” | 不完整。工具受理快只是第一步；实测优势还来自前台等待快速转后台、后台完成唤醒、多个子代理/worker 并行，以及主 Session 不被 worker 占住。只优化 DB 回执会丢掉主要收益。 |
| 用飞书机器人或 GitHub 评论作为主要测试入口 | 不作为测试主入口。它们需要外部账号/网络/轮询，且测试结果受外部服务影响；保留为真实集成验证。 |
| Chat 测试入口直接创建工单、跳过 Eval/Policy | 否决。会形成第二套状态机和权限旁路，测不到真实的受理、路由和审批行为。 |
| Chat 只是一个主 Session 工具或 DSH Web 会话，不是 Source | 否决。没有 Trigger/Thread/Subscription/Channel，无法覆盖工单恢复、订阅消息和 Outbox 回复。 |
| Chat 用本地文件/SQLite 队列加轮询 | 不采用。徒增延迟和重复存储；本地运行时可以直接调用接收入口并请求 pass。 |
| 把整个 Chat 会话当作一个 Thread | 否决。多个不相关任务会进入同一 Eval 批次；应以根消息的 Thread 为任务单位，回复显式指回 Thread。 |
| Chat 自建消息表和线程时间线 | 否决。Trigger、Thread、Outbox 已覆盖幂等和时间线；再存一份会出现状态分叉。 |

## 6. 风险记录

- 工具回执的延迟可能被异步化后的工作单元预加载、N+1 往返、连接池等待或跨实例通知吃掉；需要用热路径压测做回归门禁。
- 假异步（未托管 Promise、内存队列）能在短时间返回很快，但崩溃会丢工作，不能作为受理凭据。
- 外部或对等体进程被杀后的恢复可能重复副作用；必须核对并允许进入 `in_doubt`，不自动重放启动。
- DSH SDK 对等体带来进程启动、IPC 和会话恢复成本；默认原生模式不能为对等体的抽象付出不必要的正常路径成本。
- 安全边界不能依赖 harness 协议：执行身份、沙箱、凭据、网络和审批需要在 profile 层定义。
- 本地 Chat 的身份是测试/本地操作者身份；若直接暴露到网络会被伪造。管理入口必须维持 loopback 与同源校验，Policy 仍检查 allowed；生产启用前需要接入正式身份。
- 外部轨迹、token 用量等审计信息在不同 harness 上不完整；记录必须保留“取得不到”，不制造看似完整的审计。
- 企业版抽象可能抹平原型已验证的加速语义（追问不经评估、明确请求一次路由、有界上下文、按真实活动计量容量、效果合并、只重试通过性失败）。设计文档第 1.2 节与第 3 章把它们列为不变量，Adapter 和存储改造的评审需要逐项核对。

## 7. 速度对比分析（有实测方向、无量化结论）

**已确认的实测方向：在同类任务上，原版 Superagent 明显快于直接用 DSH。** 企业版和 Chat 尚未实现，没有三方的同条件压测数字。原版的速度优势主要来自执行策略：前台工具等待快速转后台，把工具执行与模型继续思考、并行子代理和多个 worker 重叠，而不是让模型本身变快。

之前把“直连 DSH 单任务最快”当作结论，只比较了编排步骤，忽略了长工具占住模型回合造成的串行空等。这个判断已修正。

| 维度 | 直接用 DSH | 原版 Superagent | 企业版设计（DSH 原生） |
| --- | --- | --- | --- |
| 提交到 Trigger | 直接在会话中输入，无来源层 | GitHub 默认每 60 秒轮询，等待可能接近一个完整周期；飞书取决于事件到达 | 本地 Chat 直接提交并请求 pass，没有轮询周期 |
| 提交到开始执行 | 更短：用户消息直接进入当前 DSH 会话 | 多一层来源、Eval、主 Session 路由、工单创建和 worker 启动 | 仍有这层启动开销；Chat 只缩短来源等待，不消除路由 |
| 长工具与思考是否重叠 | 取决于 preset 和配置。没有同等调优时，前台等待会占住当前回合 | worker/主 Session 的 shell/job 等待上限为 5 秒，到点转后台或返回；worker 可以继续思考、启动子代理；完成事件主动唤醒 | 原生模式保留该策略；WorkerProfile 显式记录阈值和并发。SDK 对等体只有加载同样的 worker 预设才保留，默认 SDK 配置会退化 |
| 单任务 wall-clock | 在含长命令、并行子任务的任务上，未调优直连可能更慢；给 DSH 相同执行策略后，策略本身带来的优势会缩小或消失 | 实测明显快于未调优的 DSH。额外路由和转达开销可由并发重叠覆盖 | 不新增模型速度收益；目标是原生模式不明显慢于原版。若 PostgreSQL、租约或 SDK peer 抵消并发收益，设计不合格 |
| 热路径工具受理 | 没有 superagent 工单工具 | 本地 SQLite 事务和进程内队列；异步工具只做持久化再返回，不等待 worker/模型 | 默认 SQLite 接近原版；原生 Adapter 应保持薄层；PostgreSQL 多网络往返，目标 p95 < 100 ms（未验证） |
| 子代理/多 worker 并发 | DSH 能配置多个会话和子代理，但没有 superagent 的工单编排、容量和持续驱动 | worker 后台工作期间保持 working 并占容量；完成后唤醒；`maxWorkers` 控制并发，人的新消息有额外优先级槽 | 保留并泛化容量计数；PostgreSQL 租约/多实例提高吞吐潜力，但主 Session 仍需粘性单归属 |
| 测试循环 | 手工或自写脚本 | 用 GitHub/飞书做端到端测试需要外部账号、网络和轮询 | Chat 只需 DSH；省去外部服务和 GitHub 轮询，真实任务完成仍取决于模型和 worker |
| 模型本身 | 相同 | 多一次主 Session 路由调用；并发可隐藏部分等待 | 相同；设计只改变重叠和协调，不减少推理计算 |

### 7.1 正确的比较方式

- **区分三种“快”。** ①受理快：工具调用写入后立即返回；②开工快：提交后多快进入 worker；③整单快：从用户提交到最终回复的 wall-clock。原版相对 DSH 的优势主要在③；引入 PostgreSQL、跨进程 worker 可能主要伤害①和②，不能牺牲③。
- **DSH 直连不是固定基线。** DSH 本身支持工具后台化、完成唤醒和子代理；差距来自 superagent 的具体执行策略和编排。对照必须是“DSH 默认配置”和“DSH 配合同样的 5 秒转后台、等待和并发策略”两组，否则测到的是执行策略差异，不能归因于超级 Agent 架构。
- **企业版不应以“比原版快”为目标。** 在不增加并发或降低存储开销的情况下，企业版原生 DSH 模式的合理目标是 wall-clock 不明显慢于原版；SDK 对等体和 PostgreSQL 的新增成本要单独测量。只有多实例或消除已有队列/主 Session 瓶颈时，企业版才可能更快。
- **Chat 加快的是测试循环。** 它不改变 Eval、模型或 worker 的执行速度；省掉的是 GitHub 轮询、外部账号和网络等待。
- **工具“受理快”不能代替“执行重叠”。** 如果只把数据库回执变快，却让 worker 同步等待长工具，或让 SDK 对等体加载默认单轮/慢后台配置，就会把原版实测的主要性能优势丢掉。

### 7.2 对照实验设计

同一模型、同一任务、同一工作区下至少比较：

1. **DSH 未调优直连**：记录当前默认 preset 与等待配置。
2. **DSH + 相同执行策略**：显式配置 5 秒转后台/等待、后台唤醒、子代理并发，测策略本身的收益。
3. **原版 Superagent**：当前 worker preset、路由和并发策略。
4. **企业版原生 DSH**：SQLite 默认，以及 PostgreSQL 单活。
5. **企业版 DSH SDK 对等体**：必须加载相同 worker 预设和并发策略，单列进程/IPC/恢复成本。

任务样本要包含：长构建或测试命令（超过 5 秒、超过 60 秒）、可并行拆分的子任务、长短混合以及纯短任务。记录完整时间线：

`提交 → Trigger 持久化 → Decision/Ticket → worker 第一个 token → 首次工具转后台 → 后台任务与模型/子代理重叠时段 → 后台完成到唤醒 → worker 完成 → 最终回复可见`

同时记录：前台等待越过阈值的比例、并发工具/子代理数、worker 槽占用、队列等待、工具受理 p95/p99、模型首 token 延迟、整单 p50/p95。只比整单时间无法区分模型差异，只比受理延迟会漏掉真正的并发收益。至少跑多轮并覆盖并发 1、目标并发和过载；当前仓库可先做 DSH 两配置与原版 Superagent 的对照，企业版实现后再补齐其余组。

## 8. 进一步提速候选（待验证）

当前已经验证有效的抓手是：工具等待快速转后台、后台完成主动唤醒、主 Session 不等待 worker、多个子代理/worker 并发。再往上一层优化，重点是减少每次长工具的固定等待、冷启动时间和串行模型步数，而不是先把 SQLite 换掉。

| 候选 | 省掉的时间 | 预期收益 | 代价/风险 | 优先级 |
| --- | --- | --- | --- | --- |
| 已知长命令直接后台启动；模型可显式选择后台；降低/自适应等待阈值 | 当前 worker 每个长工具最多先空等 5 秒；worker 子代理默认阈值是 60 秒 | 长命令密集的任务收益直接，属于现有优势的自然延伸 | 后台任务增多、结果回收和上下文噪音；模型可能在需要结果时过早继续 | 最高，先做 |
| 预热工作区与会话：持久 git 对象缓存、worktree/CoW 快照、依赖缓存；SDK 对等体预启 worker host/Session | 每个 Ticket 的 clone/install、Session 启动和工具装载 | 冷任务和多工单并发时明显；不改变授权后的执行语义 | 磁盘/内存成本；缓存失效、隔离和基础镜像污染；被拒绝任务上的预启浪费 | 高，先做只读预启和缓存 |
| 只读预取：在 Eval/授权判断期间并行收集 git 状态、仓库索引、构建清单，接受后注入 worker 上下文 | worker 前几轮重复的探索工具调用 | 把可并行的只读调查前移，缩短首个有用 token 之前的时间 | 信息可能过期或带偏模型；只允许有界、只读、确定性的预取，不在接受前执行可能产生副作用的测试/构建 | 中高，需限制范围 |
| 显式任务快车道：受信任来源的“新建任务”使用快速小模型或确定性路由，跳过长评估；提前预启工作区和 Session | 主 Session Eval 的整轮模型延迟 | Chat/本地任务和清晰需求收益大 | 明确请求里也可能包含停止、忽略或追问；必须有独立“新建任务”动作或快速分类并保留回退，不能对所有消息无条件跳过 Eval | 中高，可先用于 Chat 测试 profile |
| 推送式入口：GitHub webhook 替代 60 秒轮询，保留轮询兜底；Chat 已是直接推送 | GitHub 路径 0 到约 60 秒的等待 | 对真实 GitHub 工单是显著且直接的速度提升 | 需要公网回调安全、验签、去重和兜底，增加部署复杂度 | 高，企业版真实使用值得做 |
| 并行子代理、测试分片、依赖感知调度 | 多个独立调查/构建/测试的串行时间 | 对可拆分任务提升大；不改善纯串行任务 | 文件冲突、重复工作、token 和机器成本；必须有分区和合并/验证门槛 | 中高，只对可并行任务开启 |
| 投机/对冲执行：同一任务两个隔离 worker，先通过验证的方案发布，另一个取消 | 高价值任务的尾延迟和单次尝试失败 | 对昂贵的慢任务可降低 P95，但平均成本近倍增 | 工作区隔离、取消/核对、只发布一次；外部副作用不能双发；token/算力预算 | 低，按工单显式开启 |
| 多主 Session / 并行 Eval | 高并发下主 Session 串行造成的排队 | 提升吞吐，不改善单个空载任务 | 路由一致性、上下文/记忆分离、去重和容量控制；可能引入重复决策 | 低，等队列实测成为瓶颈后再做 |
| 本地 SQLite 热路径 + 异步写 PostgreSQL | 单机热路径的 DB 往返 | 单机上 SQLite 原本就快；异步复制会削弱确认后的持久性 | 崩溃丢已确认工作的风险；只有引入同步确认的复制或共识才可接受 | 不建议作为默认；先优化事务和就近部署 |

### 8.1 推荐的 Fast Profile

如果目标是“在现有原版优势上再快一档”，建议先做以下组合，作为可选 WorkerProfile，而不是一次性把所有复杂机制都打开：

1. **主动后台化。** 已知长命令或历史耗时超阈值的命令直接在 t=0 转后台，不等 5 秒超时；worker 对 job 的等待降到只“真正需要结果时”才等。子代理的 60 秒阈值单独调优。目标是让每次长工具少一段纯空等。
2. **暖启动。** 复用本地 git 对象和依赖缓存，工作区用 worktree 或 CoW 快照创建；DSH SDK 对等体维护长驻进程和内建 Session 模板。只有在长工具、冷启动或 SDK 对等体成本实测占主导时才加池，不能为池而池。
3. **把只读调查前移。** 对明确、已可接收的请求，在 Eval 和接受的同时准备只读上下文和工作区，授权后 worker 立刻拿到；不在授权前执行有副作用的命令。
4. **缩短控制面。** Chat 已经是直接入口；对企业 GitHub 使用 webhook 加轮询兜底。对受信任来源的新建任务增加快速路由，但“停止/追问/忽略”仍走原路径。

这套组合直接作用在已经证明有效的并发机制上，收益来源明确：每减少一次 5 秒空等、每次 worker 子代理空等或一次冷启动，整单 wall-clock 就少一段；不需要先承担多实例、多路由或投机执行的一致性成本。

### 8.2 哪些先不要做

- **不要为了速度把热路径搬到异步数据库复制。** 现有工具受理依赖“提交后才返回”的持久性；未同步复制就确认会降低可靠性。跨节点时先用同地域 PostgreSQL、合批和减少往返。
- **不要默认开启投机/对冲执行。** 两个 worker 同时改同一任务会把成本翻倍并引入合并、取消和外部副作用问题；只适合明确的高价值/长尾工单，配合隔离工作区和单一发布门槛。
- **不要在没测到主 Session 排队前并行多个 router。** 单任务空载时不会更快，反而破坏现有集中评估的清晰性和去重逻辑。

### 8.3 验证优先级

先记录当前每个阶段的时间并据此选择：如果长工具占比高，先做主动后台化和更低等待阈值；如果开工慢，做暖启动、只读预取和快速路由；如果 GitHub 入口慢，做 webhook；如果高并发下队列等待才增长，再做多 router/多实例。比较时同时看整单 wall-clock、每工单模型调用次数、token 成本、后台任务数和冲突率；更快的定义不能只看首 token 或受理延迟。

## 9. 参考来源

本机 DSH 0.4.0-rc.2：

- `docs/subsystems/subagent.md`
- `dsh-acp/README.md`
- `dsh-sdk-jsonrpc-server/README.md`
- `dsh-session-persistence/README.md`
- `dsh-session-persistence-sqlite/README.md`

DeepSeek Harness 官方文档（调研日可访问）：

- [ACP subagent](https://github.com/deepseek-ai/deepseek-harness/blob/master/packages/subagent/subagent-acp/README.md)
- [Codex subagent](https://github.com/deepseek-ai/deepseek-harness/blob/master/packages/subagent/subagent-codex/README.md)
- [Claude Code subagent](https://github.com/deepseek-ai/deepseek-harness/blob/master/packages/subagent/subagent-claude-code/README.md)
- [DSH SDK subagent](https://github.com/deepseek-ai/deepseek-harness/blob/master/packages/subagent/subagent-dsh-sdk/README.md)
- [持久 ACP subagent 的 RFC 讨论](https://github.com/deepseek-ai/deepseek-harness/discussions/15616)

本仓库代码索引：`src/executor/dsh.ts`、`src/core/ports.ts`、`src/app/tools/executor.ts`、`src/app/store.ts`、`src/app/store-read.ts`、`src/app/effects.ts`、`src/app/migration.ts`、`src/app/runtime.ts`、`src/deployment.ts`、`cordis.patch.yml`、`package.json`。
