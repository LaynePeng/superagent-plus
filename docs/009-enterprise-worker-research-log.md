# 009 Research and Decisions

> Supports the design document `010-enterprise-worker-and-storage.md`.

This file keeps the research facts, the choices between designs, the confirmed constraints and the open questions. It is not an implementation specification; the design that has settled lives in the main document.

Last updated: 2026-12-31. The research covered the prototype in this repository (0.1.0) and the DSH 0.4.0-rc.2 installed on the machine.

## 1. Confirmed constraints

- **H1: the first supported harness is DSH.** The test environment needs one DSH installation only; running the tests must not require Codex, Claude Code or another ACP agent.
- **H2: the performance advantage has two parts, fast asynchronous acceptance and concurrent end-to-end execution.** In measurements the original Superagent was clearly faster than DSH used directly without the same concurrency tuning. Besides returning from an acceptance without waiting, it moves foreground tools to the background quickly, wakes the worker when they complete, and overlaps tool execution with model thinking, other subagents and other workers. The design must keep worker execution, model responses, downstream consumption, external process starts and long database operations out of the acceptance path, and it must not lose this execution policy.
- **H3: besides GitHub, a local Chat Source is needed to submit tasks directly.** It is a test entry first, and also an entry for tasks that depends on no external chat service; tests must not be forced to simulate GitHub Issues, comments or third-party bot events.

## 2. The choices this design makes

These are the design choices made to implement H1 and H2. They are not product decisions the user confirmed separately:

| ID | Choice | Main reason |
| --- | --- | --- |
| D1 | The worker becomes `WorkerBinding + Run + WorkspaceLease` instead of "a directory plus a DSH Session", and execution runtimes plug in through an Adapter. | Domain state must not depend on DSH Session events, and changing the runtime must not change the Ticket rules. |
| D2 | DSH native in-process mode is the default runtime, and the performance and capability baseline is measured on it. | It exists today, has no cross-process protocol cost, and keeps every DSH tool, question and approval. |
| D3 | The first non-native mode is still DSH: an independent worker host started from the SDK JSON-RPC server of the same DSH version. | One DSH installation verifies the Adapter, Session recovery and the control channel without a second harness. |
| D4 | The DSH SDK, not ACP, is the first DSH peer protocol. | The SDK has Session events, recovery, approvals and user questions; the automation surface of ACP is narrower. ACP can follow as a general protocol adapter. |
| D5 | The DSH SDK peer uses a long-lived worker host that carries many Sessions; it does not start one DSH process per Run. | The process start cost stays out of task execution and later turns, and the process can be reused. |
| D6 | `ctx.subagents` is not the session layer of a persistent worker, and external subagents are not enabled in the first release. | An external subagent runs once and accepts no further input, recovery or questions; delegation-style additions wait until both DSH modes are stable. |
| D7 | SQLite stays the default; the first external store implements PostgreSQL only; there is no general SQL dialect layer first. | SQLite-specific SQL is spread widely, and the JSONB, row locks, `SKIP LOCKED`, notifications and operations of PostgreSQL are enough for the first enterprise implementation. |
| D8 | The command boundary becomes asynchronous while domain rules stay synchronous; a unit of work commits domain writes, receipts and queue rows atomically. | A network database client is asynchronous, and a synchronous illusion or sync-over-async would hold up the process. |
| D9 | The queue uses database leases and fencing; one active instance on PostgreSQL comes first and many instances later. | A single-process directory lock and in-memory scheduling do not cross instances, and changing the database alone solves neither ownership, replay nor workspaces. |
| D10 | The domain store, the DSH Session log and the workspace are designed as three separate planes; full transcripts and large artifacts stay out of the domain store. | Their lifecycles, ownership and scaling differ, and a shared Session log does not by itself give a live Session one owner. |
| D11 | A first-class local Chat Source is added with a Chat page in the management panel and a local management API; it depends on no GitHub, external chat service or bot CLI. | A test can start DSH and Superagent only, type a task and see the reply in the same Thread; scripts drive it through the local API. |
| D12 | Chat bypasses neither the Policy nor the Eval and never writes a Ticket directly; the test profile lists the allowed local identity `tester`, and a production profile keeps Chat off or allows local operators only. | One Ticket state machine and one authorization path remain, and no bypass exists that only works for tests. |
| D13 | GitHub is not a global prerequisite of startup; the deployment check splits into the execution environment and the Sources, and a GitHub failure pauses GitHub only. | Otherwise a Chat test without GitHub would still be stuck on the GitHub CLI and repository check. |
| D14 | A Chat conversation is a container of Threads; a new root message starts a Thread and replies land on the same Thread. Ticket state, messages and replies still live in Triggers, Threads and the Outbox. | All the messages of one conversation must not be mixed into one Thread, and no second copy of the task state may exist on the Chat side. |
| D15 | Moving tool waits to the background, waking on completion, subagent and worker concurrency and the capacity count become the execution policy of a WorkerProfile; native mode and the SDK peer use the same tuned preset, and the benchmarks compare the execution policy and the orchestration cost in separate layers. | The measured speed comes from concurrent overlap, not only from an asynchronous database receipt; an Adapter or an SDK default configuration that falls back to synchronous waiting loses end-to-end performance at once. |

