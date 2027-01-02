# -*- coding: utf-8 -*-
"""Markdown -> DOCX 试转（md -> HTML -> Word 另存 docx）。
用途：提前验证报告转档链路的坑（表格、图片、中文引号、代码块）。
"""
import os, sys, io, re
import markdown

CSS = """
body { font-family: "宋体", SimSun, serif; font-size: 12pt; line-height: 1.6; }
h1 { font-family: "黑体", SimHei, sans-serif; font-size: 18pt; }
h2 { font-family: "黑体", SimHei, sans-serif; font-size: 15pt; }
h3 { font-family: "黑体", SimHei, sans-serif; font-size: 13.5pt; }
h4 { font-family: "黑体", SimHei, sans-serif; font-size: 12pt; }
table { border-collapse: collapse; width: 100%; font-size: 10.5pt; }
th, td { border: 1px solid #000000; padding: 4px 6px; vertical-align: top; }
th { background: #eeeeee; font-weight: bold; }
code { font-family: "Consolas", monospace; font-size: 10.5pt; background: #f5f5f5; }
pre { background: #f5f5f5; padding: 6px; font-family: "Consolas", monospace; font-size: 10pt; }
blockquote { color: #444444; border-left: 3px solid #999999; margin-left: 0; padding-left: 10px; }
img { max-width: 100%; }
"""


CELL_RE = re.compile(r"<t[dh][^>]*>(.*?)</t[dh]>", re.S)
ROW_RE = re.compile(r"<tr[^>]*>(.*?)</tr>", re.S)
TAG_RE = re.compile(r"<[^>]+>")


def add_colgroups(html):
    """给每张表补 <colgroup> 显式列宽。
    Word 从 HTML 导入表格时，没有列宽的列会被按内容压到极窄（中文短列变成逐字竖排），
    这里按各列最长文字估权重，写成百分比列宽，导入后列宽就稳定了。"""
    def repl(m):
        table_html = m.group(0)
        rows = ROW_RE.findall(table_html)
        if not rows:
            return table_html
        ncol = max(len(CELL_RE.findall(r)) for r in rows)
        if ncol < 2:
            return table_html
        weights = []
        for ci in range(ncol):
            best = 0
            for r in rows:
                cells = CELL_RE.findall(r)
                if ci < len(cells):
                    txt = TAG_RE.sub("", cells[ci]).strip()
                    best = max(best, len(txt))
            weights.append(max(best, 4) ** 0.5)   # 开根号压极端值
        total = sum(weights)
        pcts = [max(6.0, round(w / total * 100, 1)) for w in weights]
        scale = 100.0 / sum(pcts)
        pcts = [round(p * scale, 1) for p in pcts]
        colgroup = "<colgroup>" + "".join('<col style="width:%s%%">' % p for p in pcts) + "</colgroup>"
        return table_html.replace("<table>", '<table style="table-layout:fixed;width:100%;">' + colgroup, 1)

    return re.sub(r"<table>.*?</table>", repl, html, flags=re.S)


def md_to_html(src_path):
    raw = io.open(src_path, encoding="utf-8").read()
    html = markdown.markdown(raw, extensions=["tables", "fenced_code", "sane_lists", "nl2br"])
    # 列宽统一交给 Word COM 端按磅值设置（见 fix_table_widths），这里不再塞 colgroup
    return ("<!DOCTYPE html><html><head><meta charset=\"utf-8\">"
            "<style>%s</style></head><body>%s</body></html>" % (CSS, html))


