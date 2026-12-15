#!/usr/bin/env python3
"""巡查取证：一个子代理到底是「有产物 / 长考 / 死循环 / 忙循环 / 静默」哪一种。

用法：
    python3 -I agent-peek.py                     # 自动找最近 3 小时内在写的 subagents 目录
    python3 -I agent-peek.py <subagents 目录|父会话目录>
    python3 -I agent-peek.py --gate 15           # 复杂档放宽长考闸（值来自 brief 里定的档位）
    python3 -I agent-peek.py --include-finished  # 连已结束的也打出来

退出码：
    0  正常——至少查到一个 transcript 并打了判定
    2  没找到可查的 subagents 目录（用 target 点名，或确认子代理已启动）

两道闸按序判：先看它在 `cwd`（子代理工作目录）里有没有把文件落下，没有才读 message 流定性。
判定只用客观量：距上次事件、本轮连续无调用时长、thinking 重复度、**同一动作的重复次数**。
"""
import argparse
import glob
import json
import os
import re
import subprocess
import sys
import time
from collections import Counter
from datetime import datetime

WRITE_TOOLS = {"Write", "Edit", "MultiEdit", "NotebookEdit"}
HANDBACK = "SubagentHandback"
TARGET_KEYS = ("file_path", "path", "notebook_path", "command", "pattern", "query", "url", "skill", "prompt")
SKIP_DIRS = {".git", "node_modules", "target", "dist", "build", "__pycache__", ".venv", "out", ".next", ".idea"}


def parse_ts(s):
    if not isinstance(s, str):
        return None
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def blocks(row):
    m = row.get("message")
    if not isinstance(m, dict):
        return []
    c = m.get("content")
    if isinstance(c, str):
        return [{"type": "text", "text": c}]
    return c if isinstance(c, list) else []


def target_of(inp):
    """从 tool_use 入参里取「动作对象」，用来数同一个动作重复了几次。"""
    if not isinstance(inp, dict):
        return ""
    for k in TARGET_KEYS:
        v = inp.get(k)
        if isinstance(v, str) and v.strip():
            v = " ".join(v.split())
            return f"{k}: {v[:72]}"
    return ""


def collect(path):
    """返回 (events, cwd)：events=[(ts, kind, payload)] 按时间升序。

    kind: thinking / text / tool_use / write / tool_result；tool_use 与 write 的 payload 是 (工具名, 动作对象)。
    """
    events, cwd = [], None
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(row.get("cwd"), str):
                cwd = row["cwd"]
            ts = parse_ts(row.get("timestamp"))
            if ts is None:
                continue
            rtype = row.get("type")
            if rtype == "assistant":
                for b in blocks(row):
                    t = b.get("type")
                    if t in ("thinking", "reasoning"):
                        events.append((ts, "thinking", b.get("thinking") or b.get("text") or ""))
                    elif t == "text":
                        events.append((ts, "text", b.get("text") or ""))
                    elif t == "tool_use":
                        name = b.get("name") or "?"
                        kind = "write" if name in WRITE_TOOLS else "tool_use"
                        events.append((ts, kind, (name, target_of(b.get("input")))))
            elif rtype == "user":
                for b in blocks(row):
                    if b.get("type") == "tool_result":
                        events.append((ts, "tool_result", ""))
    events.sort(key=lambda e: e[0])
    return events, cwd


def file_activity(cwd, since_ts):
    """子代理工作目录里：未提交改动数 / 闸内被改的文件（产物闸的客观证据）。"""
    if not cwd or not os.path.isdir(cwd):
        return None
    try:
        out = subprocess.run(["git", "-C", cwd, "status", "--short", "--untracked-files=normal"],
                             capture_output=True, text=True, timeout=15).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    dirty, fresh = 0, []
    for ln in out.splitlines():
        body = ln[3:].strip()
        if not body:
            continue
        if " -> " in body:
            body = body.split(" -> ", 1)[1]
        dirty += 1
        root = os.path.join(cwd, body.rstrip("/"))
        for cand in ([root] if not os.path.isdir(root)
                     else [os.path.join(root, x) for x in _walk_files(root)]):
            try:
                if os.path.getmtime(cand) >= since_ts:
                    fresh.append(os.path.relpath(cand, cwd))
            except OSError:
                continue
    return dirty, sorted(set(fresh))