## 3. Open questions

- **The multi-tenancy boundary**: is the enterprise edition one deployment or one schema per enterprise, or many tenants on a shared database? With a shared database, the tenant key must enter the primary keys, unique constraints, queue partitions and queries from the first day.
- **The first scope of the DSH peer**: an independent process on the same machine first, or a remote worker host at the same time? The recommendation is the same machine first, with remote execution and its workspace and service discovery in a later stage.
- **Human intervention during a run**: which questions and approvals of the DSH SDK peer go through native protocol events, and which through control tools or the static policy? How does the product show the degradation when a capability is missing?
- **Data retention and compliance**: are full tool transcripts, long-term audit, or BYO database, object storage and KMS required? This decides the priority of Session persistence and object storage.
- **When many instances are needed**: is the near-term need only an external store, backups and controllable operations, or horizontal scale? If scale, shared Session logs, shared or remote workspaces and task leases must enter the scope together.
- **The target load and budget**: the number of concurrent Tickets, the distribution of tool calls, the acceptable p95 and p99 and the queue wait. The numbers are fixed after the first baseline measurement; the current numbers are design targets only.
- **The comparison configurations**: a comparison with DSH used directly must state the preset, the shell and job wait thresholds and the concurrency settings; "unconfigured DSH" and "DSH with the same execution policy" are measured separately, or the result mixes the policy difference into what should be the orchestration difference.
- **Other databases**: is there a MySQL deployment that must be supported? MySQL is not part of the first implementation.
- **The first harness other than DSH**: decided once native DSH and the SDK peer are both stable; no adapters are written for a group of harnesses ahead of time.
- **How far Chat is exposed in production**: the test profile allows local operators only. Whether production may allow signed-in users, how a user identity maps to a tenant, and whether attachments are needed wait for the enterprise identity design. The first release is plain text through the local management entry only.

## 4. Research findings

### 4.1 What DSH can connect to

- `ctx.subagents` in DSH is the unified delegation entry, with external providers for ACP, Codex, Claude Code and the DSH SDK. The provider documents state that every delegation starts a new process or Session, runs once and accepts no further input or recovery; it returns the final assistant text or a safe diagnostic and copies no tool trace to the parent Session.
- An external subagent therefore suits "delegating a subtask" and cannot be the persistent worker of a superagent by itself. Wrapping it in a DSH supervisor (tier B below) can run a whole task, but adds one agent and its start cost, and the external execution still cannot be questioned midway, so it is not recommended as a long-term structure.
- The capability in the other direction differs: the ACP server and the SDK JSON-RPC server of DSH let an external controller create, resume, prompt and cancel Sessions and receive events. ACP supports `session/list`, `session/resume`, `session/close` and multi-turn `prompt`; the SDK supports `session/resume`, an event and status stream, and can forward approvals and user questions once configured. This is the workable path for a control plane that drives DSH.
- The DSH SDK server manages many Sessions by `sessionId`. It provides no remote workspace service, and its default transport is local stdio. A long-running deployment needs the control plane to manage processes, ownership and recovery.

### 4.2 The installation and its dependencies

- The DSH installed on the machine is `0.4.0-rc.2`, while the prototype's `package.json` pinned `engines.dsh` and its peer dependencies to `0.2.1-alpha.2`. The prototype and the installed version therefore needed a compatibility check, and a new capability of the installed DSH could not be assumed to be available to code compiled against the older one. This repository now declares `^0.4.0-rc.2` and was loaded and exercised against that version.
- In the installed DSH, the `dsh-acp` and `dsh-sdk-jsonrpc-server` packages resolve; `dsh-subagent-acp`, `dsh-subagent-codex`, `dsh-subagent-claude-code` and `dsh-subagent-dsh-sdk` do not resolve directly and need their official bundles or packages installed first. The DSH-first route depends on none of these four providers.
- The official documents state that the Codex and Claude Code subagents use a pinned native CLI version and support neither multiple turns, recovery nor pooling; the ACP subagent starts a new process per Run; the DSH SDK subagent starts a complete child DSH every time. None of them can be used as "an existing persistent Session".
- Loading the prototype against DSH 0.4.0-rc.2 surfaced three differences that the prototype, written for 0.2.x, did not handle: bundle entries must name the package as it is installed; scripts are admitted to the management API only after the launch token is exchanged for a Cookie; and stopping a worker's subagents uses the `interrupt` and `waitForTreeWork` interface instead of the earlier `drainChildren`. All three are fixed in this repository.

### 4.3 How the prototype's worker is coupled

