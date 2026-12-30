# -*- coding: utf-8 -*-
"""把 01 里的用例规约表渲染成图片，供平台练习任务上传。

用法：python tools/render_uc_spec.py UC-02 UC-05
输出：提交图片/UC-02-用例规约.png 等
"""
import os
import re
import sys
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MD = os.path.join(ROOT, "docs", "01-需求规格说明.md")
OUT_DIR = os.path.join(ROOT, "提交图片")

F_TITLE = "C:/Windows/Fonts/msyhbd.ttc"
F_BODY = "C:/Windows/Fonts/msyh.ttc"

W = 1280
MARGIN = 44
LABEL_W = 268
PAD = 16
BODY_SIZE = 21
LINE_H = 34


def parse_uc(uc_id):
    """从 01 里取出某个用例的表格，返回 [(项目, 内容), ...]"""
    with open(MD, encoding="utf-8") as f:
        lines = f.read().splitlines()
    start = None
    for i, ln in enumerate(lines):
        if ln.startswith("### " + uc_id):
            start = i
            break
    if start is None:
        raise SystemExit("找不到 " + uc_id)
    rows = []
    for ln in lines[start + 1:]:
        if ln.startswith("### ") or ln.startswith("## "):
            break
        m = re.match(r"^\|\s*(.+?)\s*\|\s*(.+?)\s*\|\s*$", ln)
        if not m:
            continue
        k, v = m.group(1), m.group(2)
        if k == "项目" or set(k) <= set("-: "):
            continue
        rows.append((k, v))
    return rows


def _tokens(raw):
    """把文本切成不可再分的单元：连续西文/数字算一块，中文逐字，标点独立"""
    out, buf = [], ""
    for ch in raw:
        if ch.isascii() and (ch.isalnum() or ch in ".%/-_"):
            buf += ch
            continue
        if buf:
            out.append(buf)
            buf = ""
        out.append(ch)
    if buf:
        out.append(buf)
    return out


TAIL = "；。，、）】》”」！？："


def wrap(text, font, max_w, draw):
    """中英混排按字宽断行；<br> 视为强制换行；标点不置于行首，西文与数字不拆开"""
    out = []
    for raw in text.split("<br>"):
        cur = ""
        for tok in _tokens(raw):
            if draw.textlength(cur + tok, font=font) <= max_w:
                cur += tok
            elif tok in TAIL and cur:
                cur += tok          # 标点跟随上一行，避免行首标点
            else:
                out.append(cur)
                cur = tok
        out.append(cur)
    return [ln for ln in out if ln != ""] or [""]


def render(uc_id):
    rows = parse_uc(uc_id)
    name = rows[1][1]
    title = "用例规约　%s　%s" % (uc_id, name)

    f_title = ImageFont.truetype(F_TITLE, 34)
    f_head = ImageFont.truetype(F_TITLE, 22)
    f_body = ImageFont.truetype(F_BODY, BODY_SIZE)
    f_foot = ImageFont.truetype(F_BODY, 17)

    tmp = Image.new("RGB", (W, 10))
    d = ImageDraw.Draw(tmp)
    content_w = W - 2 * MARGIN - LABEL_W - 4 * PAD

    label_w = LABEL_W - 2 * PAD
    prepared = []
    for k, v in rows:
        kk = wrap(k, f_body, label_w, d)
        vv = wrap(v, f_body, content_w, d)
        h = max(len(kk), len(vv)) * LINE_H + 2 * PAD
        prepared.append((kk, vv, max(h, 56)))

    table_top = 150
    table_h = 56 + sum(p[2] for p in prepared)
    H = table_top + table_h + 110

    img = Image.new("RGB", (W, H), "white")
    draw = ImageDraw.Draw(img)

    # 标题
    draw.text((MARGIN, 44), title, font=f_title, fill="#1f4e79")
    draw.line([(MARGIN, 106), (W - MARGIN, 106)], fill="#1f4e79", width=3)

    x0 = MARGIN
    y = table_top

    # 表头
    draw.rectangle([x0, y, x0 + LABEL_W, y + 56], fill="#1f4e79")
    draw.rectangle([x0 + LABEL_W, y, W - MARGIN, y + 56], fill="#1f4e79")
    draw.text((x0 + PAD, y + 15), "项目", font=f_head, fill="white")
    draw.text((x0 + LABEL_W + PAD, y + 15), "内容", font=f_head, fill="white")
    y += 56

    for i, (k, v, h) in enumerate(prepared):
        bg = "#f5f8fc" if i % 2 == 0 else "white"
        draw.rectangle([x0, y, x0 + LABEL_W, y + h], fill="#eaf1f8")
        draw.rectangle([x0 + LABEL_W, y, W - MARGIN, y + h], fill=bg)
        ky = y + PAD
        for seg in k:
            draw.text((x0 + PAD, ky), seg, font=f_body, fill="#333333")
            ky += LINE_H
        ty = y + PAD
        for seg in v:
            draw.text((x0 + LABEL_W + PAD, ty), seg, font=f_body, fill="#1a1a1a")
            ty += LINE_H
        y += h

    # 网格
    y_end = y
    for x in (x0, x0 + LABEL_W, W - MARGIN):
        draw.line([(x, table_top), (x, y_end)], fill="#8aa4bf", width=2)
    yy = table_top
    for h in [56] + [p[2] for p in prepared]:
        draw.line([(x0, yy), (W - MARGIN, yy)], fill="#8aa4bf", width=2)
        yy += h
    draw.line([(x0, yy), (W - MARGIN, yy)], fill="#8aa4bf", width=2)

    draw.text((MARGIN, H - 62),
              "来源：《需求规格说明》1.5 用例规约　第10组　2026-12-31",
              font=f_foot, fill="#777777")

    os.makedirs(OUT_DIR, exist_ok=True)
    out = os.path.join(OUT_DIR, "%s-用例规约.png" % uc_id)
    img.save(out)
    print("saved:", out)


if __name__ == "__main__":
    ids = sys.argv[1:] or ["UC-02", "UC-05"]
    for i in ids:
        render(i)
