#!/usr/bin/env python3
# /// script
# requires-python = ">=3.9"
# dependencies = ["pillow>=10,<14"]
# ///
"""用 Pillow 量设计稿 / 截图的尺寸与纵向分段，把像素换算成 CSS 逻辑像素。

视觉稿经常是 **2x / 3x 导出**（`@2x`、蓝湖切图、Retina 截图），直接拿像素当逻辑尺寸
会把首屏可见条数算成实际的两到三倍，所以先定倍率再量。移动端稿的 `750×1624 px`
与 `375×812 pt/dp` 是同一张稿子的两种写法，逻辑宽取 375 那一套。

    uv run scripts/measure.py 列表页.png
    uv run scripts/measure.py 列表页.png --logical-width 1920
    uv run scripts/measure.py 列表页.png --column 400 --tol 8      # 沿 x=400 量纵向分段

输出：stdout 一段 JSON（尺寸 / 倍率 / 逻辑尺寸 / 视口判定 / 候选分段），诊断走 stderr。
候选分段是按颜色变化切的，**不等于 UI 语义**（分不清「顶栏」和「一张卡片的底色块」），
只当读图线索用，落进规格前要对着图确认。

退出码：
    0  正常
    2  没装 Pillow（按提示改用目测 + 登记待确认，不要瞎猜倍率）
    3  文件不存在 / 不是可读图片
    4  推不出倍率，需要显式给 --logical-width
"""

import argparse
import json
import sys

# 常见「像素宽 → 逻辑宽」候选，用于在没人告知倍率时反推
CANDIDATES = [
    (3840, 1920, 2), (1920, 1920, 1), (2880, 1440, 2), (1440, 1440, 1),
    (750, 375, 2), (375, 375, 1), (1125, 375, 3), (828, 414, 2), (1170, 390, 3),
    (1242, 414, 3), (1440, 720, 2), (2560, 1280, 2), (2732, 1366, 2),
]
# 逻辑宽 → (整屏高, 默认内容可视高)。用于判这张图截的是可视区还是整屏 / 长截图
# PC 的可视高已扣过浏览器 chrome 与任务栏；移动端的 812 是画板整屏高，含平台条，不能再当可视高
PC_VIEWPORTS = {1920: (1080, 940), 1440: (900, 780)}
MOBILE_VIEWPORTS = {375: 812, 390: 844, 414: 896}


def open_image(path):
    try:
        from PIL import Image
    except ImportError:
        sys.stderr.write(
            "缺 Pillow，测不了。\n"
            "  跑法：uv run scripts/measure.py <图>   （脚本头部带 PEP 723 内联依赖，会自动装）\n"
            "  或：  python3 -m pip install pillow\n"
            "装不上就退回目测：按图上的相对比例判首屏露几条，并**登记待确认**，"
            "不许猜倍率（2x 稿当 1x 量，条数会翻倍）。\n")
        raise SystemExit(2)
    try:
        img = Image.open(path)
        img.load()
        return img.convert("RGB") if img.mode not in ("RGB", "L") else img
    except Exception as exc:  # noqa: BLE001 - 报错原文要交给调用方看
        sys.stderr.write(f"读不到图片：{path}（{type(exc).__name__}: {exc}）\n"
                         "确认路径存在、是 png/jpg/webp 这类真图片；"
                         "蓝湖 / Figma 分享链接要先下载成文件再传。\n")
        raise SystemExit(3)


def detect_scale(px_w, logical_width=None):
    """返回 (scale, logical_w, how)."""
    if logical_width:
        return px_w / logical_width, logical_width, "--logical-width 指定"
    for px, logical, scale in CANDIDATES:
        if px_w == px:
            return float(scale), logical, f"按常见规格匹配（{px}px = {logical} × {scale}）"
    for px, logical, scale in CANDIDATES:
        if abs(px_w - px) / px < 0.03:
            return float(scale), logical, f"近似匹配 {px}px（实际 {px_w}px）"
    return None, None, "推不出倍率"


def segments(img, x, tol):
    """沿 x 列自上而下切纵向色块，返回候选分段（像素区间 + 逻辑高度）。"""
    w, h = img.size
    if not 0 <= x < w:
        sys.stderr.write(f"--column {x} 超出图片宽度 {w}，取值范围 0..{w - 1}\n")
        raise SystemExit(3)
    px = img.load()
    runs, start, prev = [], 0, px[x, 0]
    for y in range(1, h):
        cur = px[x, y]
        if any(abs(cur[i] - prev[i]) > tol for i in range(3)):
            runs.append((start, y - 1))
            start, prev = y, cur
        else:
            prev = cur
    runs.append((start, h - 1))
    # 丢掉 1~2px 的抗锯齿噪声，并把相邻同色段并回去
    runs = [(a, b) for a, b in runs if b - a >= 2]
    return runs