def fix_table_widths(doc):
    """HTML 导入的表格列宽由内容决定：中文短列被压成逐字竖排，
    有的表还会整体缩成半页宽。这里按正文可用宽度 + 各列文字长度重算绝对列宽（磅）。"""
    p = doc.PageSetup
    text_w = p.PageWidth - p.LeftMargin - p.RightMargin
    for ti in range(1, doc.Tables.Count + 1):
        tbl = doc.Tables(ti)
        ncol = tbl.Columns.Count
        if ncol < 2:
            continue
        weights = []
        for ci in range(1, ncol + 1):
            best = 0
            for r in range(1, min(tbl.Rows.Count, 30) + 1):
                try:
                    txt = tbl.Cell(r, ci).Range.Text.replace("\r\x07", "").strip()
                    best = max(best, len(txt))
                except Exception:
                    pass
            weights.append(max(best, 4) ** 0.5)   # 开根号压极端值
        total = sum(weights)
        # 下限 10%：中文短列（如“用例编号”）需约 42 磅才不折行，7% 会被压成逐字换行
        widths = [max(text_w * 0.10, text_w * w / total) for w in weights]
        scale = text_w / sum(widths)
        widths = [w * scale for w in widths]
        tbl.AllowAutoFit = False
        tbl.PreferredWidthType = 3   # wdPreferredWidthPoints
        tbl.PreferredWidth = text_w
        for ci, w in enumerate(widths, start=1):
            try:
                tbl.Columns(ci).Width = w
            except Exception as e:
                print("  列宽设置跳过（表%d 第%d列）：%s" % (ti, ci, e))


def fit_images(doc):
    """HTML 导入的图片保持原始像素尺寸，常会超出正文宽度被裁掉，这里等比缩到版心内。"""
    p = doc.PageSetup
    text_w = p.PageWidth - p.LeftMargin - p.RightMargin
    for i in range(1, doc.InlineShapes.Count + 1):
        s = doc.InlineShapes(i)
        if s.Width > text_w:
            ratio = text_w / s.Width
            s.Height = s.Height * ratio
            s.Width = text_w


def convert(src_md, out_docx, work_dir):
    os.makedirs(work_dir, exist_ok=True)
    html = md_to_html(src_md)
    base = os.path.splitext(os.path.basename(src_md))[0]
    # HTML 必须放在 md 同目录，img 的相对路径才对得上
    html_path = os.path.join(os.path.dirname(os.path.abspath(src_md)), "_tmp_%s.html" % base)
    io.open(html_path, "w", encoding="utf-8").write(html)
    import win32com.client as win32
    word = win32.Dispatch("Word.Application")
    word.Visible = False
    word.DisplayAlerts = 0
    try:
        doc = word.Documents.Open(html_path, ConfirmConversions=False)
        try:
            fix_table_widths(doc)
        except Exception as e:
            print("  表格列宽处理失败：", e)
        try:
            fit_images(doc)
        except Exception as e:
            print("  图片缩放处理失败：", e)
        try:   # 不可见模式下 Application.ActiveWindow 常取不到，退回文档自身的窗口
            doc.ActiveWindow.View.Type = 3    # 3 = wdPrintView，页数统计才准
        except Exception:
            pass
        doc.Repaginate()
        try:
            pages = doc.ComputeStatistics(2)  # wdStatisticPages
        except Exception:
            pages = -1
        words = doc.ComputeStatistics(0)
        doc.SaveAs2(os.path.abspath(out_docx), FileFormat=16)  # 16 = docx
        doc.Close(False)
    finally:
        word.Quit()
    os.remove(html_path)
    return pages, words


if __name__ == "__main__":
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    out_dir = os.path.join(root, "转档试跑")
    os.makedirs(out_dir, exist_ok=True)
    targets = [
        os.path.join(root, "docs", "01-需求规格说明.md"),
        os.path.join(root, "docs", "02-软件设计说明.md"),
        os.path.join(root, "docs", "附录A-需求追溯矩阵.md"),
    ]
    for t in targets:
        name = os.path.splitext(os.path.basename(t))[0]
        out = os.path.join(out_dir, name + ".docx")
        try:
            pages, words = convert(t, out, out_dir)
            print("OK  %-22s 页数=%s 字数=%s -> %s" % (name, pages, words, out))
        except Exception as e:
            print("FAIL %-22s %s" % (name, e))