- `workerSessionId(ticketId)` derives `worker-<ticketId>` directly and `ticketExecution` derives the directory from the configuration, so a Ticket, its Session and its directory correspond one to one.
- The `Executor` port has only `start`, `deliver` and `stop`, which assumes that a running worker can always receive further input.
- Whether an Input was delivered or read, whether a turn ended and whether it failed are driven by the DSH events `agent/status`, `agent/inbox/claimed`, `session/event` and `agent/error`.
- The worker reports its state and asks questions through the DSH tool `orchestrator_report`; another harness has no such tools and needs a protocol control channel or a degraded mapping.
- `WorkerSlots` is an in-process count; launching, cancelling and turn recovery depend on objects of the current process, and DSH Sessions are obtained and operated through `context.agents`. Capacity, recovery and cancellation do not carry across instances.

### 4.4 How the prototype's storage is coupled

- One `Store` manages the domain aggregates, the settings, the prompt versions, the Outbox receipts and the KV records; the Engine's `Repositories` are only part of what it does.
- `Effects` operates on `store.db` directly, bypassing `Store`; `store-read` takes the SQLite `DatabaseSync` directly; `migration` runs SQL directly. The four `Repositories` interfaces alone are not enough to replace the database.
- The code uses SQLite-specific features: generated columns (`json_array_length`, `->>`), `json_extract`, `json_each`, `json_patch`, ordering by `rowid`, `INDEXED BY`, `INSERT OR IGNORE`, `SAVEPOINT`, `PRAGMA`, and raw SQL in the migrations.
- Engine commands and repository access are synchronous; effect execution and the set of running queue rows live in memory; the runtime takes a directory lock on the whole `stateDir` so that only one process enters. `afterCommit` also cancels the DSH Session turn of the current process directly.
- The change therefore covers the transaction API and boundary, idempotency and concurrency control, queue leases, migrations and read models; adding a database driver is not enough.

### 4.5 Whether SQLite is the bottleneck

- Today there is one active process and one writer. SQLite in WAL mode provides concurrent reads and serializes writes; at a moderate write volume SQLite is not necessarily the first bottleneck. While the scale fits one process, long transactions, query design, backups, the single machine and operations come first.
- The direct value of an external database is centralized backups and point-in-time recovery, operations outside the host, coordination across processes and independence from one machine's storage. Replacing SQLite with PostgreSQL does not by itself provide multi-instance throughput.
- Real horizontal scale needs durable task leases, row locks or versions on aggregates, one owner per Session, a shared Session log and a usable workspace. It is verified as a separate stage.

### 4.6 The three persistence planes

- The domain store holds Triggers, Threads, Tickets, Assignments, the Outbox, the queue and the settings.
- The DSH Session log goes through the separate `sessionPersistence` seam: the shipped profiles use JSONL by default, SQLite is an optional provider, and a third party can implement the same service contract. The domain SQLite in the prototype's `stateDir` does not mean the DSH Session log is in the same database.
- A workspace is a local directory or, later, a remote workspace. Even after the first two planes move to PostgreSQL, a distributed worker still needs a remote or shared workspace; placing a git directory on a shared disk brings lock and consistency problems and is not the recommended first choice.
- A shared Session log does not mean the same Session may be driven by two instances at once; each Session still needs one owner, and a resume takes ownership and checks the interrupted turn first.

### 4.7 Performance facts and judgements

- Today the `Effects` queue is kicked by a microtask after commit, while intake, Evals and the like still advance on the fixed two-second pass. The important wake-ups must therefore not all be left to a timer, and it would also be wrong to assume every path currently has a two-second delay.
- The time spent in a worker tool must be split into "the tool is accepted" and "the result is consumed later": a report tool must not wait for the main Session's model turn before returning its receipt; the start of an external subagent, the model's reasoning and its final answer often make up most of a task's completion time.
- A long-lived DSH SDK process, Session recovery and connection reuse lower the repeated start cost, but the in-process native Session remains the shortest path; a peer pays off only when isolation, recovery or remote execution is worth the cost.
- There is no formal benchmark baseline for the prototype yet. The 20 ms, 100 ms, 250 ms and 200 ms in the design document are target budgets to be calibrated after a baseline measurement, not achieved figures to quote.
- **Measured feedback: the original Superagent is clearly faster than DSH itself.** There are no figures from a common task, model and concurrency configuration, but the code supports the direction: in `cordis.patch.yml` the bash and pwsh foreground waits and the job waits of the worker and the main Session are all 5 seconds (`timeoutMs`, `maxTimeoutMs`, `waitTimeoutMs`, `maxWaitTimeoutMs`); a long tool moves to the background at the limit, and the worker keeps thinking or starts subagents; when a background job or a subagent ends it wakes the worker, and meanwhile the Ticket stays working and holds capacity. `docs/003-execution.md` also records the 60-second threshold of the `standard` preset that subagents keep, and the 30-minute limit on background work. DSH used directly without this tuning and scheduling leaves the wait inside the model turn.
- An earlier conclusion that "DSH used directly is fastest for a single task" counted only the orchestration steps and ignored the serial idle time caused by tool waits, so it does not hold. "Fast acceptance", "fast start" and "fast wall-clock" must be separated, and on tasks with long commands or parallel subtasks the last one can reverse through overlap.

