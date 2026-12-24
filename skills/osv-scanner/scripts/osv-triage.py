#!/usr/bin/env python3
"""把 osv-scanner 的 JSON 结果压成可直接进报告的分级清单。

用法（OSV_JSON 省略时读 stdin）:
    osv-scanner scan source -f json --output-file scan.json .
    python3 -I osv-triage.py scan.json --format md
    python3 -I osv-triage.py scan.json --min-cvss 7 --format tsv

退出码:
    0  正常出表（含 0 条命中）
    1  指定了 --fail-on-severity 且有 finding 达到该分
    2  输入不是合法的 osv-scanner JSON（含 v1 的 result.json）
"""

import argparse
import json
import re
import sys
from collections import Counter

BUCKETS = ((9.0, "Critical"), (7.0, "High"), (4.0, "Medium"), (0.0, "Low"))
UNKNOWN = "Unknown"


def bucket(score):
    if score is None:
        return UNKNOWN
    for threshold, name in BUCKETS:
        if score >= threshold:
            return name
    return "Low"


def cve_ids(group):
    return sorted(a for a in group.get("aliases") or [] if a.startswith("CVE-"))


def vkey(v):
    """把版本号切成可比较的元组：数字段按数值、其余按字符串，避免 "10" < "9"。"""
    parts = re.split(r"[.\-+~]", str(v or ""))
    key = []
    for p in parts:
        key.append((0, int(p), "") if p.isdigit() else (1, 0, p.lower()))
    return tuple(key) or ((1, 0, ""),)


def is_version(value):
    """Git commit 范围（40 位十六进制）没法比版本，直接不参与修复版本推算。"""
    return bool(value) and not re.fullmatch(r"[0-9a-f]{7,40}", value)


def fix_versions(ids, current, records):
    """只取「当前版本确实落在受影响区间内」的那些修复版本，按从小到大给至多 3 个。

    不做区间过滤会给出别的分支线的修复版本（log4j-core@2.14.1 会拿到 1.9.2），
    那是把降级说成升级。只有 last_affected 没有 fixed 的线算「暂无修复版本」。
    """
    candidates, blocked = set(), False
    for vid in ids:
        for rng in records.get(vid, []):
            events = rng.get("events") or []
            introduced = None
            for event in events:
                if "introduced" in event:
                    introduced = event["introduced"]
                elif "fixed" in event:
                    fixed = event["fixed"]
                    if not is_version(fixed) or not is_version(introduced):
                        continue
                    if vkey(introduced) <= vkey(current) < vkey(fixed):
                        candidates.add(fixed)
                elif "last_affected" in event:
                    blocked = True
    ordered = sorted(candidates, key=vkey)
    if not ordered and blocked:
        return []
    return ordered[:3]


def load(path):
    try:
        raw = sys.stdin.read() if path in (None, "-") else open(path, encoding="utf-8").read()
        data = json.loads(raw)
    except (OSError, ValueError) as exc:
        sys.stderr.write(f"不是 osv-scanner 的 JSON 输出：读不到 {path}（{exc}）\n")
        raise SystemExit(2)
    if not isinstance(data, dict) or "results" not in data:
        sys.stderr.write("不是 osv-scanner 的 JSON 输出（缺 results 顶层键）——"
                         "确认用了 `-f json` + `--output-file`，且是 v2 而不是 v1 的 result.json\n")
        raise SystemExit(2)
    return data


def findings(data, only_called=False, min_cvss=None):
    out = []
    for result in data["results"]:
        source = (result.get("source") or {}).get("path") or "<未知来源>"
        records = {}
        for pkg in result.get("packages") or []:
            info = pkg.get("package") or {}
            for vuln in pkg.get("vulnerabilities") or []:
                for affected in vuln.get("affected") or []:
                    if (affected.get("package") or {}).get("name") != info.get("name"):
                        continue
                    for rng in affected.get("ranges") or []:
                        if rng.get("type") in ("ECOSYSTEM", "SEMVER", "GIT"):
                            records.setdefault(vuln.get("id"), []).append(rng)
            for group in pkg.get("groups") or []:
                analysis = [a for a in (group.get("experimental_analysis") or {}).values()]
                raw = group.get("max_severity") or ""
                score = float(raw) if raw.replace(".", "", 1).isdigit() else None
                called = any(a.get("called") for a in analysis) if analysis else None
                unimportant = all(a.get("unimportant") for a in analysis) if analysis else False
                if only_called and called is False:
                    continue
                if min_cvss is not None and (score is None or score < min_cvss):
                    continue
                out.append({
                    "source": source,
                    "ecosystem": info.get("ecosystem") or "",
                    "package": info.get("name") or "",
                    "version": info.get("version") or "",
                    "id": (group.get("ids") or [""])[0],
                    "ids": group.get("ids") or [],
                    "cve": cve_ids(group),
                    "cvss": score,
                    "bucket": bucket(score),
                    "called": called,
                    "unimportant": unimportant,
                    "fixed": fix_versions(group.get("ids") or [], info.get("version") or "", records),
                })
    out.sort(key=lambda f: (-(f["cvss"] or -1), f["package"]))
    return out


