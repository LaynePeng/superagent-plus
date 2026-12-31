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
        fit = self.fit
        self.parts.append(f'<text x="{x + w / 2}" y="{title_y:.1f}" font-size="{fit(title, title_size, w - 14):.1f}" font-weight="600" fill="{INK}" text-anchor="middle" font-family="{FONT}">{esc(title)}</text>')
        for index, line in enumerate(lines):
            self.parts.append(f'<text x="{x + w / 2}" y="{title_y + 19 + index * 17:.1f}" font-size="{fit(line, 12, w - 14):.1f}" fill="{MUTED}" text-anchor="middle" font-family="{FONT}">{esc(line)}</text>')
        self.boxes[key] = Box(x, y, w, h, key, title, kind, list(lines), title_size)
        return self.boxes[key]

    @staticmethod
    def fit(text: str, size: float, available: float) -> float:
        """Shrink `size` so `text` fits `available` pixels, but not below 9.5; the validator reports what still does not fit."""
        width = text_width(text, size)
        return size if width <= available else max(9.5, size * available / width)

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
        if text_width(b.title, 9.5) > b.w - 14:
            issues.append(f"title too wide for box {key}: {b.title}")
        for line in b.lines:
            if text_width(line, 9.5) > b.w - 14:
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
    d = Diagram("010-overview", 1500, 880, "Architecture overview: sources, control plane, worker runtime and storage",
                "Blue is the fast path of a write-type tool call (validate, one short transaction, return); dashed lines are work that continues in the background after commit.")
    # Row 1: sources.
    d.lane(24, 84, 1452, 118, "Sources: turn external messages into Triggers and send replies back to the original Thread through a Channel", tone="external")
    d.box("chat", 48, 112, 400, 72, "Local Chat (implemented)", "Panel Chat page or local management API; no polling, a submission is persisted at once", kind="external")
    d.box("github", 472, 112, 480, 72, "GitHub (optional)", "Polls notifications, Issues, PRs and CI; a webhook pushes events as they happen", "Stays off until configured; other Sources are unaffected", kind="external")
    d.box("feishu", 976, 112, 476, 72, "Feishu (optional)", "Receives events, recovers history and polls subscribed Threads", kind="external")
    # Row 2: control plane, the write path.
    d.lane(24, 218, 1452, 138, "Control plane: it decides and never waits for execution", tone="control")
    d.box("intake", 48, 250, 232, 80, "Intake", "Deduplicate, then filter by Source scope", "then fan out to Tickets or queue for Eval", kind="hot")
    d.box("engine", 304, 250, 252, 80, "Engine", "Trigger, Thread, Eval, Ticket", "Synchronous rules; one transaction per command", kind="hot")
    d.box("effects", 580, 250, 252, 80, "Effects queue", "Side effects are persisted, then run", "Woken after commit; a 2-second timer as fallback", "Limited per kind, backoff retries, coalesced by key")
    d.box("store", 856, 250, 272, 80, "Store (SQLite)", "Domain records, Outbox receipts, queue rows, settings", "The accepting transaction commits the queue row too", kind="store")
    d.box("policy", 1152, 250, 300, 80, "Policy and admission", "Allowed senders, receiving scopes, accept mode, rules", "The gate reads it; every accept records a Mandate", "Changes reach running Tickets and never cancel them")
    # Row 3: routing and execution.
    d.lane(24, 370, 1452, 132, "Routing and dispatch", tone="control")
    d.box("router", 48, 402, 252, 80, "Router (main Session)", "Explicit: one routing call; follow-ups skip it", "Inferred: read-only assessment, then decide", kind="session")
    d.box("outbox", 324, 402, 252, 80, "Outbox", "Receipts keep order per Ticket and conversation", "An acknowledgement is sent before its result", kind="store")
    d.box("executor", 734, 402, 246, 80, "DshExecutor (the current adapter)", "launch: reserve capacity, workspace, Session", "delivery: Inputs reach the worker", kind="hot")
    d.box("adapter", 1044, 402, 408, 80, "WorkerAdapter (designed)", "Capabilities: resume, steer, background,", "questions, cancel, transcript, ...", "Uniform events: run.started, report, question, run.finished, ...", kind="design")
    # Row 4: worker runtime.
    d.lane(24, 516, 1452, 132, "Worker runtime: does the work and talks to the control plane through persisted events", tone="runtime")
    d.box("workspace", 48, 548, 252, 80, "WorkspaceProvider", "Local directory; prepare may add a worktree", "Creating and releasing are asynchronous effects", kind="store")
    d.box("sessionlog", 324, 548, 252, 80, "DSH Session log", "the sessionPersistence seam", "JSONL by default; a shared backend can replace it", kind="store")
    d.box("worker", 734, 548, 246, 96, "Worker Session x N", "Waits over 5 seconds move to the background", "completion wakes the worker", "reports and questions return once written", kind="session")
    d.box("subagents", 1044, 548, 180, 80, "Subagents", "the standard preset", "Investigate and run in parallel", kind="session")
    d.box("peer", 1248, 548, 204, 80, "DSH SDK peer (designed)", "A long-lived host with many Sessions", "The same DSH installation", kind="design")
    # Row 5: storage ports.
    d.lane(24, 662, 1452, 112, "Storage: SQLite by default; PostgreSQL implements the same ports (designed)", tone="storage")
    d.box("ports", 48, 694, 1404, 68, "Persistence ports: repositories and unit of work - queue and receipts - configuration and versions - read models - operations", "SQLite and PostgreSQL each own their SQL, indexes and migrations; business code shares no SQL dialect; large texts, attachments and full transcripts are stored as references", kind="design")
    # Arrows: sources into Intake.
    for key, label in (("chat", "Trigger (direct call)"), ("github", "Trigger (polling or webhook)"), ("feishu", "Trigger (event)")):
        x = d.boxes[key].x + d.boxes[key].w / 2
        d.arrow([(x, 184), (x, 207), (164, 207), (164, 250)], label if key == "chat" else "", color="#2f6feb" if key == "chat" else LINE, dashed=key != "chat", label_at=2 if key == "chat" else None)
    connect(d, "intake", "right", "engine", "left", "one transaction", color="#2f6feb")
    connect(d, "engine", "right", "effects", "left", "enqueue", color="#2f6feb")
    d.arrow([(430, 250), (430, 232), (992, 232), (992, 250)], "aggregates, receipts and queue rows commit together", color="#2f6feb", label_at=1, label_dy=-6)
    # Effects to Router and Outbox: one trunk with a branch.
    d.arrow([(600, 330), (600, 353), (174, 353), (174, 402)], "", dashed=True)
    d.arrow([(450, 353), (450, 402)], "", dashed=True)
    d.label(400, 345, "assessment (candidate card), relay, notice to Router", size=12)
    d.label(560, 369, "reply effect to Outbox", size=12)
    d.arrow([(740, 330), (740, 353), (857, 353), (857, 402)], "launch / delivery", dashed=True, label_at=1)
    # Router writes back and replies.
    d.arrow([(270, 402), (270, 369), (340, 369), (340, 330)], "decide writes back to Engine", color="#2f6feb", label_at=1, label_dy=-6, label_dx=-70)
    connect(d, "router", "right", "outbox", "left", "orchestrator_reply", color="#2f6feb")
    # Replies back to the sources along the left margin.
    d.arrow([(380, 482), (380, 494), (30, 494), (30, 148), (48, 148)], "Channel.send: the reply returns to the original Thread", color="#2e8b57", dashed=True, label_at=2, label_dx=0, label_dy=-8)
    # Policy constrains routing.
    connect(d, "adapter", "left", "executor", "right", "one contract (designed)", color="#9ca3af", dashed=True)
    d.arrow([(1302, 330), (1302, 390), (154, 390), (154, 402)], "Policy constrains the gate and routing: allowed senders, scopes, accept mode", color="#9ca3af", dashed=True, label_at=1, label_dy=-6)
    # Execution.
    connect(d, "executor", "bottom", "worker", "top", "prompt (assignment text, Inputs)", color="#2f6feb")
    connect(d, "worker", "right", "subagents", "left", "parallel delegation", dashed=True)
    connect(d, "adapter", "bottom", "peer", "top", color="#9ca3af", dashed=True)
    connect(d, "worker", "left", "sessionlog", "right", "Session events", color="#2e8b57", dashed=True)
    d.arrow([(760, 482), (760, 508), (362, 508), (362, 548)], "", color="#9ca3af")
    d.note(372, 532, "prepare the workspace (asynchronous effect)", size=12)
    d.arrow([(980, 600), (1020, 600), (1020, 344), (1040, 344), (1040, 330)], "orchestrator_report: returns as soon as written", color="#2f6feb", label_at=2, label_dy=-8)
    d.arrow([(1000, 330), (1000, 694)], "move onto the ports (designed)", color="#9ca3af", dashed=True, label_at=0, label_dx=60, label_dy=0)
    d.legend(24, 812, [("hot", "fast path of a write-type tool call"), ("dashed", "background work after commit"), ("store", "persisted state"), ("session", "DSH Session"), ("design", "designed, not built yet")])
    save(d)