def _walk_files(root, cap=200):
    n = 0
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for f in filenames:
            yield os.path.join(dirpath, f)
            n += 1
            if n >= cap:
                return


def words(text):
    return re.findall(r"[a-z0-9']+", text.lower()) or re.findall(r"[一-鿿]", text)


def shingles(text, n=6):
    ws = words(text)
    if len(ws) < n:
        return {tuple(ws)} if ws else set()
    return {tuple(ws[i:i + n]) for i in range(len(ws) - n + 1)}


def repeat_ratio(thinks):
    """最近 3 段 thinking 的 6 词组里有多大比例在更早的 thinking 已出现：复读同一套论证 ≈100%，真在推进 ≈0%。"""
    if len(thinks) < 2:
        return 0.0
    recent, prior = set(), set()
    for i, (_, t) in enumerate(thinks):
        sh = shingles(t)
        (recent if i >= len(thinks) - 3 else prior).update(sh)
    if not recent or not prior:
        return 0.0
    return len(recent & prior) / len(recent)


def age_str(secs):
    if secs is None:
        return "-"
    if secs < 90:
        return f"{int(secs)}s"
    if secs < 5400:
        return f"{secs / 60:.1f}min"
    if secs < 172800:
        return f"{secs / 3600:.1f}h"
    return f"{secs / 86400:.1f}d"


def find_dirs(arg, horizon_min):
    if arg:
        arg = os.path.expanduser(arg.rstrip("/"))
        return [arg if os.path.basename(arg) == "subagents" else os.path.join(arg, "subagents")]
    hits = []
    for d in glob.glob(os.path.expanduser("~/.claude/projects/*/*/subagents")):
        files = glob.glob(os.path.join(d, "agent-*.jsonl"))
        mt = max([os.path.getmtime(d)] + [os.path.getmtime(f) for f in files])
        if time.time() - mt < horizon_min * 60:
            hits.append((mt, d))
    return [d for _, d in sorted(hits, reverse=True)]