### 4.8 Why tests need a local Chat Source

- Driving tests through GitHub Issues, comments or the Feishu bot needs external accounts, a repository, CLIs, the network and polling. Such tests are hard to keep stable and fast, and an external failure looks like an orchestration failure.
- The prototype started its runtime only after the GitHub deployment check: `Setup.resolve()` resolved the GitHub repository and account, and `Runtime.initialize()` installed no worker events and started no passes or effects until setup completed. Source configuration, prompts and environment variables also read the GitHub repository and account directly. A Chat Source alone would therefore not produce a path that can be tested without GitHub; source readiness had to be separated as well (D13).
- The existing domain model already provides everything Chat needs: a Source produces Triggers, a Thread carries the messages, an Eval produces a Decision and a Ticket, Subscriptions and Inputs handle follow-ups and recovery, the Outbox and a Channel send receipts and results, and Triggers and receipts are idempotent by stable ids. Chat needs no separate message table or Ticket state machine (D14).
- `prompts/admission.md` states that an explicit request skips the rule assessment and is routed by the main Session, so when a local user on the allowed list submits a task as an explicit (direct) request, the main Session accepts it through its normal routing. Chat needs neither to bypass the Eval nor to fake a matching rule.
- The management API is registered on the loopback address only and checks the same-origin header, and the panel already has polling and routing. Chat reuses this local boundary and the existing read models of Threads, Tickets and receipts to serve both the panel and scripts; no separate chat server is needed.
- The Chat entry submits directly to the runtime and polls neither a file queue nor external message bodies: once the message is stored as a Trigger it requests a pass, the channel has no polling interval of its own, and the entry waits for neither the Eval, the model, the worker nor the reply.

### 4.9 The design strengths of the prototype and how they make it fast

The prototype's speed does not come from moving tools to the background alone. The mechanisms below work together in the code and the documents and are grouped by what they do; an enterprise redesign most easily flattens them in its abstraction layer.

**A. Fewer model turns and less waiting**

- A foreground wait of 5 seconds moves to the background and completion wakes the worker; while a command runs the worker can receive a new message at its next step instead of being held by one long tool call (`docs/003-execution.md`).
- A follow-up skips the Eval: a person's message on a subscribed Thread becomes an Input of the Ticket directly, and an ended Ticket that a person did not stop resumes under its Mandate without a new assessment (`src/core/intake.ts` queues only messages that no Ticket is responsible for).
- Explicit requests and inferred candidates split: an explicit request from an allowed sender is decided by one `orchestrator_route` call, and only an inferred candidate goes through the read-only `orchestrator_eval` (`prompts/dispatch.md`).
- Batching, deduplication and many decisions in one call: the Triggers queued on one Thread form one Eval, and a Trigger that already produced a Ticket produces no new one (`src/core/evals.ts`); several candidates that are already settled are decided in one routing call, with the reads they need issued alongside.
- An economical context: candidate and Ticket cards carry a 160-character preview only; a Trigger is capped at 600 characters and an assignment text at 1500, each with a read pointer (`src/app/cards.ts`, `src/executor/dsh.ts`); the assessment window takes the first five messages of the Thread and five on either side of the Trigger; the worker preset includes context compaction and tool-result pruning. A shorter routing turn makes the model return faster.
- A model per role: the main Session and the workers can be configured with different models (`src/app/sessions.ts` reads `eval.model` and `executor.model`), so routing can use a smaller, faster model.
- The worker decides its own follow-ups: it handles a request in its scope and hands back the others, and the main Session stops work only when a person asks, which saves routing turns.

**B. Capacity and state measured by real activity**

- A turn that ends is not work that has ended: while a background job or a subagent still runs, the Ticket keeps its slot and stays working, and completion wakes the worker.
- A hand-off releases at once: after ready, blocked or a question the capacity is released immediately, and a job left for a person, such as a server to preview, holds no capacity.
- A person's message has one extra unit beyond the limit, and its wake-up precedes a new launch, so a person is never held behind a queue of new Tickets.
- The main Session is never held by a worker: its routing tool set is small and it investigates no code itself.
- The effect queue coalesces waiting work by kind and key and uses `generation` to keep an older attempt from overwriting newer content (`src/app/effects.ts`); a burst of reports never piles up into a backlog.

**C. No finished work is wasted**