def render_md(findings, data, total):
    counts = Counter(f["bucket"] for f in total)
    pkgs = {f["package"] for f in total}
    sources = {r.get("source", {}).get("path") for r in data["results"]}
    shown = "" if len(findings) == len(total) else f"（下表只列前 {len(findings)} 条）"
    lines = [
        "# 依赖漏洞清单",
        "",
        f"- 数据源：OSV.dev（osv-scanner）｜依赖清单 {len(sources)} 份｜"
        f"受影响包 {len(pkgs)} 个｜finding {len(total)} 条{shown}",
        f"- 分级：Critical {counts.get('Critical', 0)} ｜ High {counts.get('High', 0)} ｜ "
        f"Medium {counts.get('Medium', 0)} ｜ Low {counts.get('Low', 0)} ｜ Unknown {counts.get('Unknown', 0)}",
        "",
        "| 级别 | CVSS | 包 | 当前版本 | 建议升级到 | 公告 / CVE | 来源 | 是否被调用 |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for f in findings:
        ids = " ".join(f["cve"][:2]) or f["id"]
        if f["id"] and f["id"] not in ids:
            ids = f"{f['id']} / {ids}" if f["cve"][:2] else f["id"]
        lines.append(
            f"| {f['bucket']} | {f['cvss'] if f['cvss'] is not None else '--'} | "
            f"`{f['package']}` | {f['version']} | {', '.join(f['fixed']) or '--'} | {ids} | "
            f"{f['source']} | {'未知' if f['called'] is None else ('是' if f['called'] else '否')} |")
    if not findings:
        lines.append("| -- | -- | 无命中 | | | | | |")
    return "\n".join(lines) + "\n"


def render_tsv(findings):
    rows = ["bucket\tcvss\tecosystem\tpackage\tversion\tid\tcve\tfixed\tsource\tcalled"]
    for f in findings:
        rows.append("\t".join(str(x) for x in (
            f["bucket"], f["cvss"] if f["cvss"] is not None else "", f["ecosystem"], f["package"],
            f["version"], f["id"], ";".join(f["cve"]), ",".join(f["fixed"]), f["source"],
            "" if f["called"] is None else f["called"])))
    return "\n".join(rows) + "\n"


def main():
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="例: python3 -I osv-triage.py scan.json --format md --output report.md")
    ap.add_argument("osv_json", nargs="?", default="-", help="osv-scanner -f json 的输出文件，省略读 stdin")
    ap.add_argument("--format", choices=("md", "tsv", "json"), default="md", dest="fmt",
                    help="md = 可直接贴进报告的表格（默认）；tsv = 可再加工；json = finding 数组")
    ap.add_argument("--min-cvss", type=float, default=None,
                    help="只保留 CVSS >= 该值的 finding。注意：没有 CVSS 分的会被一起丢掉")
    ap.add_argument("--only-called", action="store_true",
                    help="丢掉「跑了调用分析、且判定为未被调用」的 finding（只有 Go/Rust 有该字段，其余生态不受影响）")
    ap.add_argument("--top", type=int, default=0, help="只输出前 N 条（0 = 全部）；md 的汇总行仍按全量算")
    ap.add_argument("--output", help="写到文件而不是 stdout")
    ap.add_argument("--fail-on-severity", type=float, default=None,
                    help="有 finding 的 CVSS >= 该值时退出码 1，给 CI 当门禁")
    args = ap.parse_args()

    data = load(args.osv_json)
    rows = findings(data, only_called=args.only_called, min_cvss=args.min_cvss)
    gate = list(rows)
    if args.top:
        rows = rows[:args.top]

    if args.fmt == "md":
        text = render_md(rows, data, gate)
    elif args.fmt == "tsv":
        text = render_tsv(rows)
    else:
        text = json.dumps(rows, ensure_ascii=False, indent=1) + "\n"

    if args.output:
        with open(args.output, "w", encoding="utf-8") as fh:
            fh.write(text)
        print(f"{len(rows)} findings -> {args.output}", file=sys.stderr)
    else:
        sys.stdout.write(text)

    if args.fail_on_severity is not None and any(
            f["cvss"] is not None and f["cvss"] >= args.fail_on_severity for f in gate):
        sys.exit(1)


if __name__ == "__main__":
    main()