# ---------------------------------------------------------------------------------------------
# 2. Sequence: one task from a Chat message to the reply.
# ---------------------------------------------------------------------------------------------
def sequence() -> None:
    d = Diagram("010-task-sequence", 1500, 1100, "One task end to end: from a Chat message to the reply",
                "The numbered bands follow section 2.2 of the design; thick blue arrows are the short transactions before a synchronous return, dashed arrows are background work.")
    actors = [("User or script", 100), ("Chat entry", 320), ("Intake + Store", 540), ("Passes / Effects", 760), ("Router (main Session)", 980), ("DshExecutor", 1190), ("Worker Session", 1390)]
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

    band("1. Accept: one short transaction, returned as soon as it commits", "the only synchronous wait is this one database transaction")
    msg("User or script", "Chat entry", "POST chat/messages", hot=True)
    msg("Chat entry", "Intake + Store", "receive(trigger)", hot=True, note="Validate the sender and text, then one transaction writes the Trigger, its disposition, the fan-out Inputs or the Eval queue, and commits")
    msg("Intake + Store", "Chat entry", "trigger_id, thread_key, ticket_id?", hot=True)
    msg("Chat entry", "User or script", "200 OK: no waiting for routing, the model or the worker", hot=True)
    band("2. Route: a message a Ticket owns goes straight to its worker; only the rest enters Eval")
    msg("Intake + Store", "Passes / Effects", "one pass requested after commit", dashed=True)
    msg("Passes / Effects", "Intake + Store", "evaluateDue: gate admission", dashed=True)
    msg("Passes / Effects", "Router (main Session)", "assessment effect: candidate card", dashed=True, note="An explicit request takes one routing call; an inferred candidate is decided after a read-only assessment; several candidates share one call; follow-ups skip this")
    msg("Router (main Session)", "Intake + Store", "decide(accept): Ticket, Assignment, acknowledgement and launch effect", hot=True)
    band("3. Execute: capacity follows real activity; waiting overlaps with thinking")
    msg("Passes / Effects", "DshExecutor", "launch effect: reserve capacity, prepare the workspace, open the Session", dashed=True)
    msg("DshExecutor", "Worker Session", "assignment text: the original request and the execution environment", hot=True)
    msg("Worker Session", "Worker Session", "Tools run: a foreground wait over 5 seconds moves to the background; the worker keeps thinking and starts subagents; completion wakes it", dashed=True, note="A turn that ends while background work runs keeps the Ticket working and holding capacity; ready, blocked or a question releases it at once")
    msg("Worker Session", "Intake + Store", "orchestrator_report ready: returns as soon as written", hot=True)
    band("4. Relay and reply: order per partition, quiet by default")
    msg("Intake + Store", "Router (main Session)", "relay effect: a report or question, in order", dashed=True)
    msg("Router (main Session)", "Intake + Store", "orchestrator_reply to an Outbox receipt", hot=True)
    msg("Intake + Store", "User or script", "reply effect, Channel.send, visible in the same Thread", dashed=True, color="#2e8b57")
    d.note(24, 1074, "A later message on a Thread that a Ticket owns becomes that Ticket's Input directly (the delivery effect) and never reaches the Router.", size=12)
    save(d)