- Transient failures are told apart: network and provider failures are retried three times with backoff, while a deterministic failure, such as a failed prepare command, is not retried.
- A Policy change does not cancel running Tickets; the change is recorded and delivered (the table of rejected concepts in `docs/001-domain.md`).
- Acceptance is idempotent: a Trigger id derives from the Source's message id and an accept is idempotent by Trigger id, so a replay dispatches nothing twice.
- Replies keep order per Ticket and conversation rather than globally; a stuck conversation delays no other Ticket.

**D. Quiet by default**

- Progress reports stay internal (`orchestrator_report progress` does not notify the main Session); a message leaves the system only when a person must act or can use a result. Fewer messages mean fewer model turns, less Outbox work and less of a person's attention taken (`docs/000-philosophy.md`).

The ways an enterprise redesign most easily loses these strengths: treating the end of a turn as the end of a Run; routing or assessing every message again; one model call per event; pushing a full transcript into the routing context; one model configuration for every role; measuring capacity by a fixed timeout or by the end of a turn; keeping one queue row per event with global ordering; retrying or cancelling every failure alike; explaining the state with more notifications.

## 5. Alternatives and why they were set aside

| Alternative | Decision |
| --- | --- |
| Use the DSH SDK, Codex or Claude Code provider of `ctx.subagents` as a persistent worker | Rejected. One activation runs once and accepts no further input, recovery or interaction, and the result is mostly final text. It may remain a delegation ability inside a worker. |
| A DSH supervisor wrapping an external subagent to run a whole task | Not a long-term architecture. It adds one agent and its start cost, and the external execution still cannot be questioned midway; it serves only as a later verification form. |
| Replace the database driver only, or let an ORM generate SQL for two databases | Rejected. The queue, the read models, the migrations, the synchronous transactions and the single-active assumption all depend on SQLite, and a driver abstraction cannot hide the differences in behaviour. |
| A general SQL layer or MySQL support first | Not a priority. Without a stated need, one complete PostgreSQL implementation is more reliable than the lowest common denominator of several databases. |
| A synchronous database bridge on a thread or a worker thread | Rejected. Network I/O stays asynchronous, and a blocking bridge moves the wait onto the thread and the connection; the transaction boundary should be explicitly asynchronous. |
| Running several control-plane instances as soon as PostgreSQL is added | Rejected. Without row locks or versions, task leases, Session ownership and a workspace design, work is executed twice and cannot recover. |
| ACP as the first external protocol | Not adopted yet. The surface of ACP is narrower, and DSH-first verifies the fuller Session, recovery and interaction abilities through the SDK. ACP remains the general adapter protocol. |
| Supporting several external harnesses first | Not adopted. The constraint is DSH-first with tests that depend on DSH only; native DSH and the SDK peer are made solid first. |
| Splitting into microservices to scale | Not adopted. What is needed now is a modular monolith with durable coordination; splitting services before there is evidence of scale adds complexity to Session ownership and deployment. |
| Explaining the prototype's speed only by "asynchronous tools return fast" | Incomplete. A fast acceptance is only the first step; the measured advantage also comes from moving foreground waits to the background quickly, waking on completion, running several subagents and workers in parallel, and never holding the main Session with a worker. Optimizing the database receipt alone loses most of the gain. |
| The Feishu bot or GitHub comments as the main test entry | Not the main test entry. They need external accounts, the network and polling, and an external service can change the result; they remain the real integration check. |
| A Chat test entry that creates Tickets directly and skips the Eval and the Policy | Rejected. It would create a second state machine and an authorization bypass, and it would not test the real acceptance, routing and approval behaviour. |
| Chat as a main-Session tool or a DSH web Session rather than a Source | Rejected. Without Triggers, Threads, Subscriptions and Channels it cannot cover Ticket recovery, subscribed messages and Outbox replies. |
| Chat on a local file or SQLite queue with polling | Not adopted. It adds latency and a second store for nothing; the local runtime can call the acceptance entry directly and request a pass. |
| Treating a whole Chat conversation as one Thread | Rejected. Several unrelated tasks would enter one Eval batch; the Thread of the root message is the unit of work, and a reply names its Thread explicitly. |
| A message table and a Thread timeline of Chat's own | Rejected. Triggers, Threads and the Outbox already cover idempotency and the timeline; a second copy would fork the state. |

## 6. Risks