def main():
    ap = argparse.ArgumentParser(
        description=__doc__.split("\n\n")[0],
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__[__doc__.index("    uv run"):])
    ap.add_argument("image", help="要量的图（png / jpg / webp）")
    ap.add_argument("--logical-width", type=int,
                    help="已知的逻辑宽度 / pt / dp（PC 1920、1440；移动端 375、390、414）；给了就以它算倍率")
    ap.add_argument("--scale", type=float, help="直接指定倍率（2 / 3），覆盖自动判定")
    ap.add_argument("--column", type=int, help="沿这条竖线量纵向分段（取内容区里不被遮挡的一列，如列表左侧 400）")
    ap.add_argument("--tol", type=int, default=6, help="分段的颜色差阈值，默认 6；稿子背景渐变就调大到 12~20")
    args = ap.parse_args()

    img = open_image(args.image)
    px_w, px_h = img.size

    if args.scale:
        scale, logical_w, how = args.scale, round(px_w / args.scale), "--scale 指定"
        if scale <= 0:
            sys.stderr.write("--scale 要大于 0\n")
            raise SystemExit(4)
    else:
        scale, logical_w, how = detect_scale(px_w, args.logical_width)
    if not scale:
        sys.stderr.write(
            f"宽度 {px_w}px 对不上任何常见规格，推不出倍率。\n"
            "给我其中一个：--logical-width 1920（PC）/ --logical-width 375（移动端）"
            "，或直接 --scale 2（@2x）、--scale 3（@3x）。\n"
            "查倍率的办法：看导出文件名里的 @2x/@3x、蓝湖标注面板的「倍图」，"
            "或对照同一页的多张图宽度。\n")
        raise SystemExit(4)

    logical_h = round(px_h / scale)
    out = {
        "file": args.image,
        "pixels": {"w": px_w, "h": px_h},
        "scale": scale,
        "scale_how": how,
        "logical": {"w": logical_w, "h": logical_h},
        "viewport": None,
    }
    if logical_w in PC_VIEWPORTS:
        screen_h, vp = PC_VIEWPORTS[logical_w]
        delta = logical_h - vp
        out["viewport"] = {
            "kind": "pc",
            "screen": f"{logical_w}x{screen_h}",
            "default_visible_height": vp,
            "logical_height_of_image": logical_h,
            "reading": ("≈ 可视区截图（差 " + f"{delta:+d}px" + "）" if abs(delta) <= 40 else
                        (f"含整屏外壳（比可视 {vp} 多 {delta}px：状态栏 / 浏览器 chrome / 任务栏）"
                         if delta > 0 else f"比默认可视 {vp} 还矮 {abs(delta)}px，可能已扣掉 chrome，按图上的算")),
        }
    elif logical_w in MOBILE_VIEWPORTS:
        screen_h = MOBILE_VIEWPORTS[logical_w]
        delta = logical_h - screen_h
        if abs(delta) <= 24:
            reading = (f"= {logical_w}×{screen_h} 整屏画板（差 {delta:+d}px）。整屏高不是可视高："
                       "状态栏 / 导航栏 / tabBar / 底部安全区都画在这套尺寸里，算首屏要扣掉才是内容可视区")
        elif delta > 0:
            reading = (f"比 {logical_w}×{screen_h} 整屏高 {delta}px → 滚动长截图或多屏拼接，"
                       "首屏只按可视区算，图上下半截属于滚动态")
        else:
            reading = (f"比 {logical_w}×{screen_h} 矮 {abs(delta)}px → 局部截图，或已扣掉平台条，"
                       "按图上实际露出的算")
        out["viewport"] = {"kind": "mobile", "screen": f"{logical_w}x{screen_h}",
                           "logical_height_of_image": logical_h, "reading": reading}

    if args.column is not None:
        raw = segments(img, args.column, args.tol)
        out["column_segments"] = {
            "x": args.column,
            "count": len(raw),
            "note": "按颜色变化切的候选段，不等于 UI 区块；落规格前对着图确认每一段是什么",
            "items": [{"from_px": a, "to_px": b,
                       "logical_h": round((b - a + 1) / scale)} for a, b in raw],
        }
        thin = [s["logical_h"] for s in out["column_segments"]["items"] if s["logical_h"] < 3]
        if len(raw) > 60 or len(thin) > len(raw) * 0.5:
            sys.stderr.write(f"切出 {len(raw)} 段，噪声偏多：--column 换一列（避开文字与图标），"
                             "或把 --tol 调大（当前 " + str(args.tol) + "）。\n")
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