def main():
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("target", nargs="?")
    ap.add_argument("--window", type=float, default=5.0, help="统计窗口（分钟），默认 5")
    ap.add_argument("--gate", type=float, default=5.0, help="长考闸（分钟），取 brief 里定的档位：单点 5 / 常规 10 / 复杂 15")
    ap.add_argument("--repeat", type=float, default=0.6, help="thinking 重复度阈值，默认 0.6")
    ap.add_argument("--loop", type=int, default=3, help="同一动作重复几次算忙循环，默认 3")
    ap.add_argument("--no-files", action="store_true", help="跳过在子代理 cwd 里的产物探测")
    ap.add_argument("--include-finished", action="store_true",
                    help="连已结束的 subagent 一起打，默认只看在跑的")
    ap.add_argument("--all-sessions-min", type=float, default=180.0, help="自动发现回看窗口（分钟）")
    ap.add_argument("--now", type=float, default=None, help=argparse.SUPPRESS)
    args = ap.parse_args()

    now = args.now or time.time()
    dirs = find_dirs(args.target, args.all_sessions_min)
    if not dirs:
        print(f"没有 {args.all_sessions_min:g} 分钟内在写的 subagents 目录；"
              "用 `agent-peek.py <父会话目录>` 指定，或确认子代理确实已启动",
              file=sys.stderr)
        return 2

    seen = set()
    for d in dirs:
        for meta_path in sorted(glob.glob(os.path.join(d, "agent-*.meta.json"))):
            path = meta_path[: -len(".meta.json")] + ".jsonl"
            if path in seen or not os.path.exists(path):
                continue
            seen.add(path)
            try:
                meta = json.load(open(meta_path, encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                meta = {}
            if meta.get("finished") and not args.include_finished:
                continue

            events, cwd = collect(path)
            aid = os.path.basename(path)[len("agent-"):-len(".jsonl")]
            head = (f"[{aid}] {meta.get('agentType', '?')} · {meta.get('description', '')}"
                    f" · {'已结束' if meta.get('finished') else '运行中'}")
            if not events:
                print(head + "\n  transcript 无带时间戳的事件（刚起，还没落第一行）")
                continue

            w = args.window * 60
            win = [e for e in events if now - e[0] <= w]
            thinks = [(ts, p) for ts, k, p in events if k == "thinking"]
            win_thinks = [(ts, p) for ts, k, p in win if k == "thinking"]
            calls_all = [e for e in events if e[1] in ("tool_use", "write")]
            calls_win = [e for e in win if e[1] in ("tool_use", "write")]
            writes = [e for e in events if e[1] == "write"]
            writes_win = [e for e in win if e[1] == "write"]
            silent = now - events[-1][0]
            marks = [e[0] for e in events if e[1] in ("tool_use", "write", "tool_result")]
            since_call = now - max(marks) if marks else now - events[0][0]
            tail = events[-1][1]
            rep = repeat_ratio(thinks)

            acts = Counter((p[0], p[1]) for _, k, p in calls_all if p[1] != HANDBACK and p[1])
            worst = acts.most_common(1)[0] if acts else (("-", 0), 0)
            novel = len({p[1] for _, k, p in calls_win if p[1] not in (HANDBACK, "")})
            names = Counter(p[0] for _, k, p in calls_win if p[0] != HANDBACK)

            act = None if args.no_files else file_activity(cwd, now - w)
            if act is None:
                prod = "产物：未探（非 git 目录或 --no-files）"
                fresh, dirty = [], None
            else:
                dirty, fresh = act
                prod = f"产物：{dirty} 个未提交改动 · 近 {args.window:g}min 被改 {len(fresh)} 个"
                if fresh:
                    prod += "（" + ", ".join(fresh[:4]) + ("…" if len(fresh) > 4 else "") + "）"

            if writes_win or fresh:
                verdict = "有产物 → 正常推进：抽查落盘内容对不对得上 brief，重置计时"
            elif tail == "thinking" and rep >= args.repeat:
                verdict = (f"死循环：thinking 重复度 {rep:.0%} ≥ {args.repeat:.0%}，已 {age_str(since_call)} 无动作"
                           " → 立即 TaskStop（不等满闸）；重派 brief 写进它已得出的结论")
            elif tail == "thinking" and since_call >= args.gate * 60:
                verdict = (f"长考超时：连续无动作 {age_str(since_call)} ≥ 闸 {args.gate:g}min"
                           " → 单点 / 常规档直接 TaskStop；确认属复杂档才 `--gate` 放宽后重看")
            elif tail == "thinking":
                verdict = f"长考中：连续无动作 {age_str(since_call)} < 闸 {args.gate:g}min，重复度 {rep:.0%} → 下轮再看"
            elif silent > w:
                verdict = (f"静默 {age_str(silent)} 无新行（末事件 {tail}）→ 请求挂住或停在权限弹窗："
                           "发收窄问话 + 报用户查点名该子代理的弹窗，不要直接 TaskStop")
            elif worst[1] >= args.loop:
                verdict = (f"忙循环：同一动作重复 {worst[1]} 次 —— {worst[0][0]} {worst[0][1]}"
                           f"（累计 {len(calls_all)} 次调用零写入）→ TaskStop，不必先问")
            else:
                verdict = (f"慢而非循环：窗口内 {len(calls_win)} 次调用、动作对象 {novel} 个"
                           f"（最多重复 {worst[1]} 次）→ 未到忙循环线，按首产闸计时，到闸同样停")

            print(head)
            print(f"  {prod}")
            print(f"  message：距上次事件 {age_str(silent)} · 连续无动作 {age_str(since_call)} · "
                  f"窗口内 thinking {len(win_thinks)} 块/{sum(len(p) for _, p in win_thinks)} 字 · "
                  f"调用 {len(calls_win)}（{' '.join(f'{k}×{v}' for k, v in sorted(names.items())) or '无'}）· "
                  f"累计调用 {len(calls_all)} · 累计写入 {len(writes)}")
            print(f"  重复度 {rep:.0%}（阈值 {args.repeat:.0%}） · 最多重复动作 {worst[1]} 次（阈值 {args.loop}） · 末事件 {tail}")
            print(f"  → {verdict}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