- The latency of a tool receipt can be eaten up by a unit of work that preloads after the asynchronous change, by N+1 round trips, by connection pool waits or by cross-instance notices; the fast-path benchmark is the regression gate.
- A false kind of asynchronous work (an untracked Promise or an in-memory queue) returns quickly but loses work in a crash, so it cannot stand as an acceptance receipt.
- Recovery after an external or peer process is killed can repeat side effects; the work must be reconciled and may enter `in_doubt`, and a start is never replayed automatically.
- The DSH SDK peer brings process start, IPC and Session recovery costs; the default native mode must not pay for the peer's abstraction on its normal path.
- The security boundary cannot depend on the harness protocol: the execution identity, sandbox, credentials, network and approvals are defined at the profile layer.
- A local Chat identity is a test or local-operator identity, and it could be forged if exposed to a network directly. The management entry must keep its loopback listener and same-origin check, the Policy still checks the allowed list, and production use waits for a real identity.
- Audit information such as external transcripts and token usage is incomplete across harnesses; the records must keep "not obtained" and never produce an apparently complete audit.
- The enterprise abstraction may flatten the acceleration semantics the prototype has verified: follow-ups skip assessment, an explicit request takes one routing call, the context is bounded, capacity follows real activity, effects coalesce, and only transient failures are retried. Sections 1.2 and 3 of the design document list them as invariants, and the reviews of the Adapter and the storage changes check them one by one.

## 7. Comparing the speed (a measured direction, no quantified conclusion)

**The confirmed direction: on comparable tasks, the original Superagent is clearly faster than DSH used directly.** The enterprise runtime is not built yet, so there are no benchmark figures for all three under the same conditions. The original's speed comes mainly from its execution policy: foreground tool waits move to the background quickly, and tool execution overlaps with the model's continued thinking, parallel subagents and several workers, rather than the model itself getting faster.

An earlier conclusion that "DSH used directly is fastest for a single task" compared only the orchestration steps and ignored the serial idle time of a long tool holding the model turn; it has been corrected.

| Dimension | DSH used directly | The original Superagent | This design (native DSH) |
| --- | --- | --- | --- |
| Submission to Trigger | Typed into the Session, with no Source layer | GitHub polls every 60 seconds by default, so the wait can approach a whole cycle; Feishu depends on event arrival | Local Chat submits directly and requests a pass, with no polling cycle |
| Submission to the start of execution | Shorter: the user's message enters the current DSH Session | One more layer: the Source, the Eval, the main Session's routing, the Ticket creation and the worker launch | The same start cost remains; Chat shortens only the wait at the Source and removes no routing |
| Whether long tools overlap with thinking | Depends on the preset and configuration; without the same tuning a foreground wait holds the current turn | Shell and job waits of the worker and the main Session are capped at 5 seconds, then move to the background or return; the worker keeps thinking and starts subagents; a completion wakes it | Native mode keeps the policy; the WorkerProfile records the thresholds and the concurrency explicitly. The SDK peer keeps it only with the same worker preset, and the default SDK configuration degrades |
| Wall-clock of one task | On tasks with long commands or parallel subtasks, an untuned direct use may be slower; with the same execution policy on DSH, the gain of the policy itself shrinks or disappears | Measured as clearly faster than untuned DSH. The extra routing and relay cost is covered by the concurrent overlap | No gain in model speed; the goal is that native mode is not noticeably slower than the original. If PostgreSQL, leases or the SDK peer cancel out the concurrent gain, the design fails |
| Tool acceptance on the fast path | No superagent Ticket tools | A local SQLite transaction and the in-process queue; an asynchronous tool only persists and returns, waiting for neither the worker nor the model | SQLite by default is close to the original; the native Adapter stays thin; PostgreSQL adds network round trips, with a target of p95 < 100 ms (not verified) |
| Subagent and multi-worker concurrency | DSH can be configured with several Sessions and subagents but has no superagent-style Ticket orchestration, capacity or continuous driving | A worker stays working and holds capacity while its background work runs; completion wakes it; `maxWorkers` limits concurrency, and a person's new message has an extra priority slot | The capacity count is kept and generalized; PostgreSQL leases and many instances raise the throughput potential, but the main Session still needs one sticky owner |
| The test loop | Manual work or a script of one's own | An end-to-end test through GitHub or Feishu needs external accounts, the network and polling | Chat needs DSH only; the external services and the GitHub polling are gone, while the completion of a real task still depends on the model and the worker |
| The model itself | The same | One more routing call by the main Session; concurrency hides part of the wait | The same; the design changes only the overlap and the coordination and reduces no inference |

### 7.1 How to compare correctly

- **Separate the three kinds of "fast".** Fast acceptance: a tool call returns once it has written. Fast start: how soon after submission the worker begins. Fast completion: the wall-clock from the user's submission to the final reply. The original's advantage over DSH lies mainly in the third; PostgreSQL and cross-process workers may mainly hurt the first two, and the third must not be sacrificed for them.
- **DSH used directly is not a fixed baseline.** DSH itself supports background tools, wake on completion and subagents; the gap comes from the specific execution policy and orchestration of superagent. The comparison needs both "DSH with its default configuration" and "DSH with the same 5-second background wait, waits and concurrency policy", or the measurement shows a policy difference that cannot be attributed to the superagent architecture.
- **This design should not aim to be "faster than the original".** Without more concurrency or less storage cost, the reasonable target of native DSH mode is a wall-clock that is not noticeably slower than the original; the added cost of the SDK peer and of PostgreSQL is measured separately. Only many instances or the removal of an existing queue or main-Session bottleneck can make it faster.
- **Chat speeds up the test loop.** It changes neither the Eval, the model nor the worker; what it removes is the GitHub polling, the external accounts and the network wait.
- **A fast tool acceptance cannot replace an overlapping execution.** Making only the database receipt faster while the worker waits synchronously for a long tool, or while the SDK peer loads a default single-turn or slow-background configuration, loses most of the measured advantage of the original.

