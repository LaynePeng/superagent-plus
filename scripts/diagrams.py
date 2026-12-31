#!/usr/bin/env python3
"""Generate the architecture diagrams of docs/010-enterprise-worker-and-storage.md as SVG files under docs/diagrams.

Every diagram is declared with boxes, lanes and arrows on an explicit grid, so the images stay readable and can be regenerated
after a design change: `python3 scripts/diagrams.py`. The SVG files are committed; GitHub renders them in the document.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "docs" / "diagrams"
FONT = "'PingFang SC','Hiragino Sans GB','Microsoft YaHei','Noto Sans CJK SC',Helvetica,Arial,sans-serif"
INK, MUTED, LINE = "#1f2937", "#5b6b7f", "#5b6b7f"
KIND = {
    "component": ("#ffffff", "#5b6b7f"),
    "hot": ("#e8f1ff", "#2f6feb"),
    "store": ("#f1f8f3", "#2e8b57"),
    "external": ("#fff7e8", "#d08a00"),
    "session": ("#f6eeff", "#7a4fbf"),
    "design": ("#f3f4f6", "#9ca3af"),
    "alert": ("#fdecec", "#c0392b"),
    "soft": ("#f7f8fa", "#9ca3af"),
}
LANE = {"neutral": "#f7f8fa", "control": "#eef4ff", "storage": "#f1f8f3", "external": "#fff9ee", "runtime": "#f6f0fc", "dark": "#eef1f5"}


def text_width(text: str, size: float) -> float:
    """Approximate the width of `text` at `size`, so labels can be centred and given a background. CJK is one em, Latin about half."""
    width = 0.0
    for char in text:
        if ord(char) >= 0x2E80:
            width += 1.0
        elif char in " il.,:;'|!":
            width += 0.28
        elif char.isupper() or char.isdigit():
            width += 0.62
        elif char in "()[]{}-–":
            width += 0.38
        else:
            width += 0.53
    return width * size


@dataclass
class Box:
    x: float
    y: float
    w: float
    h: float
    name: str
    title: str
    kind: str
    lines: list[str]
    title_size: float

    def anchor(self, side: str) -> tuple[float, float]:
        return {"left": (self.x, self.y + self.h / 2), "right": (self.x + self.w, self.y + self.h / 2),
                "top": (self.x + self.w / 2, self.y), "bottom": (self.x + self.w / 2, self.y + self.h)}[side]


@dataclass
class Diagram:
    name: str
    width: float
    height: float
    title: str
    subtitle: str = ""
    parts: list[str] = field(default_factory=list)
    boxes: dict[str, Box] = field(default_factory=dict)
    arrows: list[tuple[list[tuple[float, float]], str]] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.parts.append(f'<rect x="0" y="0" width="{self.width}" height="{self.height}" fill="#ffffff"/>')
        self.parts.append(f'<text x="24" y="36" font-size="20" font-weight="600" fill="{INK}" font-family="{FONT}">{esc(self.title)}</text>')
        if self.subtitle:
            self.parts.append(f'<text x="24" y="60" font-size="13" fill="{MUTED}" font-family="{FONT}">{esc(self.subtitle)}</text>')

    def lane(self, x: float, y: float, w: float, h: float, label: str, tone: str = "neutral") -> None:
        self.parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="14" fill="{LANE[tone]}"/>')
        self.parts.append(f'<text x="{x + 14}" y="{y + 22}" font-size="12" font-weight="600" fill="{MUTED}" font-family="{FONT}">{esc(label)}</text>')

    def box(self, key: str, x: float, y: float, w: float, h: float, title: str, *lines: str, kind: str = "component", title_size: float = 14) -> Box:
        fill, stroke = KIND[kind]
        self.parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" fill="{fill}" stroke="{stroke}" stroke-width="1.2"/>')
        n = len(lines)
        title_y = y + (h + title_size) / 2 if not n else y + h / 2 - (n * 17) / 2 + title_size / 2 + 2
        self.parts.append(f'<text x="{x + w / 2}" y="{title_y:.1f}" font-size="{title_size}" font-weight="600" fill="{INK}" text-anchor="middle" font-family="{FONT}">{esc(title)}</text>')
        for index, line in enumerate(lines):
            self.parts.append(f'<text x="{x + w / 2}" y="{title_y + 19 + index * 17:.1f}" font-size="12" fill="{MUTED}" text-anchor="middle" font-family="{FONT}">{esc(line)}</text>')
        self.boxes[key] = Box(x, y, w, h, key, title, kind, list(lines), title_size)
        return self.boxes[key]

    def note(self, x: float, y: float, text: str, size: float = 12, tone: str = MUTED, weight: str = "400", anchor: str = "start") -> None:
        self.parts.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{tone}" font-weight="{weight}" text-anchor="{anchor}" font-family="{FONT}">{esc(text)}</text>')

    def badge(self, x: float, y: float, text: str, fill: str = "#2f6feb") -> None:
        w = text_width(text, 12) + 16
        self.parts.append(f'<rect x="{x}" y="{y}" width="{w:.0f}" height="22" rx="11" fill="{fill}"/>')
        self.parts.append(f'<text x="{x + 8}" y="{y + 15}" font-size="12" font-weight="600" fill="#ffffff" font-family="{FONT}">{esc(text)}</text>')

    def arrow(self, points: list[tuple[float, float]], label: str = "", *, dashed: bool = False, color: str = LINE, width: float = 1.6,
              label_at: int | None = None, label_dx: float = 0, label_dy: float = -6, head: bool = True) -> None:
        marker = "arrow" if color == LINE else "arrow-hot" if color == "#2f6feb" else "arrow-store" if color == "#2e8b57" else "arrow-warn" if color == "#d08a00" else "arrow-line"
        d = f"M{points[0][0]:.1f},{points[0][1]:.1f}" + "".join(f" L{x:.1f},{y:.1f}" for x, y in points[1:])
        self.arrows.append((points, label))
        dash = ' stroke-dasharray="6 5"' if dashed else ""
        self.parts.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{width}"{dash} marker-end="url(#{marker})"/>')
        if label:
            segments = [(math.dist(points[i], points[i + 1]), i) for i in range(len(points) - 1)]
            index = label_at if label_at is not None else max(segments)[1]
            (x1, y1), (x2, y2) = points[index], points[index + 1]
            mx, my = (x1 + x2) / 2 + label_dx, (y1 + y2) / 2 + label_dy
            self.label(mx, my, label, color)

    def label(self, x: float, y: float, text: str, tone: str = MUTED, size: float = 12, anchor: str = "middle", weight: str = "500") -> None:
        w = text_width(text, size)
        ax = x - w / 2 if anchor == "middle" else x
        self.parts.append(f'<rect x="{ax - 4:.0f}" y="{y - size + 1:.0f}" width="{w + 8:.0f}" height="{size + 6:.0f}" fill="#ffffff" fill-opacity="0.92" rx="4"/>')
        self.parts.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{tone}" font-weight="{weight}" text-anchor="{anchor}" font-family="{FONT}">{esc(text)}</text>')

    def step(self, x: float, y: float, number: int, text: str, size: float = 13, width: float = 18) -> None:
        self.parts.append(f'<circle cx="{x + 9}" cy="{y - 5}" r="9" fill="#2f6feb"/>')
        self.parts.append(f'<text x="{x + 9}" y="{y - 1}" font-size="11" font-weight="700" fill="#ffffff" text-anchor="middle" font-family="{FONT}">{number}</text>')
        self.parts.append(f'<text x="{x + width + 6}" y="{y}" font-size="{size}" fill="{INK}" font-family="{FONT}">{esc(text)}</text>')

    def legend(self, x: float, y: float, items: list[tuple[str, str]]) -> None:
        for index, (kind, text) in enumerate(items):
            cx = x + (index % 3) * 200
            cy = y + (index // 3) * 22
            if kind in KIND:
                fill, stroke = KIND[kind]
                self.parts.append(f'<rect x="{cx}" y="{cy - 10}" width="18" height="14" rx="4" fill="{fill}" stroke="{stroke}"/>')
            elif kind == "dashed":
                self.parts.append(f'<path d="M{cx},{cy - 3} L{cx + 18},{cy - 3}" stroke="{LINE}" stroke-width="1.6" stroke-dasharray="5 4" marker-end="url(#arrow)"/>')
            elif kind == "solid":
                self.parts.append(f'<path d="M{cx},{cy - 3} L{cx + 18},{cy - 3}" stroke="{LINE}" stroke-width="1.6" marker-end="url(#arrow)"/>')
            elif kind == "hot":
                self.parts.append(f'<path d="M{cx},{cy - 3} L{cx + 18},{cy - 3}" stroke="#2f6feb" stroke-width="2" marker-end="url(#arrow-hot)"/>')
            self.parts.append(f'<text x="{cx + 26}" y="{cy}" font-size="12" fill="{MUTED}" font-family="{FONT}">{esc(text)}</text>')

    def render(self) -> str:
        defs = "".join(
            f'<marker id="{name}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" markerHeight="8" orient="auto-start-reverse">'
            f'<path d="M0,0 L10,5 L0,10 z" fill="{color}"/></marker>'
            for name, color in [("arrow", LINE), ("arrow-hot", "#2f6feb"), ("arrow-store", "#2e8b57"), ("arrow-warn", "#d08a00"), ("arrow-line", "#9ca3af")])
        body = "".join(self.parts)
        return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.width}" height="{self.height}" viewBox="0 0 {self.width} {self.height}" '
                f'font-family="{FONT}"><defs>{defs}</defs>{body}</svg>')


def esc(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def connect(d: Diagram, a: str, a_side: str, b: str, b_side: str, label: str = "", *, dashed: bool = False, color: str = LINE,
            stub: float = 10, label_at: int | None = None, label_dx: float = 0, label_dy: float = -6) -> None:
    """Connect two boxes with an orthogonal path: out of `a` by `stub`, across, then into `b`."""
    (x1, y1), (x2, y2) = d.boxes[a].anchor(a_side), d.boxes[b].anchor(b_side)
    horizontal = a_side in ("left", "right")
    if horizontal and b_side in ("left", "right"):
        sx = x1 + (stub if a_side == "right" else -stub)
        ex = x2 + (stub if b_side == "right" else -stub)
        mid = (sx + ex) / 2
        points = [(x1, y1), (sx, y1), (mid, y1), (mid, y2), (ex, y2), (x2, y2)] if abs(y1 - y2) > 1 else [(x1, y1), (x2, y2)]
        points = _dedupe(points)
    elif not horizontal and b_side not in ("left", "right"):
        sy = y1 + (stub if a_side == "bottom" else -stub)
        ey = y2 + (stub if b_side == "bottom" else -stub)
        mid = (sy + ey) / 2
        points = [(x1, y1), (x1, sy), (x1, mid), (x2, mid), (x2, ey), (x2, y2)] if abs(x1 - x2) > 1 else [(x1, y1), (x2, y2)]
        points = _dedupe(points)
    else:
        points = [(x1, y1), (x2, y2)]
    d.arrow(points, label, dashed=dashed, color=color, label_at=label_at, label_dx=label_dx, label_dy=label_dy)


def _dedupe(points: list[tuple[float, float]]) -> list[tuple[float, float]]:
    out: list[tuple[float, float]] = []
    for point in points:
        if not out or math.dist(out[-1], point) > 0.5:
            out.append(point)
    # Drop collinear middle points.
    cleaned: list[tuple[float, float]] = []
    for index, point in enumerate(out):
        if 0 < index < len(out) - 1 and _collinear(out[index - 1], point, out[index + 1]):
            continue
        cleaned.append(point)
    return cleaned


def _collinear(a: tuple[float, float], b: tuple[float, float], c: tuple[float, float]) -> bool:
    return (abs(a[0] - b[0]) < 0.5 and abs(b[0] - c[0]) < 0.5) or (abs(a[1] - b[1]) < 0.5 and abs(b[1] - c[1]) < 0.5)


def _on_boundary(point: tuple[float, float], b: Box) -> bool:
    x, y = point
    inside_x, inside_y = b.x - 1 <= x <= b.x + b.w + 1, b.y - 1 <= y <= b.y + b.h + 1
    near_x = abs(x - b.x) <= 1.5 or abs(x - (b.x + b.w)) <= 1.5
    near_y = abs(y - b.y) <= 1.5 or abs(y - (b.y + b.h)) <= 1.5
    return inside_x and inside_y and (near_x or near_y)


def validate(d: Diagram) -> list[str]:
    """Report layout problems a reader would see: arrows through unrelated boxes, overlapping boxes, text wider than its box, shapes off the canvas."""
    issues: list[str] = []
    keys = list(d.boxes)
    for index, a in enumerate(keys):
        for b in keys[index + 1:]:
            first, second = d.boxes[a], d.boxes[b]
            if first.x < second.x + second.w and second.x < first.x + first.w and first.y < second.y + second.h and second.y < first.y + first.h:
                issues.append(f"boxes overlap: {a} / {b}")
    for points, label in d.arrows:
        touching = {key for key, b in d.boxes.items() if any(_on_boundary(point, b) for point in points)}
        for index in range(len(points) - 1):
            (x1, y1), (x2, y2) = points[index], points[index + 1]
            for key, b in d.boxes.items():
                if key in touching:
                    continue
                bx1, bx2, by1, by2 = b.x + 2, b.x + b.w - 2, b.y + 2, b.y + b.h - 2
                if max(min(x1, x2), bx1) <= min(max(x1, x2), bx2) and max(min(y1, y2), by1) <= min(max(y1, y2), by2):
                    issues.append(f"arrow {label!r} passes through box {key}")
        for x, y in points:
            if not (0 <= x <= d.width and 0 <= y <= d.height):
                issues.append(f"arrow {label!r} leaves the canvas")
    for key, b in d.boxes.items():
        if text_width(b.title, b.title_size) > b.w - 12:
            issues.append(f"title too wide for box {key}: {b.title}")
        for line in b.lines:
            if text_width(line, 12) > b.w - 12:
                issues.append(f"line too wide for box {key}: {line}")
    return issues


def save(d: Diagram) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for issue in validate(d):
        print(f"  layout: {d.name}: {issue}")
    (OUT / f"{d.name}.svg").write_text(d.render(), encoding="utf-8")
    print(f"wrote docs/diagrams/{d.name}.svg ({d.width}x{d.height})")


# ---------------------------------------------------------------------------------------------
# 1. Overview: what the system is made of, and what talks to what.
# ---------------------------------------------------------------------------------------------
def overview() -> None:
    d = Diagram("010-overview", 1500, 880, "总体架构：来源、控制面、Worker 运行时与存储",
                "蓝色是写类工具调用的快路径（校验 → 一个短事务 → 返回）；虚线是提交之后在后台异步进行的工作。")
    # Row 1: sources.
    d.lane(24, 84, 1452, 118, "来源 Source：把外部消息转换成 Trigger，并通过 Channel 把回复发回原线程", tone="external")
    d.box("chat", 48, 112, 400, 72, "本地 Chat（已实现）", "面板 Chat 页 / 本地管理 API，没有轮询，提交即持久化", kind="external")
    d.box("github", 472, 112, 480, 72, "GitHub（可选）", "轮询通知、Issue、PR、CI；webhook 是可选加速项", "未配置时保持关闭，其他来源不受影响", kind="external")
    d.box("feishu", 976, 112, 476, 72, "飞书（可选）", "事件接收、历史补收、订阅线程轮询", kind="external")
    # Row 2: control plane, the write path.
    d.lane(24, 218, 1452, 138, "控制面：只做决定，不等待执行", tone="control")
    d.box("intake", 48, 250, 232, 80, "Intake 受理", "去重 → 按来源范围过滤", "→ 扇出到订阅工单或排入 Eval", kind="hot")
    d.box("engine", 304, 250, 252, 80, "Engine", "Trigger、Thread、Eval、Ticket", "同步领域规则；每个命令一个事务", kind="hot")
    d.box("effects", 580, 250, 252, 80, "Effects 队列", "副作用先持久化再执行", "提交后立即唤醒；2 秒定时兜底", "限流、退避重试、按类型与键合并")
    d.box("store", 856, 250, 272, 80, "Store（SQLite）", "领域记录、Outbox 回执、队列行、设置", "受理事务与队列行一起提交", kind="store")
    d.box("policy", 1152, 250, 300, 80, "Policy 与准入", "允许名单、接收范围、接受模式、规则", "gate 读取它；每次接受记录 Mandate", "变更送达运行中的工单，不取消它们")
    # Row 3: routing and execution.
    d.lane(24, 370, 1452, 132, "路由与派工", tone="control")
    d.box("router", 48, 402, 252, 80, "Router（主 Session）", "明确请求：一次路由决定", "推断候选：只读评估后决定；追问不经过它", kind="session")
    d.box("outbox", 324, 402, 252, 80, "Outbox", "回执按工单 + 会话保序", "确认先于结果发出", kind="store")
    d.box("executor", 734, 402, 246, 80, "DshExecutor（现有适配器）", "launch：预留容量 → 工作区 → 会话", "delivery：把工单的 Input 送达 worker", kind="hot")
    d.box("adapter", 1044, 402, 408, 80, "WorkerAdapter（设计中）", "能力协商：resume、steer、background、", "questions、cancel、transcript…", "统一事件：run.started、report、question、run.finished…", kind="design")
    # Row 4: worker runtime.
    d.lane(24, 516, 1452, 132, "Worker 运行时：执行工作；与控制面通过持久化事件通信", tone="runtime")
    d.box("workspace", 48, 548, 252, 80, "WorkspaceProvider", "默认本机目录；prepare 可创建 worktree", "创建与释放是异步效果", kind="store")
    d.box("sessionlog", 324, 548, 252, 80, "DSH Session 日志", "sessionPersistence 接缝", "默认 JSONL；可换共享后端", kind="store")
    d.box("worker", 734, 548, 246, 80, "Worker Session × N", "前台等待 5 秒即转后台；完成事件主动唤醒", "报告、提问、交接写入后立即返回", kind="session")
    d.box("subagents", 1044, 548, 180, 80, "子代理", "standard 预设", "并行调查与执行", kind="session")
    d.box("peer", 1248, 548, 204, 80, "DSH SDK 对等体（设计中）", "长驻 host，多 Session", "同一套 DSH 安装", kind="design")
    # Row 5: storage ports.
    d.lane(24, 662, 1452, 112, "存储：默认 SQLite；PostgreSQL 实现同一组端口（设计中）", tone="storage")
    d.box("ports", 48, 694, 1404, 68, "持久化端口：领域仓储与工作单元 · 队列与回执 · 配置与版本 · 读模型 · 运维", "SQLite 与 PostgreSQL 各自拥有 SQL、索引和迁移；业务不共享 SQL 方言；大文本、附件与完整轨迹只存引用", kind="design")
    # Arrows: sources into Intake.
    for key, label in (("chat", "Trigger（直接调用）"), ("github", "Trigger（轮询 / webhook）"), ("feishu", "Trigger（事件）")):
        x = d.boxes[key].x + d.boxes[key].w / 2
        d.arrow([(x, 184), (x, 207), (164, 207), (164, 250)], label if key == "chat" else "", color="#2f6feb" if key == "chat" else LINE, dashed=key != "chat", label_at=2 if key == "chat" else None)
    connect(d, "intake", "right", "engine", "left", "同一事务", color="#2f6feb")
    connect(d, "engine", "right", "effects", "left", "入队", color="#2f6feb")
    d.arrow([(430, 250), (430, 232), (992, 232), (992, 250)], "聚合、回执与队列行一起提交", color="#2f6feb", label_at=1, label_dy=-6)
    # Effects to Router and Outbox: one trunk with a branch.
    d.arrow([(600, 330), (600, 353), (174, 353), (174, 402)], "", dashed=True)
    d.arrow([(450, 353), (450, 402)], "", dashed=True)
    d.label(400, 345, "assessment（候选卡）、relay、notice → Router", size=12)
    d.label(560, 369, "reply 效果 → Outbox", size=12)
    d.arrow([(740, 330), (740, 353), (857, 353), (857, 402)], "launch / delivery", dashed=True, label_at=1)
    # Router writes back and replies.
    d.arrow([(270, 402), (270, 369), (340, 369), (340, 330)], "decide 写回 Engine", color="#2f6feb", label_at=1, label_dy=-6, label_dx=-70)
    connect(d, "router", "right", "outbox", "left", "orchestrator_reply", color="#2f6feb")
    # Replies back to the sources along the left margin.
    d.arrow([(380, 482), (380, 494), (30, 494), (30, 148), (48, 148)], "Channel.send：回复回到原线程", color="#2e8b57", dashed=True, label_at=2, label_dx=0, label_dy=-8)
    # Policy constrains routing.
    connect(d, "adapter", "left", "executor", "right", "同一契约（设计）", color="#9ca3af", dashed=True)
    d.arrow([(1302, 330), (1302, 390), (154, 390), (154, 402)], "Policy 约束 gate 与路由：允许名单、接收范围、接受模式", color="#9ca3af", dashed=True, label_at=1, label_dy=-6)
    # Execution.
    connect(d, "executor", "bottom", "worker", "top", "prompt（派工说明、Input）", color="#2f6feb")
    connect(d, "worker", "right", "subagents", "left", "并行委派", dashed=True)
    connect(d, "adapter", "bottom", "peer", "top", color="#9ca3af", dashed=True)
    connect(d, "worker", "left", "sessionlog", "right", "会话事件", color="#2e8b57", dashed=True)
    d.arrow([(760, 482), (760, 508), (362, 508), (362, 548)], "", color="#9ca3af")
    d.note(372, 532, "准备工作区（异步效果）", size=12)
    d.arrow([(980, 600), (1020, 600), (1020, 344), (1040, 344), (1040, 330)], "orchestrator_report：写入后立即返回", color="#2f6feb", label_at=2, label_dy=-8)
    d.arrow([(1000, 330), (1000, 694)], "迁移到端口（设计）", color="#9ca3af", dashed=True, label_at=0, label_dx=60, label_dy=0)
    d.legend(24, 812, [("hot", "写类工具调用快路径"), ("dashed", "提交后的后台异步工作"), ("store", "持久化状态"), ("session", "DSH 会话"), ("design", "设计中，尚未实现")])
    save(d)


# ---------------------------------------------------------------------------------------------
# 2. Sequence: one task from a Chat message to the reply.
# ---------------------------------------------------------------------------------------------
def sequence() -> None:
    d = Diagram("010-task-sequence", 1500, 1100, "一次任务的端到端路径：从 Chat 消息到回复",
                "左侧编号对应设计文档 2.2 节的九个步骤；蓝色粗线是同步返回前的短事务，虚线箭头是后台异步进行的工作。")
    actors = [("用户 / 脚本", 100), ("Chat 入口", 320), ("Intake + Store", 540), ("Passes / Effects", 760), ("Router 主 Session", 980), ("DshExecutor", 1190), ("Worker Session", 1390)]
    top = 96
    for name, cx in actors:
        d.parts.append(f'<rect x="{cx - 90}" y="{top}" width="180" height="40" rx="20" fill="#ffffff" stroke="#5b6b7f" stroke-width="1.2"/>')
        d.parts.append(f'<text x="{cx}" y="{top + 25}" font-size="13" font-weight="600" fill="{INK}" text-anchor="middle" font-family="{FONT}">{esc(name)}</text>')
        d.parts.append(f'<path d="M{cx},{top + 40} L{cx},1040" stroke="#c3cad5" stroke-width="1" stroke-dasharray="4 5"/>')
    x = {name: cx for name, cx in actors}
    y = top + 78

    def msg(a: str, b: str, text: str, *, hot: bool = False, dashed: bool = False, note: str = "", color: str = "") -> None:
        nonlocal y
        tone = color or ("#2f6feb" if hot else LINE)
        x1, x2 = x[a], x[b]
        if a == b:  # A self-message: a loop to the right of the lifeline, its text further right.
            d.arrow([(x1, y), (x1 + 44, y), (x1 + 44, y + 22), (x1 + 4, y + 22)], color=tone, dashed=dashed, width=2 if hot else 1.6)
            d.note(x1 + 58, y + 14, text, size=12, tone=tone if hot or color else MUTED, weight="600" if hot else "500")
        else:
            d.arrow([(x1, y), (x2, y)], color=tone, dashed=dashed, width=2 if hot else 1.6)
            d.label((x1 + x2) / 2, y - 7, text, tone=tone if hot or color else MUTED, weight="600" if hot else "500")
        if note:
            d.note(40, y + 40, note, size=11)
            y += 20
        y += 44

    def band(label: str, note: str = "") -> None:
        nonlocal y
        d.parts.append(f'<rect x="24" y="{y - 30}" width="1452" height="34" rx="8" fill="{LANE["control"]}"/>')
        d.parts.append(f'<text x="34" y="{y - 8}" font-size="12" font-weight="700" fill="{MUTED}" font-family="{FONT}">{esc(label)}</text>')
        if note:
            d.parts.append(f'<text x="1466" y="{y - 8}" font-size="11" fill="{MUTED}" text-anchor="end" font-family="{FONT}">{esc(note)}</text>')
        y += 24

    band("① 受理：短事务，提交后立即返回", "同步等待的只有这一次数据库事务")
    msg("用户 / 脚本", "Chat 入口", "POST chat/messages", hot=True)
    msg("Chat 入口", "Intake + Store", "receive(trigger)", hot=True, note="校验身份与文本 → 一个事务写入 Trigger、去向、Input 扇出或 Eval 排队 → 提交")
    msg("Intake + Store", "Chat 入口", "trigger_id、thread_key、ticket_id?", hot=True)
    msg("Chat 入口", "用户 / 脚本", "200 OK：不等路由、模型或 worker", hot=True)
    band("② 路由：有工单负责的消息直达 worker，其余才进入 Eval")
    msg("Intake + Store", "Passes / Effects", "提交后请求一次 pass", dashed=True)
    msg("Passes / Effects", "Intake + Store", "evaluateDue：gate 准入", dashed=True)
    msg("Passes / Effects", "Router 主 Session", "assessment 效果：候选卡", dashed=True, note="明确请求 → 一次路由；推断候选 → 只读评估后决定；多个候选一次调用；追问不经过这里")
    msg("Router 主 Session", "Intake + Store", "decide(accept)：Ticket + Assignment + 确认消息 + launch 效果", hot=True)
    band("③ 执行：容量按真实活动计量，等待与思考重叠")
    msg("Passes / Effects", "DshExecutor", "launch 效果：预留容量 → 工作区 → 会话", dashed=True)
    msg("DshExecutor", "Worker Session", "派工说明：原始请求 + 执行环境", hot=True)
    msg("Worker Session", "Worker Session", "工具执行：前台超过 5 秒转后台；继续思考、启动子代理；后台完成唤醒", dashed=True, note="turn 结束但后台工作未完 → 工单保持 working 并占用容量；ready、blocked 或提问后立即释放")
    msg("Worker Session", "Intake + Store", "orchestrator_report ready：写入后立即返回", hot=True)
    band("④ 转达与回复：按分区保序，默认安静")
    msg("Intake + Store", "Router 主 Session", "relay 效果：报告或问题（有序）", dashed=True)
    msg("Router 主 Session", "Intake + Store", "orchestrator_reply → Outbox 回执", hot=True)
    msg("Intake + Store", "用户 / 脚本", "reply 效果 → Channel.send → 同一线程可见", dashed=True, color="#2e8b57")
    d.note(24, 1074, "后续消息：同一线程上若有工单负责，直接成为该工单的 Input（delivery 效果），不再经过 Router。", size=12)
    save(d)


# ---------------------------------------------------------------------------------------------
# 3. Routing: three message paths and the rules shared by all of them.
# ---------------------------------------------------------------------------------------------
def routing() -> None:
    d = Diagram("010-routing", 1500, 780, "三条消息路径：追问直达工单，明确请求一次路由，推断候选先评估",
                "Router 的回合越短，路由越快，也越不容易成为多个工单的共同瓶颈。")
    columns = [
        ("追问：同一线程上已有工单", 48, [
            ("a1", "人的后续消息到达同一线程", "回复指定了根消息，或落在了工单订阅的线程", "external"),
            ("a2", "Intake：订阅扇出", "消息成为该工单的 Input，记录去向", "hot"),
            ("a3", "delivery 效果 → 该工单的 worker", "仍在运行的工单立即收到；等待中的工单被唤醒", "hot"),
            ("a4", "worker 自己决定", "范围内的请求处理并确认；范围外的交回；普通的讨论不回复", "session")],
         "不经过 Eval 与 Router。已结束且未被人工停止的工单按原 Mandate 恢复；人工停止的工单不再接收。"),
        ("明确请求：允许的发送者，消息发给了 agent", 532, [
            ("b1", "Intake：排入 Eval", "gate 读取 Policy：在允许名单内且被 @ 或私聊 → explicit", "hot"),
            ("b2", "assessment 效果：候选卡送到 Router", "卡片只带预览与读取指针，不带完整对话", ""),
            ("b3", "一次 orchestrator_route 决定", "accept、attach、stop 或 ignore；多个候选一次调用", "hot"),
            ("b4", "accept：Ticket + Assignment + 确认消息 + launch 效果", "同一个事务；路由不展开需求，也不写实现计划", "session")],
         "常见路径只有一次轻量的路由调用。Router 不调查代码或日志，实现由 worker 负责。"),
        ("推断候选：没有被 @，或来自名单内的机器人", 1016, [
            ("c1", "Intake：排入 Eval", "gate 判定 inferred；需要 observe 或 auto 模式，且来源观察全部消息", "hot"),
            ("c2", "只读评估", "orchestrator_eval 读取有界的线程窗口与仓库；不执行工作、不发消息", ""),
            ("c3", "orchestrator_eval_decide", "每条启用的规则都要判定；接受需要明确的意图与确定的方向", ""),
            ("c4", "auto 模式且匹配启用的规则 → 接单", "observe 模式只记录 would_accept；规则只能缩小范围，不能扩大", "session")],
         "评估是只读的。方向未定、与本项目无关或只是讨论的，安静地忽略。"),
    ]
    for title, x, chain, note in columns:
        d.lane(x, 92, 460, 500, title, tone="control" if x != 1016 else "neutral")
        y = 130
        for index, (key, head, line, kind) in enumerate(chain):
            d.box(key, x + 30, y, 400, 68, head, line, kind=kind or "component", title_size=13)
            if index:
                connect(d, chain[index - 1][0], "bottom", key, "top", color="#2f6feb" if kind == "hot" else LINE, stub=6)
            y += 112
        d.note(x + 30, y + 4, note, size=12)
    d.lane(24, 612, 1452, 150, "对三条路径都成立的规则", tone="storage")
    rules = [("批处理", "同一线程排队的 Trigger 合成一次 Eval"), ("去重", "已产生工单的 Trigger 不再派生新工单"), ("一次多决定", "多个已可判定的候选在一次路由调用中决定"),
             ("上下文有界", "卡片只带预览；全文通过读取指针按需读取"), ("角色分模型", "路由可用更小更快的模型")]
    rules_x = [48, 338, 628, 918, 1208]
    for (head, line), x in zip(rules, rules_x):
        d.box(f"rule-{x}", x, 644, 270, 86, head, line, kind="store", title_size=13)
    save(d)


# ---------------------------------------------------------------------------------------------
# 4. Execution policy: tool waits overlap with thinking; capacity follows real activity.
# ---------------------------------------------------------------------------------------------
def execution_policy() -> None:
    d = Diagram("010-execution-policy", 1500, 640, "执行策略：工具等待与模型思考重叠，容量按真实活动计量",
                "一条时间线，自左向右。worker 在长命令运行期间继续思考和启动子代理；工单在后台工作结束前一直占用容量。")
    x0, x1 = 320, 1440
    # Track labels.
    for y, label in ((150, "Worker 的回合"), (300, "后台作业与子代理"), (430, "容量占用")):
        d.parts.append(f'<text x="300" y="{y + 34}" font-size="13" font-weight="600" fill="{MUTED}" text-anchor="end" font-family="{FONT}">{esc(label)}</text>')
    d.lane(24, 120, 1452, 96, "", tone="runtime")
    d.lane(24, 270, 1452, 96, "", tone="neutral")
    d.lane(24, 400, 1452, 96, "", tone="control")
    def seg(x: float, w: float, y: float, h: float, text: str, kind: str, size: float = 12) -> None:
        fill, stroke = KIND[kind]
        d.parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="8" fill="{fill}" stroke="{stroke}" stroke-width="1.1"/>')
        d.parts.append(f'<text x="{x + w / 2}" y="{y + h / 2 + 4:.0f}" font-size="{size}" fill="{INK}" text-anchor="middle" font-family="{FONT}">{esc(text)}</text>')
    # Turn track.
    seg(x0, 110, 142, 52, "思考", "session"); seg(430, 120, 142, 52, "工具 A：前台等待 5 秒", "hot"); seg(550, 190, 142, 52, "思考，启动两个子代理", "session")
    seg(740, 160, 142, 52, "继续下一步，不等 A", "session"); seg(900, 140, 142, 52, "A 完成 → 唤醒，读取结果", "hot"); seg(1040, 120, 142, 52, "报告 ready", "hot")
    # Background track.
    seg(550, 350, 292, 52, "作业 A 在后台运行", "external"); seg(600, 170, 346, 14, "", "session"); seg(650, 200, 346, 14, "", "session")
    d.note(600, 290, "子代理 ×2（各自前台等待上限 60 秒）", size=11)
    # Capacity track.
    seg(260, 900, 422, 52, "占用 1 个容量：从 launch 预留开始，直到交接才释放", "hot", 13)
    seg(1160, 280, 422, 52, "已释放：可供下一个工单使用", "store", 13)
    # Markers.
    for x, text in ((260, "launch：预留容量"), (550, "turn 期间 A 转入后台"), (900, "后台完成事件唤醒"), (1160, "ready → 交接，立即释放")):
        d.parts.append(f'<path d="M{x},128 L{x},576" stroke="#9ca3af" stroke-width="1" stroke-dasharray="3 4"/>')
        d.note(x + 6, 116, text, size=12, tone=INK, weight="600")
    d.note(1180, 500, "turn 结束不等于工作结束：后台作业或子代理仍在运行时，工单保持 working 并继续占用容量", size=12)
    d.lane(24, 530, 1452, 92, "", tone="storage")
    facts = [("前台等待上限", "worker 与 Router 5 秒；子代理 60 秒；属于 profile"), ("完成主动唤醒", "不靠 sleep、轮询或周期查询发现完成"),
             ("人的消息优先", "可使用超出上限的 1 个容量，并且唤醒优先于新工单启动"), ("后台工作时限", "turn 结束后最多 30 分钟，到期停止并在下一次 turn 告知")]
    for index, (head, line) in enumerate(facts):
        d.box(f"fact-{index}", 48 + index * 360, 548, 340, 62, head, line, kind="store", title_size=13)
    save(d)


# ---------------------------------------------------------------------------------------------
# 5. Ticket stages.
# ---------------------------------------------------------------------------------------------
def ticket_stages() -> None:
    d = Diagram("010-ticket-stages", 1500, 680, "工单的阶段：由它在等待什么决定",
                "阶段从领域记录派生，不跟随某个会话的状态；表中靠前的行优先。")
    d.lane(24, 92, 940, 250, "working 与 idle", tone="control")
    d.lane(984, 92, 492, 440, "person：没有人的输入就无法继续", tone="external")
    d.lane(24, 362, 940, 170, "ended", tone="neutral")
    d.box("queued", 56, 150, 240, 72, "working / queued", "没有派工，或派工待启动", kind="hot")
    d.box("working", 372, 150, 240, 72, "working", "派工运行中；后台工作未完也算", kind="hot")
    d.box("idle", 688, 150, 240, 72, "idle", "上一份报告是 waiting，或派工已结束", kind="session")
    connect(d, "queued", "right", "working", "left", "启动", color="#2f6feb")
    connect(d, "working", "right", "idle", "left", "报告 waiting")
    connect(d, "idle", "top", "working", "top", "订阅线程上的新 Trigger 唤醒", color="#2f6feb", stub=16)
    person = [("delivery", "person / delivery", "Input 没有送到执行器 Session", "输入未送达"), ("answer", "person / answer", "有一个等待回答的问题", "等待回答"),
              ("review", "person / review", "最新报告是 ready", "等待评审"), ("blocked", "person / blocked、failed", "最新报告是受阻或失败，且之后没有人的消息", "受阻 · 失败")]
    # Working enters the person stages through one trunk in the gap between the two lanes.
    d.arrow([(492, 150), (492, 112), (1000, 112), (1000, 466)], "", color="#d08a00", head=False)
    d.label(746, 106, "进入人的待办", tone="#d08a00")
    for index, (key, title, line, _) in enumerate(person):
        y = 130 + index * 100
        d.box(key, 1016, y, 440, 72, title, line, kind="external", title_size=13)
        d.arrow([(1000, y + 36), (1016, y + 36)], "", color="#d08a00")
    # A person's message releases a blocked or failed Ticket back to working.
    d.arrow([(1000, 300), (650, 300), (650, 186), (612, 186)], "人的新消息解除受阻或失败", color="#2f6feb", dashed=True, label_at=0, label_dy=-6)
    d.box("ended", 56, 396, 872, 108, "ended：已结束",
          "completed（ready 且无需评审）· merged / closed（它开启的 PR 合并或关闭）· dropped（无需处理）· stopped（人要求停止）",
          "结束后保留订阅：人的新消息按原 Mandate 恢复工单，除非是人停止的", kind="store", title_size=13)
    connect(d, "working", "bottom", "ended", "top", "报告 ready 或 dropped；人停止；PR 关闭", color="#2e8b57", stub=14)
    d.arrow([(1236, 402), (1236, 420), (928, 420)], "PR 合并或关闭", color="#2e8b57", label_at=1, label_dy=-6)
    d.note(56, 560, "人的新消息让受阻或失败的工单回到 working；重试会结束当前派工并开始新的派工。", size=12)
    save(d)


# ---------------------------------------------------------------------------------------------
# 6. Chat: the data flow of the local Source.
# ---------------------------------------------------------------------------------------------
def chat() -> None:
    d = Diagram("010-chat", 1500, 760, "本地 Chat 来源：从提交到回复的数据流",
                "Chat 不维护第二套消息库：收到的消息是 Trigger，发出的消息是 Outbox 回执，线程时间线由两者合并得到。")
    d.lane(24, 92, 470, 560, "提交", tone="external")
    d.lane(514, 92, 470, 560, "与其他来源相同的路径", tone="control")
    d.lane(1004, 92, 472, 560, "回复与时间线", tone="storage")
    d.box("client", 48, 128, 422, 68, "面板 Chat 页 或 脚本", "POST /orchestrator/api/chat/messages", "只在本机回环地址可达；DSH 0.4 需要启动令牌换取的 Cookie", kind="external", title_size=13)
    d.box("submit", 48, 236, 422, 68, "submitChat → chatTrigger", "human: true · addressed: direct · actor = 声明的身份", "线程 = chat:<会话>:<根消息>；消息 ID 决定 Trigger ID", kind="hot", title_size=13)
    d.box("receive", 48, 344, 422, 68, "Engine.receive：一个事务", "写入 Trigger 与去向；提交后请求一次 pass", "重复的 message_id 只存一次；请求立即返回 trigger_id", kind="hot", title_size=13)
    d.box("records", 48, 452, 422, 76, "Store 中的记录", "trigger · thread（会话与根消息）· decision · ticket", "没有创建工单的消息也保留，并显示过滤或忽略的原因", kind="store", title_size=13)
    d.box("gate", 538, 128, 422, 68, "Policy 的允许名单", "在名单内 → 明确请求，可以接单", "不在名单 → 记为 ignore（not_a_member）", kind="component", title_size=13)
    d.box("route", 538, 236, 422, 68, "Router 一次路由 → Ticket", "同一线程的后续消息成为工单的 Input", "不经过 Router，直接送达 worker", kind="session", title_size=13)
    d.box("worker", 538, 344, 422, 68, "worker 执行并报告", "ready、blocked、提问或 dropped", "报告写入后立即返回，不等待转达", kind="session", title_size=13)
    d.box("outbox", 538, 452, 422, 76, "Outbox 回执", "channel.thread = 线程键；按工单 + 会话保序", "Chat 的 Channel.send 在本地直接标记为已发送", kind="store", title_size=13)
    d.box("timeline", 1028, 236, 424, 150, "GET chat/threads/<线程键>", "chatTimeline 合并两类记录并按时间排序：", "in：消息、发送者、过滤原因、决定 · out：回复、类型、状态", "同时返回该线程上的工单（id 与标题）", kind="store", title_size=13)
    d.box("page", 1028, 416, 424, 112, "面板 Chat 页 / chat show", "显示时间线；工单可点击进入执行页", "发送框默认回复当前线程，“新线程”开始新任务", kind="external", title_size=13)
    connect(d, "client", "bottom", "submit", "top", color="#2f6feb")
    connect(d, "submit", "bottom", "receive", "top", color="#2f6feb")
    connect(d, "receive", "bottom", "records", "top", color="#2f6feb")
    connect(d, "receive", "right", "gate", "left", "gate 准入", color="#2f6feb")
    connect(d, "gate", "bottom", "route", "top", "", color=LINE)
    connect(d, "route", "bottom", "worker", "top", "", color=LINE)
    connect(d, "worker", "bottom", "outbox", "top", "确认、答复、结果", color="#2e8b57")
    connect(d, "records", "right", "outbox", "left", "", color="#9ca3af", dashed=True)
    connect(d, "outbox", "right", "timeline", "left", "回执", color="#2e8b57")
    d.arrow([(470, 490), (490, 490), (490, 600), (1474, 600), (1474, 311), (1452, 311)], "Trigger", color="#2e8b57", dashed=True, label_at=2, label_dy=-6)
    connect(d, "timeline", "bottom", "page", "top", color="#2f6feb")
    d.note(48, 676, "首期只支持纯文本。Chat 的身份由提交方声明，只在本机可信：生产环境保持 Chat 关闭，或只允许本机操作者。", size=12)
    save(d)


# ---------------------------------------------------------------------------------------------
# 7. Readiness in two layers.
# ---------------------------------------------------------------------------------------------
def readiness() -> None:
    d = Diagram("010-readiness", 1500, 700, "来源级就绪：执行环境决定能否启动，各来源各自决定能否收发",
                "GitHub 不再是全局前提：它未配置时保持关闭，检查失败时只暂停它自己。")
    d.lane(24, 92, 1452, 190, "第一层：执行环境", tone="control")
    d.box("env", 48, 130, 380, 100, "执行环境检查", "DSH、模型路由、存储、工作区根目录", "写入门禁命令、工作目录与 git 配置", kind="hot")
    d.box("env-no", 520, 130, 380, 100, "未通过", "runtime 报告未就绪", "整个编排暂停；面板指出需要修复的项", kind="alert")
    d.box("env-yes", 992, 130, 436, 100, "通过 → 控制面启动", "Passes、Effects、Sessions 开始工作", "之后每个来源独立判断自己的状态", kind="hot")
    connect(d, "env", "right", "env-no", "left", "否", color="#c0392b")
    d.arrow([(238, 130), (238, 112), (1210, 112), (1210, 130)], "是", color="#2f6feb", label_at=1, label_dy=-6)
    d.lane(24, 300, 1452, 376, "第二层：每个来源各自判断", tone="neutral")
    steps = [("s1", "来源已启用？", "面板上的开关"), ("s2", "配置完整？", "例如 GitHub 填写了仓库或 CLI"), ("s3", "账号与凭据检查", "CLI 可用、已登录、有权限"),
             ("s4", "ready", "接收 Trigger，发送回复")]
    for index, (key, head, line) in enumerate(steps):
        x = 48 + index * 290
        d.box(key, x, 350, 250, 80, head, line, kind="hot" if key == "s4" else "component", title_size=13)
        if index:
            connect(d, steps[index - 1][0], "right", key, "left", "是", color="#2f6feb", stub=8)
    d.box("off", 48, 470, 250, 80, "off：已关闭", "不接收，也不回复", kind="soft", title_size=13)
    connect(d, "s1", "bottom", "off", "top", "否", color="#9ca3af", stub=8)
    d.box("unset", 338, 470, 250, 80, "未配置：保持关闭", "不算问题，不提示", "其他来源照常工作", kind="soft", title_size=13)
    connect(d, "s2", "bottom", "unset", "top", "否", color="#9ca3af", stub=8)
    d.box("error", 628, 470, 250, 80, "error：只暂停这个来源", "问题显示在它的卡片上", "其他来源继续收发", kind="alert", title_size=13)
    connect(d, "s3", "bottom", "error", "top", "失败", color="#c0392b", stub=8)
    d.box("examples", 918, 470, 510, 80, "两个例子", "只启用 Chat：GitHub 未配置 → GitHub 关闭、没有问题，Chat 就绪", "GitHub 的 CLI 登录失效 → GitHub 暂停并提示，Chat 继续", kind="store", title_size=13)
    d.note(48, 600, "Router 的提示词与执行环境按已启用的来源装配；worker 不依赖 GitHub 的变量存在才能开始工作。", size=12)
    save(d)


# ---------------------------------------------------------------------------------------------
# 8. Worker runtime: objects, the adapter and the two DSH modes.
# ---------------------------------------------------------------------------------------------
def worker_runtime() -> None:
    d = Diagram("010-worker-runtime", 1500, 820, "Worker 运行时：对象、适配器契约与两种 DSH 模式",
                "左半部分是已实现的领域对象与现有执行器；右半部分是设计中的适配器与 SDK 对等体。")
    d.lane(24, 92, 720, 400, "对象", tone="control")
    d.box("ticket", 48, 130, 200, 84, "Ticket", "已授权的一件工作", "拥有 Channels 与 Inputs", kind="hot")
    d.box("assignment", 272, 130, 200, 84, "Assignment", "把 Ticket 交给执行者", "pending → running → ended", kind="hot")
    d.box("binding", 496, 130, 224, 84, "WorkerBinding", "逻辑 worker：所选 profile", "外部 session ID、游标、能力快照", kind="design")
    connect(d, "ticket", "right", "assignment", "left", color="#2f6feb", stub=8)
    connect(d, "assignment", "right", "binding", "left", "关联", color="#9ca3af", dashed=True, stub=8)
    d.box("run", 496, 250, 224, 84, "Run × n", "一次实际执行：尝试号、租约", "所有者、代次、停止原因", kind="design")
    connect(d, "binding", "bottom", "run", "top", "续聊、追问、重试", color="#9ca3af", dashed=True, stub=8)
    d.box("lease", 272, 250, 200, 84, "WorkspaceLease", "工作区标识、提供方", "基线提交、租约、fencing token", kind="design")
    connect(d, "binding", "bottom", "lease", "top", "", color="#9ca3af", dashed=True, stub=8, label_dx=40)
    d.box("profile", 48, 250, 200, 84, "WorkerProfile", "适配器、provider、模型、权限", "工作区类型、执行策略", kind="design")
    d.box("rules", 48, 370, 672, 96, "不变量", "外部 session ID 不是内部主键；进程重启不等于业务重试；输入排队、重试与工单状态属于控制面；", "Adapter 只负责建立或恢复会话、提交 Turn、投递输入、取消 Run，并把运行时事件标准化", kind="store", title_size=13)
    d.lane(764, 92, 712, 400, "WorkerAdapter 与运行时", tone="runtime")
    d.box("adapter", 788, 130, 664, 110, "WorkerAdapter（设计中）", "绑定开始时探测并记录能力：resume · steer · structuredReports · questions / approvals", "cancel · transcript · workspace / artifacts · background", "统一事件：run.started · input.delivered · input.consumed · report · question", "checkpoint · run.finished · run.failed", kind="design", title_size=13)
    d.box("native", 788, 290, 320, 100, "DSH 原生模式（已实现）", "进程内 Session；工具、追问、审批、取消、历史", "默认路径：延迟最低，能力最完整", kind="session")
    d.box("peer", 1132, 290, 320, 100, "DSH SDK 对等体（设计中）", "长驻 worker host，多个 Session，JSON-RPC", "session/resume；必须加载同一 worker 预设", kind="design")
    connect(d, "adapter", "bottom", "native", "top", color="#9ca3af", dashed=True, stub=10)
    connect(d, "adapter", "bottom", "peer", "top", color="#9ca3af", dashed=True, stub=10)
    d.box("policy", 788, 420, 664, 56, "执行策略属于 profile：前台等待 5 秒转后台 · 完成唤醒 · 后台时限 30 分钟 · 子代理与 worker 并发", kind="component", title_size=12)
    d.arrow([(48, 292), (36, 292), (36, 98), (760, 98), (760, 200), (788, 200)], "选择", color="#9ca3af", dashed=True, label_at=2, label_dy=-6)
    d.lane(24, 508, 1452, 156, "事件进入控制面", tone="control")
    d.box("events", 48, 540, 680, 104, "持久化事件", "每个事件带内部 run ID、外部游标与尝试代次", "重复投递按游标幂等；过期实例的事件被拒绝", "有限重试由控制面调度，Adapter 不自行重放启动", kind="store", title_size=13)
    d.box("capacity", 756, 540, 696, 104, "容量与状态", "turn 结束但后台工作未完 → 继续占用容量并保持 working", "ready、blocked 或提问之后立即释放；人的消息可用一个额外容量", "不能后台推进的运行时归为同步类，单独计算性能预算", kind="store", title_size=13)
    d.arrow([(788, 215), (752, 215), (752, 500), (388, 500), (388, 540)], "", color="#9ca3af", dashed=True)
    d.note(48, 700, "报告与交接通过控制工具进入控制面：原生模式是 orchestrator_report；SDK 对等体是 worker profile 挂载的受控 MCP 工具，只做持久化回执并立即返回。", size=12)
    save(d)


# ---------------------------------------------------------------------------------------------
# 9. Queue and lease.
# ---------------------------------------------------------------------------------------------
def queue() -> None:
    d = Diagram("010-queue", 1500, 660, "队列与租约：副作用先持久化，再由持有租约的实例执行",
                "队列表至少包含 kind、key、partition_key、state、attempts、due_at、lease_owner、lease_expires_at、fencing_token、generation。")
    steps = [("q1", "命令事务", "聚合变更 + 幂等回执 + 队列行", "一起提交", "hot"), ("q2", "唤醒", "本进程立即 kick", "跨实例用数据库通知，定时扫描兜底", ""),
             ("q3", "领取", "短事务内 SKIP LOCKED", "写入租约所有者、到期时间、代次", "hot"), ("q4", "执行", "按心跳续租", "超过容量或暂停时延后，不计失败", ""),
             ("q5", "写回", "校验租约代次", "完成、失败或延后；过期实例不能覆盖新结果", "hot")]
    for index, (key, head, line, extra, kind) in enumerate(steps):
        x = 48 + index * 288
        d.box(key, x, 120, 256, 110, head, line, extra, kind=kind or "component", title_size=14)
        if index:
            connect(d, steps[index - 1][0], "right", key, "left", color="#2f6feb" if kind == "hot" else LINE, stub=8)
    d.lane(24, 270, 1452, 366, "四条规则", tone="storage")
    rules = [("合并", "同一 kind 与 key 的待执行行被最新内容替换并立即到期，队列位置不变", "generation 随内容更新递增；运行中的尝试不能删除或覆盖更新的内容"),
             ("分区保序", "同一工单的回复、同一会话的 relay、同一线程的 notice 各自保序", "任何一行阻塞都不能挡住其他分区；不使用全局有序队列"),
             ("延后与回收", "暂时没有容量或处理暂停时延后重试，不占执行槽，不计失败", "过期租约可以回收；租约所有者在执行中按心跳续租"),
             ("结果不明", "已开始但结果不明的工作不自动回到待执行", "进入 in_doubt，由 Adapter 核对工作区和外部会话后决定结束、重试或转人工")]
    for index, (head, line, extra) in enumerate(rules):
        x = 48 + (index % 2) * 720
        y = 306 + (index // 2) * 160
        d.box(f"rule{index}", x, y, 696, 136, head, line, extra, kind="store", title_size=14)
    save(d)


# ---------------------------------------------------------------------------------------------
# 10. Storage: ports, implementations and the three persistence planes.
# ---------------------------------------------------------------------------------------------
def storage() -> None:
    d = Diagram("010-storage", 1500, 720, "存储：五组持久化端口，两个实现，三个持久化平面",
                "业务代码只依赖端口；SQLite 与 PostgreSQL 各自拥有 SQL、索引和迁移脚本，不抽象出最低公分母的 SQL 层。")
    d.lane(24, 92, 560, 420, "持久化端口", tone="control")
    ports = [("领域仓储与工作单元", "聚合读取、版本条件或行锁、事务提交"), ("任务队列与回执", "入队、合并、领取、续租、完成、失败、取消、分区顺序"),
             ("配置与版本", "设置、提示词、KV 记录、历史快照"), ("读模型", "面板、搜索和统计；允许最终一致"), ("运维", "迁移、健康检查、导出、校验、备份恢复")]
    for index, (head, line) in enumerate(ports):
        d.box(f"port{index}", 48, 124 + index * 76, 512, 64, head, line, kind="hot" if index < 2 else "component", title_size=13)
    d.lane(604, 92, 420, 420, "实现", tone="storage")
    d.box("sqlite", 628, 140, 372, 140, "SQLite（默认）", "单机、单活进程、目录锁", "本地文件；零外部依赖", "受理事务与队列行一起提交", kind="store")
    d.box("pg", 628, 330, 372, 140, "PostgreSQL（设计中）", "行锁与版本、SKIP LOCKED 领取", "leader 租约作为跨实例互斥", "交互与后台连接池分开", kind="design")
    for index in range(5):
        y = 156 + index * 76
        d.arrow([(560, y), (596, y), (596, 210), (628, 210)], "", color="#9ca3af", dashed=True)
        d.arrow([(596, 400), (628, 400)], "", color="#9ca3af", dashed=True, head=False)
    d.lane(1048, 92, 428, 420, "三个持久化平面", tone="neutral")
    d.box("plane1", 1072, 124, 380, 118, "领域与协调", "工单、队列、回执、设置、读模型", "SQLite 或 PostgreSQL", kind="store", title_size=13)
    d.box("plane2", 1072, 262, 380, 118, "DSH Session 日志", "sessionPersistence 接缝；默认 JSONL", "需要故障接管时换成共享后端", "与领域库分开迁移", kind="store", title_size=13)
    d.box("plane3", 1072, 400, 380, 92, "工作区与产物", "本机目录、worktree 或远程 handle", "大产物放对象存储，领域记录只存引用", kind="store", title_size=13)
    d.lane(24, 532, 1452, 160, "边界", tone="external")
    d.box("bounds", 48, 564, 1404, 108, "即使 Session 日志放在共享后端，一个活 Session 也不能同时由两个实例驱动",
          "每个 Session 单一归属；恢复前先取得归属租约并核对状态。大文本、附件与完整外部轨迹不进入领域操作表。",
          "配置为 PostgreSQL 后连接失败就停止新写入和派发，不回退到本地 SQLite；SQLite → PostgreSQL 是一次独立的、可核对的迁移。", kind="alert", title_size=13)
    save(d)


# ---------------------------------------------------------------------------------------------
# 11. Deployment forms.
# ---------------------------------------------------------------------------------------------
def deployments() -> None:
    d = Diagram("010-deployments", 1500, 560, "三种部署形态：先单机，再单活外部存储，最后多实例",
                "多实例的前提是数据库协调、会话归属和工作区三者同时成立；只把数据搬到 PostgreSQL 不会自动获得横向扩展。")
    forms = [("单机 SQLite（默认）", "single", "单活进程 + 目录锁", ["领域库是本地文件", "DSH Session 日志在本机", "工作区是本机目录"], "最低依赖，保持现有体验", "store"),
             ("单活 PostgreSQL（设计中）", "active", "数据库 leader 租约 + 本机目录锁", ["外部存储、备份与时间点恢复", "备实例需要共享的 Session 日志和工作区", "主 Session 仍是单一归属"], "获得外部存储与备份能力，不因此横向扩展", "design"),
             ("多实例（设计中）", "multi", "行锁或版本 · 任务租约与 fencing · Session 单一归属 · 主 Session 粘性 · 远程工作区", ["控制面各角色可独立恢复和扩展", "worker host 独立领取任务", "实例不完全对等"], "提升吞吐与故障恢复能力", "design")]
    for index, (title, key, how, bullets, promise, kind) in enumerate(forms):
        x = 48 + index * 484
        d.lane(x - 24, 92, 468, 440, "", tone="storage" if index == 0 else "neutral")
        d.box(f"{key}-title", x, 116, 420, 84, title, *how.split(" · ", 1) if " · " in how and len(how) > 40 else [how], kind=kind, title_size=14)
        for b, text in enumerate(bullets):
            d.box(f"{key}-{b}", x, 216 + b * 76, 420, 62, text, kind="component", title_size=13)
            if b == 0:
                connect(d, f"{key}-title", "bottom", f"{key}-{b}", "top", color="#9ca3af", stub=8)
            else:
                connect(d, f"{key}-{b - 1}", "bottom", f"{key}-{b}", "top", color="#9ca3af", stub=8)
        d.box(f"{key}-promise", x, 456, 420, 68, promise, kind="store" if index == 0 else "design", title_size=13)
        if index < 2:
            d.arrow([(x + 468, 316), (x + 484, 316)], "", color="#2f6feb")
    save(d)


def main() -> None:
    overview()
    sequence()
    routing()
    execution_policy()
    ticket_stages()
    chat()
    readiness()
    worker_runtime()
    queue()
    storage()
    deployments()




if __name__ == "__main__":
    main()