# ---------------------------------------------------------------------------------------------
# 3. Routing: three message paths and the rules shared by all of them.
# ---------------------------------------------------------------------------------------------
def routing() -> None:
    d = Diagram("010-routing", 1500, 780, "Three message paths: a follow-up goes to its Ticket, an explicit request takes one routing call, an inferred candidate is assessed first",
                "The shorter the Router's turns, the faster routing is and the less it becomes the shared bottleneck of many Tickets.")
    columns = [
        ("Follow-up: the Thread already has a Ticket", 48, [
            ("a1", "A person's later message reaches the Thread", "It replies to the root message or lands on a Thread the Ticket follows", "external"),
            ("a2", "Intake: subscription fan-out", "The message becomes an Input of that Ticket", "hot"),
            ("a3", "delivery effect to the Ticket's worker", "A running Ticket receives it at once; an idle one is woken", "hot"),
            ("a4", "The worker decides", "Handles an in-scope request, hands back the rest, leaves discussion alone", "session")],
         "No Eval and no Router. An ended Ticket that a person did not stop resumes under its Mandate; one a person stopped receives nothing."),
        ("Explicit request: an allowed sender addresses the agent", 532, [
            ("b1", "Intake: queued for Eval", "The gate reads the Policy: an allowed sender who addresses the agent is explicit", "hot"),
            ("b2", "assessment effect: a candidate card to the Router", "The card carries previews and read pointers, never the whole conversation", ""),
            ("b3", "One orchestrator_route call decides", "accept, attach, stop or ignore; several candidates in one call", "hot"),
            ("b4", "accept: Ticket, Assignment, acknowledgement, launch effect", "One transaction; routing adds no requirements and no implementation plan", "session")],
         "The common path is one light routing call. The Router inspects no code or logs; implementation belongs to the worker."),
        ("Inferred candidate: not addressed, or from a listed bot", 1016, [
            ("c1", "Intake: queued for Eval", "Judged inferred by the gate; needs observe or auto mode and an observing Source", "hot"),
            ("c2", "Read-only assessment", "reads a bounded window of Thread and repository; no work, no messages", ""),
            ("c3", "orchestrator_eval_decide", "Every enabled rule is judged; acceptance needs a clear intent and a settled direction", ""),
            ("c4", "auto mode and a matched enabled rule: accepted", "observe mode only records would_accept; rules narrow the scope and never widen it", "session")],
         "The assessment is read-only. An unsettled direction, another project or mere discussion is ignored quietly."),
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
    d.lane(24, 612, 1452, 150, "Rules that hold on every path", tone="storage")
    rules = [("Batching", "The Triggers queued on one Thread form one Eval"), ("Deduplication", "A Trigger that already made a Ticket makes no second one"), ("Many decisions, one call", "Several settled candidates are decided in one routing call"),
             ("Bounded context", "Cards carry previews; full text is read on demand"), ("A model per role", "Routing may use a smaller, faster model")]
    rules_x = [48, 338, 628, 918, 1208]
    for (head, line), x in zip(rules, rules_x):
        d.box(f"rule-{x}", x, 644, 270, 86, head, line, kind="store", title_size=13)
    save(d)


# ---------------------------------------------------------------------------------------------
# 4. Execution policy: tool waits overlap with thinking; capacity follows real activity.
# ---------------------------------------------------------------------------------------------
def execution_policy() -> None:
    d = Diagram("010-execution-policy", 1500, 640, "Execution policy: tool waits overlap with model thinking, and capacity follows real activity",
                "One timeline, left to right. The worker keeps thinking and starts subagents while a long command runs; the Ticket holds capacity until its background work ends.")
    x0, x1 = 320, 1440
    # Track labels.
    for y, label in ((150, "Worker turn"), (300, "Background jobs and subagents"), (430, "Capacity")):
        d.parts.append(f'<text x="300" y="{y + 34}" font-size="13" font-weight="600" fill="{MUTED}" text-anchor="end" font-family="{FONT}">{esc(label)}</text>')
    d.lane(24, 120, 1452, 96, "", tone="runtime")
    d.lane(24, 270, 1452, 96, "", tone="neutral")
    d.lane(24, 400, 1452, 96, "", tone="control")
    def seg(x: float, w: float, y: float, h: float, text: str, kind: str, size: float = 12) -> None:
        fill, stroke = KIND[kind]
        d.parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="8" fill="{fill}" stroke="{stroke}" stroke-width="1.1"/>')
        d.parts.append(f'<text x="{x + w / 2}" y="{y + h / 2 + 4:.0f}" font-size="{size}" fill="{INK}" text-anchor="middle" font-family="{FONT}">{esc(text)}</text>')
    # Turn track.
    seg(x0, 110, 142, 52, "think", "session"); seg(430, 120, 142, 52, "tool A: 5 s in the foreground", "hot"); seg(550, 190, 142, 52, "think, start two subagents", "session")
    seg(740, 160, 142, 52, "next step, not waiting for A", "session"); seg(900, 140, 142, 52, "A done: woken, reads the result", "hot"); seg(1040, 120, 142, 52, "report ready", "hot")
    # Background track.
    seg(550, 350, 292, 52, "job A runs in the background", "external"); seg(600, 170, 346, 14, "", "session"); seg(650, 200, 346, 14, "", "session")
    d.note(600, 290, "two subagents, each with a 60-second foreground limit", size=11)
    # Capacity track.
    seg(260, 900, 422, 52, "holds one unit of capacity: reserved at launch, released only at hand-off", "hot", 13)
    seg(1160, 280, 422, 52, "released: free for the next Ticket", "store", 13)
    # Markers.
    for x, text in ((260, "launch: capacity reserved"), (550, "A moves to the background mid-turn"), (900, "completion wakes the worker"), (1160, "ready: hand-off, released at once")):
        d.parts.append(f'<path d="M{x},128 L{x},576" stroke="#9ca3af" stroke-width="1" stroke-dasharray="3 4"/>')
        d.note(x + 6, 116, text, size=12, tone=INK, weight="600")
    d.note(1180, 500, "A turn that ends is not work that ended: while a job or subagent still runs, the Ticket stays working and keeps its capacity", size=12)
    d.lane(24, 530, 1452, 92, "", tone="storage")
    facts = [("Foreground wait limit", "5 s for the worker and Router, 60 s for subagents; a profile setting"), ("Woken by completion", "No sleep, polling or periodic query to notice completion"),
             ("A person's message first", "May use one unit beyond the limit; its wake-up precedes new launches"), ("Background work limit", "At most 30 minutes after the turn; then stopped and reported next turn")]
    for index, (head, line) in enumerate(facts):
        d.box(f"fact-{index}", 48 + index * 360, 548, 340, 62, head, line, kind="store", title_size=13)
    save(d)


# ---------------------------------------------------------------------------------------------
# 5. Ticket stages.
# ---------------------------------------------------------------------------------------------
def ticket_stages() -> None:
    d = Diagram("010-ticket-stages", 1500, 680, "Ticket stages: decided by what the Ticket waits for",
                "A stage derives from domain records, not from a Session's status; the earlier rows of the table win.")
    d.lane(24, 92, 940, 250, "working and idle", tone="control")
    d.lane(984, 92, 492, 440, "person: it cannot continue without a person", tone="external")
    d.lane(24, 362, 940, 170, "ended", tone="neutral")
    d.box("queued", 56, 150, 240, 72, "working / queued", "no Assignment, or one pending launch", kind="hot")
    d.box("working", 372, 150, 240, 72, "working", "an Assignment runs; background work counts too", kind="hot")
    d.box("idle", 688, 150, 240, 72, "idle", "latest report waiting, or Assignment ended", kind="session")
    connect(d, "queued", "right", "working", "left", "launch", color="#2f6feb")
    connect(d, "working", "right", "idle", "left", "reports waiting")
    connect(d, "idle", "top", "working", "top", "a Trigger on a subscribed Thread wakes it", color="#2f6feb", stub=16)
    person = [("delivery", "person / delivery", "an Input did not reach the Executor Session", ""), ("answer", "person / answer", "a question is waiting for an answer", ""),
              ("review", "person / review", "the latest report is ready", ""), ("blocked", "person / blocked, failed", "the latest report is blocked or failed, with no person's message since", "")]
    # Working enters the person stages through one trunk in the gap between the two lanes.
    d.arrow([(492, 150), (492, 112), (1000, 112), (1000, 466)], "", color="#d08a00", head=False)
    d.label(746, 106, "a person's attention is needed", tone="#d08a00")
    for index, (key, title, line, _) in enumerate(person):
        y = 130 + index * 100
        d.box(key, 1016, y, 440, 72, title, line, kind="external", title_size=13)
        d.arrow([(1000, y + 36), (1016, y + 36)], "", color="#d08a00")
    # A person's message releases a blocked or failed Ticket back to working.
    d.arrow([(1000, 300), (650, 300), (650, 186), (612, 186)], "a person's message releases blocked or failed", color="#2f6feb", dashed=True, label_at=0, label_dy=-6)
    d.box("ended", 56, 396, 872, 108, "ended",
          "completed (ready, nothing to review) - merged or closed (its pull request) - dropped (nothing to do) - stopped (a person asked)",
          "Subscriptions survive the end: a person's message resumes the Ticket under its Mandate unless a person stopped it", kind="store", title_size=13)
    connect(d, "working", "bottom", "ended", "top", "ready or dropped; a person stops it; the pull request closes", color="#2e8b57", stub=14)
    d.arrow([(1236, 402), (1236, 420), (928, 420)], "the pull request merges or closes", color="#2e8b57", label_at=1, label_dy=-6)
    d.note(56, 560, "A person's message returns a blocked or failed Ticket to working; a retry ends the current Assignment and starts a new one.", size=12)
    save(d)


# ---------------------------------------------------------------------------------------------
# 6. Chat: the data flow of the local Source.
# ---------------------------------------------------------------------------------------------
def chat() -> None:
    d = Diagram("010-chat", 1500, 760, "The local Chat Source: data flow from submission to reply",
                "Chat keeps no second message store: a received message is a Trigger, a sent message is an Outbox receipt, and the Thread timeline merges the two.")
    d.lane(24, 92, 470, 560, "submission", tone="external")
    d.lane(514, 92, 470, 560, "the same path as every other Source", tone="control")
    d.lane(1004, 92, 472, 560, "replies and the timeline", tone="storage")
    d.box("client", 48, 128, 422, 68, "The panel's Chat page or a script", "POST /orchestrator/api/chat/messages", "Loopback only; DSH 0.4 needs the launch-token Cookie", kind="external", title_size=13)
    d.box("submit", 48, 236, 422, 68, "submitChat → chatTrigger", "human: true, addressed: direct, actor: the declared identity", "Thread = chat:<conversation>:<root message>; the message id decides the Trigger id", kind="hot", title_size=13)
    d.box("receive", 48, 344, 422, 68, "Engine.receive: one transaction", "writes the Trigger and its disposition, then requests one pass", "a repeated message_id is stored once; the request returns trigger_id at once", kind="hot", title_size=13)
    d.box("records", 48, 452, 422, 76, "Records in the Store", "trigger, thread (conversation and root message), decision, ticket", "a message that made no Ticket is kept too, with its filter or ignore reason", kind="store", title_size=13)
    d.box("gate", 538, 128, 422, 68, "The Policy's allowed list", "on the list: an explicit request that may be accepted", "not on the list: recorded as ignored (not_a_member)", kind="component", title_size=13)
    d.box("route", 538, 236, 422, 68, "One routing call by the Router: a Ticket", "a later message on the Thread becomes an Input of the Ticket", "it skips the Router and goes straight to the worker", kind="session", title_size=13)
    d.box("worker", 538, 344, 422, 68, "The worker works and reports", "ready, blocked, a question or dropped", "the report returns once written, without waiting to be relayed", kind="session", title_size=13)
    d.box("outbox", 538, 452, 422, 76, "Outbox receipts", "channel.thread is the Thread key; order per Ticket and conversation", "Chat's Channel.send marks the receipt sent locally", kind="store", title_size=13)
    d.box("timeline", 1028, 236, 424, 150, "GET chat/threads/<thread key>", "chatTimeline merges both kinds of record in time order:", "in: message, sender, filter reason, decision - out: reply, kind, status", "it also returns the Tickets of the Thread (id and title)", kind="store", title_size=13)
    d.box("page", 1028, 416, 424, 112, "The panel's Chat page or chat show", "shows the timeline; a Ticket opens its execution page", "the form replies to the current Thread; New Thread starts a new task", kind="external", title_size=13)
    connect(d, "client", "bottom", "submit", "top", color="#2f6feb")
    connect(d, "submit", "bottom", "receive", "top", color="#2f6feb")
    connect(d, "receive", "bottom", "records", "top", color="#2f6feb")
    connect(d, "receive", "right", "gate", "left", "gate admission", color="#2f6feb")
    connect(d, "gate", "bottom", "route", "top", "", color=LINE)
    connect(d, "route", "bottom", "worker", "top", "", color=LINE)
    connect(d, "worker", "bottom", "outbox", "top", "acknowledgement, answer, result", color="#2e8b57")
    connect(d, "records", "right", "outbox", "left", "", color="#9ca3af", dashed=True)
    connect(d, "outbox", "right", "timeline", "left", "receipts", color="#2e8b57")
    d.arrow([(470, 490), (490, 490), (490, 600), (1474, 600), (1474, 311), (1452, 311)], "Trigger", color="#2e8b57", dashed=True, label_at=2, label_dy=-6)
    connect(d, "timeline", "bottom", "page", "top", color="#2f6feb")
    d.note(48, 676, "Plain text only at first. A Chat identity is declared by the sender and trusted only locally: in production keep Chat off or allow local operators only.", size=12)
    save(d)


# ---------------------------------------------------------------------------------------------
# 7. Readiness in two layers.
# ---------------------------------------------------------------------------------------------
def readiness() -> None:
    d = Diagram("010-readiness", 1500, 700, "Readiness in two layers: the execution environment decides whether the control plane starts; each Source decides whether it receives and replies",
                "GitHub is no longer a global prerequisite: unconfigured, it stays off; when its check fails, only it pauses.")
    d.lane(24, 92, 1452, 190, "Layer 1: the execution environment", tone="control")
    d.box("env", 48, 130, 380, 100, "Execution environment check", "DSH, the model route, storage, the workspace root", "writes the command shims, working directory and git configuration", kind="hot")
    d.box("env-no", 520, 130, 380, 100, "not passed", "the runtime reports that it is not ready", "the whole orchestration pauses; the panel names what to fix", kind="alert")
    d.box("env-yes", 992, 130, 436, 100, "passed: the control plane starts", "Passes, Effects and Sessions begin work", "each Source then judges its own state", kind="hot")
    connect(d, "env", "right", "env-no", "left", "no", color="#c0392b")
    d.arrow([(238, 130), (238, 112), (1210, 112), (1210, 130)], "yes", color="#2f6feb", label_at=1, label_dy=-6)
    d.lane(24, 300, 1452, 376, "Layer 2: each Source judges for itself", tone="neutral")
    steps = [("s1", "Is the Source enabled?", "the switch on the panel"), ("s2", "Is it configured?", "for GitHub: a repository or a CLI is set"), ("s3", "Account and credential check", "the CLI works, is signed in and has access"),
             ("s4", "ready", "receives Triggers and sends replies")]
    for index, (key, head, line) in enumerate(steps):
        x = 48 + index * 290
        d.box(key, x, 350, 250, 80, head, line, kind="hot" if key == "s4" else "component", title_size=13)
        if index:
            connect(d, steps[index - 1][0], "right", key, "left", "yes", color="#2f6feb", stub=8)
    d.box("off", 48, 470, 250, 80, "off", "receives nothing and replies to nothing", kind="soft", title_size=13)
    connect(d, "s1", "bottom", "off", "top", "no", color="#9ca3af", stub=8)
    d.box("unset", 338, 470, 250, 80, "unconfigured: stays off", "not a problem, nothing is reported", "other Sources work as usual", kind="soft", title_size=13)
    connect(d, "s2", "bottom", "unset", "top", "no", color="#9ca3af", stub=8)
    d.box("error", 628, 470, 250, 80, "error: only this Source pauses", "the problem shows on its card", "other Sources keep receiving and replying", kind="alert", title_size=13)
    connect(d, "s3", "bottom", "error", "top", "fails", color="#c0392b", stub=8)
    d.box("examples", 918, 470, 510, 80, "Two examples", "Chat only: GitHub unconfigured, so GitHub is off with no problem and Chat is ready", "the GitHub CLI loses its login: GitHub pauses with a problem, Chat continues", kind="store", title_size=13)
    d.note(48, 600, "The Router's prompt and the execution environment are assembled from the enabled Sources; a worker needs no GitHub variable to start work.", size=12)
    save(d)


# ---------------------------------------------------------------------------------------------
# 8. Worker runtime: objects, the adapter and the two DSH modes.
# ---------------------------------------------------------------------------------------------
def worker_runtime() -> None:
    d = Diagram("010-worker-runtime", 1500, 820, "Worker runtime: objects, the adapter contract and the two DSH modes",
                "On the left, the domain objects and the current executor, both implemented; on the right, the designed adapter and SDK peer.")
    d.lane(24, 92, 720, 400, "objects", tone="control")
    d.box("ticket", 48, 130, 200, 84, "Ticket", "one unit of authorized work", "owns its Channels and Inputs", kind="hot")
    d.box("assignment", 272, 130, 200, 84, "Assignment", "binds the Ticket to an executor", "pending, running, ended", kind="hot")
    d.box("binding", 496, 130, 224, 84, "WorkerBinding", "the logical worker: its chosen profile", "external session id, cursor, capabilities", kind="design")
    connect(d, "ticket", "right", "assignment", "left", color="#2f6feb", stub=8)
    connect(d, "assignment", "right", "binding", "left", "binds", color="#9ca3af", dashed=True, stub=8)
    d.box("run", 496, 250, 224, 84, "Run × n", "one execution: attempt, lease owner", "generation, stop reason", kind="design")
    connect(d, "binding", "bottom", "run", "top", "continue, follow up, retry", color="#9ca3af", dashed=True, stub=8)
    d.box("lease", 272, 250, 200, 84, "WorkspaceLease", "workspace identity and provider", "base commit, lease, fencing token", kind="design")
    connect(d, "binding", "bottom", "lease", "top", "", color="#9ca3af", dashed=True, stub=8, label_dx=40)
    d.box("profile", 48, 250, 200, 84, "WorkerProfile", "adapter, provider, model, permissions", "workspace type, execution policy", kind="design")
    d.box("rules", 48, 370, 672, 108, "Invariants", "an external session id is never a primary key; a process restart is not a business retry;", "input queues, retries and Ticket state belong to the control plane;", "an Adapter only opens or resumes a session, submits a Turn, delivers inputs, cancels a Run and normalizes events", kind="store", title_size=13)
    d.lane(764, 92, 712, 400, "WorkerAdapter and runtimes", tone="runtime")
    d.box("adapter", 788, 130, 664, 110, "WorkerAdapter (designed)", "capabilities probed and recorded when a binding starts: resume, steer, structuredReports, questions / approvals", "cancel · transcript · workspace / artifacts · background", "uniform events: run.started, input.delivered, input.consumed, report, question", "checkpoint, run.finished, run.failed", kind="design", title_size=13)
    d.box("native", 788, 290, 320, 100, "DSH native mode (implemented)", "in-process Session: tools, questions, approvals, cancel, history", "the default path: lowest latency, fullest capabilities", kind="session")
    d.box("peer", 1132, 290, 320, 100, "DSH SDK peer (designed)", "a long-lived worker host with many Sessions over JSON-RPC", "session/resume; it must load the same worker preset", kind="design")
    connect(d, "adapter", "bottom", "native", "top", color="#9ca3af", dashed=True, stub=10)
    connect(d, "adapter", "bottom", "peer", "top", color="#9ca3af", dashed=True, stub=10)
    d.box("policy", 788, 420, 664, 56, "The execution policy belongs to the profile", "5-second foreground wait, wake on completion, 30-minute background limit, subagent and worker concurrency", kind="component", title_size=12)
    d.arrow([(48, 292), (36, 292), (36, 98), (760, 98), (760, 200), (788, 200)], "selects", color="#9ca3af", dashed=True, label_at=2, label_dy=-6)
    d.lane(24, 508, 1452, 156, "Events enter the control plane", tone="control")
    d.box("events", 48, 540, 680, 104, "Persisted events", "each event carries the internal run id, the external cursor and the attempt generation", "a repeated delivery is idempotent by cursor; an event from a stale instance is rejected", "bounded retries are scheduled by the control plane; an Adapter never replays a start itself", kind="store", title_size=13)
    d.box("capacity", 756, 540, 696, 104, "Capacity and state", "a turn that ends while background work runs keeps the capacity and the working state", "released at once after ready, blocked or a question; a person's message may use one extra unit", "a runtime that cannot move work to the background is synchronous and gets its own performance budget", kind="store", title_size=13)
    d.arrow([(788, 215), (752, 215), (752, 500), (388, 500), (388, 540)], "", color="#9ca3af", dashed=True)
    d.note(48, 700, "Reports and handbacks enter the control plane through control tools: orchestrator_report in native mode; in the SDK peer, a controlled MCP tool mounted by the worker profile that only persists the receipt and returns at once.", size=12)
    save(d)


# ---------------------------------------------------------------------------------------------
# 9. Queue and lease.
# ---------------------------------------------------------------------------------------------
def queue() -> None:
    d = Diagram("010-queue", 1500, 660, "Queue and lease: a side effect is persisted first, then run by the instance that holds its lease",
                "A queue row holds at least kind, key, partition_key, state, attempts, due_at, lease_owner, lease_expires_at, fencing_token and generation.")
    steps = [("q1", "Command transaction", "aggregate changes, idempotent receipts, queue rows", "committed together", "hot"), ("q2", "Wake-up", "an immediate kick in this process", "then a database notice or a timed scan", ""),
             ("q3", "Claim", "SKIP LOCKED inside a short transaction", "records the lease owner, expiry and generation", "hot"), ("q4", "Run", "the lease is renewed by heartbeat", "deferred, not failed, when paused or out of capacity", ""),
             ("q5", "Write back", "the lease generation is checked", "a stale instance overwrites nothing", "hot")]
    for index, (key, head, line, extra, kind) in enumerate(steps):
        x = 48 + index * 288
        d.box(key, x, 120, 256, 110, head, line, extra, kind=kind or "component", title_size=14)
        if index:
            connect(d, steps[index - 1][0], "right", key, "left", color="#2f6feb" if kind == "hot" else LINE, stub=8)
    d.lane(24, 270, 1452, 366, "Four rules", tone="storage")
    rules = [("Coalescing", "a waiting row of the same kind and key is replaced by the newest payload and becomes due at once, keeping its place", "generation grows with each replacement; a running attempt cannot delete or overwrite newer content"),
             ("Order per partition", "replies of one Ticket, relays of one conversation and notices of one Thread each keep their order", "a blocked row never holds back another partition; there is no globally ordered queue"),
             ("Deferral and recovery", "without capacity, or while paused, a row is deferred: it holds no slot and counts as no failure", "an expired lease can be reclaimed; its owner renews it by heartbeat while running"),
             ("In doubt", "work that started but whose result is unknown does not return to the queue by itself", "it becomes in_doubt, and the Adapter checks the workspace and the external session before it ends, retries or hands over")]
    for index, (head, line, extra) in enumerate(rules):
        x = 48 + (index % 2) * 720
        y = 306 + (index // 2) * 160
        d.box(f"rule{index}", x, y, 696, 136, head, line, extra, kind="store", title_size=14)
    save(d)


# ---------------------------------------------------------------------------------------------
# 10. Storage: ports, implementations and the three persistence planes.
# ---------------------------------------------------------------------------------------------
def storage() -> None:
    d = Diagram("010-storage", 1500, 720, "Storage: five persistence ports, two implementations, three persistence planes",
                "Business code depends on ports only; SQLite and PostgreSQL each own their SQL, indexes and migrations, with no lowest-common-denominator SQL layer.")
    d.lane(24, 92, 560, 420, "persistence ports", tone="control")
    ports = [("Repositories and unit of work", "aggregate reads, version checks or row locks, commits"), ("Queue and receipts", "enqueue, coalesce, claim, renew, complete, fail, cancel, partition order"),
             ("Configuration and versions", "settings, prompts, KV records, history snapshots"), ("Read models", "panel, search and statistics; eventually consistent"), ("Operations", "migrations, health checks, export, verification, backup and restore")]
    for index, (head, line) in enumerate(ports):
        d.box(f"port{index}", 48, 124 + index * 76, 512, 64, head, line, kind="hot" if index < 2 else "component", title_size=13)
    d.lane(604, 92, 420, 420, "implementations", tone="storage")
    d.box("sqlite", 628, 140, 372, 140, "SQLite (default)", "one machine, one active process, a directory lock", "a local file with no external dependency", "The accepting transaction commits the queue row too", kind="store")
    d.box("pg", 628, 330, 372, 140, "PostgreSQL (designed)", "row locks and versions, SKIP LOCKED claims", "a leader lease as the cross-instance lock", "separate connection pools for interactive and background work", kind="design")
    for index in range(5):
        y = 156 + index * 76
        d.arrow([(560, y), (596, y), (596, 210), (628, 210)], "", color="#9ca3af", dashed=True)
        d.arrow([(596, 400), (628, 400)], "", color="#9ca3af", dashed=True, head=False)
    d.lane(1048, 92, 428, 420, "three persistence planes", tone="neutral")
    d.box("plane1", 1072, 124, 380, 118, "Domain and coordination", "Tickets, queue, receipts, settings, read models", "SQLite or PostgreSQL", kind="store", title_size=13)
    d.box("plane2", 1072, 262, 380, 118, "DSH Session log", "the sessionPersistence seam; JSONL by default", "a shared backend when failover is needed", "migrated separately from the domain store", kind="store", title_size=13)
    d.box("plane3", 1072, 400, 380, 92, "Workspace and artifacts", "a local directory, a worktree or a remote handle", "large artifacts go to object storage; domain records keep references", kind="store", title_size=13)
    d.lane(24, 532, 1452, 160, "boundaries", tone="external")
    d.box("bounds", 48, 564, 1404, 108, "Even with a shared Session log, one live Session is never driven by two instances at once",
          "each Session has one owner, and a resume takes its lease and checks its state first. Large texts, attachments and full external transcripts stay out of the domain tables.",
          "configured with PostgreSQL, a failed connection stops new writes and dispatch and never falls back to local SQLite; moving from SQLite to PostgreSQL is a separate, verifiable migration.", kind="alert", title_size=13)
    save(d)


# ---------------------------------------------------------------------------------------------
# 11. Deployment forms.
# ---------------------------------------------------------------------------------------------
def deployments() -> None:
    d = Diagram("010-deployments", 1500, 560, "Three deployment forms: one machine first, then one active instance on external storage, then many instances",
                "Many instances need database coordination, Session ownership and workspaces to hold at once; moving data to PostgreSQL alone brings no horizontal scale.")
    forms = [("One machine with SQLite (default)", "single", "one active process and a directory lock", ["the domain store is a local file", "the DSH Session log stays on the machine", "the workspace is a local directory"], "fewest dependencies; the experience stays as it is", "store"),
             ("One active instance on PostgreSQL (designed)", "active", "a leader lease in the database and a local directory lock", ["external storage, backups and point-in-time recovery", "a standby needs a shared Session log and workspace", "the main Session still has one owner"], "external storage and backups, but no horizontal scale by itself", "design"),
             ("Many instances (designed)", "multi", ["row locks or versions, task leases with fencing", "one owner per Session, a sticky main Session", "remote workspaces"], ["each control-plane role recovers and scales on its own", "worker hosts claim tasks independently", "instances are not interchangeable"], "more throughput and better failure recovery", "design")]
    for index, (title, key, how, bullets, promise, kind) in enumerate(forms):
        x = 48 + index * 484
        d.lane(x - 24, 92, 468, 440, "", tone="storage" if index == 0 else "neutral")
        d.box(f"{key}-title", x, 116, 420, 84, title, *(how if isinstance(how, list) else [how]), kind=kind, title_size=14)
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