### 7.2 The comparison experiment

With the same model, the same tasks and the same workspace, compare at least:

1. **Untuned DSH used directly**: record the current default preset and wait configuration.
2. **DSH with the same execution policy**: configure the 5-second background wait, the wake on completion and the subagent concurrency explicitly, to measure the gain of the policy itself.
3. **The original Superagent**: its current worker preset, routing and concurrency policy.
4. **This design on native DSH**: SQLite by default, and one active instance on PostgreSQL.
5. **This design on the DSH SDK peer**: it must load the same worker preset and concurrency policy, with the process, IPC and recovery costs listed separately.

The task samples include long build or test commands (over 5 seconds and over 60 seconds), subtasks that can be split in parallel, mixed long and short tasks, and purely short tasks. Record the complete timeline:

`submission → Trigger persisted → Decision or Ticket → the worker's first token → the first tool moved to the background → the period where background work overlaps with the model and subagents → from the background completion to the wake-up → the worker finished → the final reply visible`

Also record the share of foreground waits that crossed the threshold, the number of concurrent tools and subagents, the worker slots in use, the queue wait, the p95 and p99 of tool acceptance, the latency of the model's first token and the p50 and p95 of the whole task. Comparing only the total time cannot tell models apart, and comparing only the acceptance latency misses the real concurrent gain. Run several rounds and cover a concurrency of 1, the target and overload; this repository can run the two DSH configurations against the original Superagent first and complete the other groups once the enterprise runtime is built.

## 8. Candidates for further speed (to be verified)

The levers verified so far are moving tool waits to the background quickly, waking on completion, a main Session that never waits for a worker, and several subagents and workers in parallel. The next layer of optimization aims at the fixed wait of every long tool, the cold start time and the serial model steps, rather than at replacing SQLite first.

| Candidate | Time it saves | Expected gain | Cost and risk | Priority |
| --- | --- | --- | --- | --- |
| Start a known long command in the background directly; let the model choose the background explicitly; lower or adapt the wait threshold | Today every long tool of a worker idles for up to 5 seconds first; the default threshold of a worker subagent is 60 seconds | A direct gain on tasks dense in long commands, a natural extension of the existing advantage | More background tasks, result collection and context noise; the model may continue before it has the result it needs | Highest, do first |
| A warm workspace and Session: a persistent git object cache, worktree or copy-on-write snapshots, a dependency cache; a pre-started worker host and Session for the SDK peer | The clone and install, the Session start and the tool loading of every Ticket | Clear on cold tasks and with many concurrent Tickets; the execution semantics after authorization are unchanged | Disk and memory cost; cache invalidation, isolation and base-image pollution; wasted pre-starts on rejected tasks | High; read-only pre-starts and caches first |
| Read-only prefetch: collect git state, the repository index and build manifests in parallel during the Eval or the authorization decision, and inject them into the worker context after acceptance | The repeated exploration tool calls of a worker's first turns | Moves the parallelizable read-only investigation earlier and shortens the time before the first useful token | Information may be stale or mislead the model; only bounded, read-only, deterministic prefetches, and no test or build with side effects before acceptance | Medium-high; the scope must be limited |
| An explicit fast lane: a "new task" from a trusted Source uses a fast small model or deterministic routing and skips the long assessment; the workspace and the Session are pre-started | A whole routing model turn of the main Session | A large gain for Chat, local tasks and clear requests | An explicit request may also be a stop, an ignore or a follow-up; it needs a separate "new task" action or a fast classification with a fallback, and must never skip the Eval for every message unconditionally | Medium-high; usable first for the Chat test profile |
| A push entry: a GitHub webhook replaces the 60-second polling, with polling kept as the fallback; Chat is already a direct push | The wait of 0 to about 60 seconds on the GitHub path | A clear and direct speed gain on real GitHub Tickets | Needs public callback security, signature verification, deduplication and a fallback, which adds deployment complexity | Implemented in this repository; polling remains the fallback |
| Parallel subagents, test sharding and dependency-aware scheduling | The serial time of several independent investigations, builds or tests | A large gain on tasks that can be split; no gain on purely serial tasks | File conflicts, duplicate work, token and machine cost; partitioning and a merge and verification step are required | Medium-high; enabled only for parallelizable tasks |
| Speculative or hedged execution: two isolated workers on one task, the first result that passes verification is published, the other is cancelled | The tail latency and the single-attempt failure of high-value tasks | Can lower the p95 of expensive slow tasks, but the average cost nearly doubles | Workspace isolation, cancellation and reconciliation, publishing once; an external side effect must never be sent twice; a token and compute budget | Low; enabled per Ticket explicitly |
| Several main Sessions or parallel Evals | The queueing caused by a serial main Session under high concurrency | Raises the throughput; does not help a single task on an idle system | Routing consistency, separated context and memory, deduplication and capacity control; it may introduce duplicate decisions | Low; done after a queue is measured to be the bottleneck |
| A local SQLite fast path with asynchronous writes to PostgreSQL | The database round trips of the fast path on one machine | SQLite is already fast on one machine, and asynchronous replication weakens the durability after a confirmation | The risk of losing confirmed work in a crash; acceptable only with synchronously confirmed replication or consensus | Not recommended by default; optimize the transactions and deploy nearby first |

### 8.1 The recommended fast profile

If the goal is "one more notch above the existing advantage of the original", the following combination is recommended first, as an optional WorkerProfile rather than switching every complex mechanism on at once:

1. **Deliberate backgrounding.** A known long command, or one whose measured duration exceeds the threshold, moves to the background at t=0 instead of waiting for the 5-second timeout; a worker waits for a job only when it really needs the result. The 60-second threshold of subagents is tuned separately. The goal is one less stretch of pure waiting per long tool.
2. **A warm start.** Reuse the local git objects and the dependency cache, create workspaces as worktrees or copy-on-write snapshots, and let the DSH SDK peer keep a long-lived process and a ready Session template. Add a pool only when long tools, cold starts or the peer's cost measurably dominate; a pool for its own sake helps nobody.
3. **Move the read-only investigation earlier.** For an explicit request that can already be accepted, prepare the read-only context and the workspace while the Eval and the acceptance happen, so the worker has them at once after authorization; no command with side effects runs before authorization.
4. **Shorten the control plane.** Chat is already a direct entry; use a webhook with polling as the fallback for GitHub in the enterprise. Add a fast route for new tasks from trusted Sources, while stops, follow-ups and ignores keep their original path.

This combination acts directly on the concurrency mechanism that is already proven, and the source of its gain is clear: every 5-second wait, every idle wait of a worker subagent and every cold start that is removed shortens the wall-clock by that much, without first paying for the consistency cost of many instances, many routers or speculative execution.

### 8.2 What not to do yet

- **Do not move the fast path onto asynchronous database replication for speed.** The current tool acceptance depends on the durability of "return only after commit"; confirming before the replication is synchronous lowers reliability. Across nodes, use PostgreSQL in the same region, batching and fewer round trips first.
- **Do not enable speculative or hedged execution by default.** Two workers editing the same task at once double the cost and bring merging, cancellation and external side-effect problems; it suits only explicitly high-value or long-tail Tickets, with isolated workspaces and a single publishing gate.
- **Do not run several routers in parallel before the main Session's queue is measured.** On an idle single task it is not faster, and it breaks the clarity and deduplication of the current centralized assessment.

### 8.3 What to verify first

Record the time of every stage today and choose from that: when long tools dominate, do deliberate backgrounding and a lower wait threshold first; when the start is slow, do the warm start, the read-only prefetch and the fast route; when the GitHub entry is slow, do the webhook; when the queue wait grows only under high concurrency, do many routers or many instances. Compare the wall-clock, the model calls per Ticket, the token cost, the number of background tasks and the conflict rate together; "faster" cannot be defined by the first token or the acceptance latency alone.

## 9. Sources

The DSH 0.4.0-rc.2 installed on the machine:

- `docs/subsystems/subagent.md`
- `dsh-acp/README.md`
- `dsh-sdk-jsonrpc-server/README.md`
- `dsh-session-persistence/README.md`
- `dsh-session-persistence-sqlite/README.md`

The official DeepSeek Harness documents (reachable on the day of the research):

- [ACP subagent](https://github.com/deepseek-ai/deepseek-harness/blob/master/packages/subagent/subagent-acp/README.md)
- [Codex subagent](https://github.com/deepseek-ai/deepseek-harness/blob/master/packages/subagent/subagent-codex/README.md)
- [Claude Code subagent](https://github.com/deepseek-ai/deepseek-harness/blob/master/packages/subagent/subagent-claude-code/README.md)
- [DSH SDK subagent](https://github.com/deepseek-ai/deepseek-harness/blob/master/packages/subagent/subagent-dsh-sdk/README.md)
- [The RFC discussion on persistent ACP subagents](https://github.com/deepseek-ai/deepseek-harness/discussions/15616)

The code index of this repository: `src/executor/dsh.ts`, `src/core/ports.ts`, `src/app/tools/executor.ts`, `src/app/store.ts`, `src/app/store-read.ts`, `src/app/effects.ts`, `src/app/migration.ts`, `src/app/runtime.ts`, `src/deployment.ts`, `cordis.patch.yml`, `package.json`.
