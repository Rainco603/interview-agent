# -*- coding: utf-8 -*-
"""把 docs/项目说明文档.md 渲染为带格式、表格与嵌图的 Word 文档。

仅依赖 python-docx（已在 venv 中）。支持本项目 Markdown 用到的子集：
# / ## / ### / #### 标题、GitHub 管道表格、![alt](path) 图片、``` 代码块、
> 引用、- 与 1. 列表、`行内代码`、\\[ 公式块、<center>图注</center>、
以及 @@PAGEBREAK@@ 分页标记。

运行： .\\venv\\Scripts\\python.exe build_docx.py
"""
import re
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

BASE = Path(__file__).resolve().parent
MD_PATH = BASE / "docs" / "项目说明文档.md"
OUT_PATH = BASE / "docs" / "项目说明文档.docx"

# 论文模板采用黑白学术配色
C_H1 = (0x00, 0x00, 0x00)
C_H2 = (0x00, 0x00, 0x00)
C_H3 = (0x00, 0x00, 0x00)
C_H4 = (0x00, 0x00, 0x00)
C_CODE = (0x00, 0x00, 0x00)
C_GRAY = (0x59, 0x59, 0x59)
HEADER_FILL = "FFFFFF"
CODE_FILL = "F5F5F5"
HEADER_TEXT = "南华大学计算机学院毕业设计"


# ---------------- 基础工具 ----------------
def set_run_font(run, ascii_font="Times New Roman", ea_font="宋体",
                 size=12, bold=False, italic=False, color=None):
    run.font.name = ascii_font
    run.font.size = Pt(size)
    run.bold = bold
    run.italic = italic
    if color is not None:
        run.font.color.rgb = RGBColor(*color)
    rPr = run._element.get_or_add_rPr()
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts")
        rPr.append(rFonts)
    rFonts.set(qn("w:ascii"), ascii_font)
    rFonts.set(qn("w:hAnsi"), ascii_font)
    rFonts.set(qn("w:eastAsia"), ea_font)


def add_inline(paragraph, text, size=12, ea="宋体", ascii_f="Times New Roman",
               bold=False, italic=False, color=None):
    """解析 `行内代码` 并统一保持常规字重；文档不渲染 Markdown 加粗。"""
    for part in re.split(r"(\*\*.+?\*\*|`[^`]+`)", text):
        if not part:
            continue
        if part.startswith("**") and part.endswith("**"):
            add_inline(paragraph, part[2:-2], size, ea, ascii_f,
                       bold=False, italic=italic, color=color)
        elif part.startswith("`") and part.endswith("`"):
            r = paragraph.add_run(part[1:-1])
            set_run_font(r, "Consolas", "宋体", size, bold=bold,
                         italic=italic, color=C_CODE)
        else:
            r = paragraph.add_run(part)
            set_run_font(r, ascii_f, ea, size, bold=bold, italic=italic, color=color)


def shade_paragraph(paragraph, fill):
    pPr = paragraph._p.get_or_add_pPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    pPr.append(shd)


def shade_cell(cell, fill):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    tcPr.append(shd)


def set_outline_level(paragraph, level):
    pPr = paragraph._p.get_or_add_pPr()
    ol = OxmlElement("w:outlineLvl")
    ol.set(qn("w:val"), str(level))
    pPr.append(ol)


def set_table_full_width(table):
    tblPr = table._tbl.tblPr
    tblW = tblPr.find(qn("w:tblW"))
    if tblW is None:
        tblW = OxmlElement("w:tblW")
        tblPr.append(tblW)
    tblW.set(qn("w:type"), "pct")
    tblW.set(qn("w:w"), "5000")  # 100%


def add_field(paragraph, instruction, placeholder="", size=10.5, color=None):
    """在段落中插入可更新 Word 域。"""
    run = paragraph.add_run()
    set_run_font(run, size=size, color=color)
    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = f" {instruction} "
    separate = OxmlElement("w:fldChar")
    separate.set(qn("w:fldCharType"), "separate")
    text = OxmlElement("w:t")
    text.text = placeholder
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    for node in (begin, instr, separate, text, end):
        run._r.append(node)
    return run


def add_header_footer(section):
    """按参考模板设置页眉和“第 X 页，共 Y 页”页脚。"""
    hp = section.header.paragraphs[0]
    hp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    hp.paragraph_format.space_before = Pt(0)
    hp.paragraph_format.space_after = Pt(0)
    hr = hp.add_run(HEADER_TEXT)
    set_run_font(hr, size=9, color=(0x00, 0x00, 0x00))

    fp = section.footer.paragraphs[0]
    fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    fp.paragraph_format.space_before = Pt(0)
    fp.paragraph_format.space_after = Pt(0)
    for text, field in (("第 ", "PAGE"), (" 页，共 ", "NUMPAGES"), (" 页", None)):
        if text:
            r = fp.add_run(text)
            set_run_font(r, size=10.5, color=(0x00, 0x00, 0x00))
        if field:
            add_field(fp, field, "1", size=10.5, color=(0x00, 0x00, 0x00))


def set_cell_border(cell, **kwargs):
    tc_pr = cell._tc.get_or_add_tcPr()
    borders = tc_pr.first_child_found_in("w:tcBorders")
    if borders is None:
        borders = OxmlElement("w:tcBorders")
        tc_pr.append(borders)
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        if edge in kwargs:
            tag = f"w:{edge}"
            element = borders.find(qn(tag))
            if element is None:
                element = OxmlElement(tag)
                borders.append(element)
            for key in ("val", "sz", "space", "color"):
                if key in kwargs[edge]:
                    element.set(qn(f"w:{key}"), str(kwargs[edge][key]))


def set_table_three_line(table):
    """参考模板表格采用三线表，无竖线。"""
    tbl_pr = table._tbl.tblPr
    borders = tbl_pr.first_child_found_in("w:tblBorders")
    if borders is None:
        borders = OxmlElement("w:tblBorders")
        tbl_pr.append(borders)
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        element = borders.find(qn(f"w:{edge}"))
        if element is None:
            element = OxmlElement(f"w:{edge}")
            borders.append(element)
        if edge in ("top", "bottom"):
            element.set(qn("w:val"), "single")
            element.set(qn("w:sz"), "10" if edge == "top" else "8")
            element.set(qn("w:space"), "0")
            element.set(qn("w:color"), "000000")
        else:
            element.set(qn("w:val"), "nil")
    for cell in table.rows[0].cells:
        set_cell_border(cell, bottom={"val": "single", "sz": "6", "space": "0", "color": "000000"})


def set_update_fields(doc):
    settings = doc.settings.element
    node = settings.find(qn("w:updateFields"))
    if node is None:
        node = OxmlElement("w:updateFields")
        settings.append(node)
    node.set(qn("w:val"), "true")


def force_all_text_black(doc):
    """清除模板蓝色主题色与全部加粗，并保持目录超链接为普通黑色文字。"""
    for style in doc.styles:
        element = style.element
        for color in element.iter(qn("w:color")):
            for attr in ("themeColor", "themeTint", "themeShade", "themeFill"):
                color.attrib.pop(qn(f"w:{attr}"), None)
            color.set(qn("w:val"), "000000")
        for tag in ("w:b", "w:bCs"):
            for bold_node in element.iter(qn(tag)):
                bold_node.set(qn("w:val"), "0")
        try:
            style.font.color.rgb = RGBColor(0, 0, 0)
            style.font.bold = False
        except Exception:
            pass
        name = (style.name or "").lower()
        if "hyperlink" in name or "超链接" in name or name.startswith("toc"):
            try:
                style.font.underline = False
            except Exception:
                pass


def clear_heading_numbering(doc):
    """移除 Word 默认模板附加到标题样式的自动编号，避免与手写章节号重复。"""
    for name in ("Heading 1", "Heading 2", "Heading 3"):
        style = doc.styles[name]
        p_pr = style.element.find(qn("w:pPr"))
        if p_pr is not None:
            num_pr = p_pr.find(qn("w:numPr"))
            if num_pr is not None:
                p_pr.remove(num_pr)


def join_soft(a, b):
    """合并被硬换行拆开的同一列表项/段落：中文直接拼接，ASCII 词间补空格。"""
    if not a:
        return b
    if not b:
        return a
    if re.search(r"[A-Za-z0-9]$", a) and re.match(r"^[A-Za-z0-9]", b):
        return a + " " + b
    return a + b


def clean_math(s):
    repl = {
        "\\times": "×", "\\leq": "≤", "\\geq": "≥", "\\neq": "≠",
        "\\_": "_", "\\ ": " ", "\\alpha": "α", "\\beta": "β",
        "\\sum": "Σ", "\\rightarrow": "→", "\\cdot": "·", "\\quad": "  ",
    }
    for k, v in repl.items():
        s = s.replace(k, v)
    return s.strip()


# ---------------- 各类块渲染 ----------------
def render_heading(doc, text, level):
    is_subtitle = level == 3 and text.strip().startswith("——")
    if is_subtitle:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        pf = p.paragraph_format
        pf.space_before = Pt(0)
        pf.space_after = Pt(18)
        pf.line_spacing = 1.2
        r = p.add_run(text.strip())
        set_run_font(r, "Times New Roman", "黑体", 16, bold=False, color=C_H1)
        return

    style_name = {1: None, 2: "Heading 1", 3: "Heading 2", 4: "Heading 3"}.get(level)
    p = doc.add_paragraph(style=style_name) if style_name else doc.add_paragraph()
    pf = p.paragraph_format
    if level == 1:
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        size, ea, before, after, page_break = 20, "黑体", 72, 18, False
    elif level == 2:
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        size, ea, before, after, page_break = 16, "黑体", 0, 14, True
    elif level == 3:
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        size, ea, before, after, page_break = 15, "黑体", 12, 6, False
    else:
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        size, ea, before, after, page_break = 14, "黑体", 8, 4, False
    pf.space_before = Pt(before)
    pf.space_after = Pt(after)
    pf.line_spacing = 1.2
    pf.keep_with_next = True
    if page_break:
        pf.page_break_before = True
    m = re.match(r"^(\d+(?:\.\d+)*)\s+(.*)$", text.strip())
    if m and level >= 3:
        rn = p.add_run(m.group(1) + " ")
        set_run_font(rn, "Times New Roman", ea, size, bold=False, color=C_H1)
        rt = p.add_run(m.group(2))
        set_run_font(rt, "Times New Roman", ea, size, bold=False, color=C_H1)
    else:
        r = p.add_run(text.strip())
        set_run_font(r, "Times New Roman", ea, size, bold=False, color=C_H1)


def render_paragraph(doc, text):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    pf = p.paragraph_format
    pf.first_line_indent = Pt(21)  # 首行缩进 2 字符
    pf.space_before = Pt(0)
    pf.space_after = Pt(0)
    pf.line_spacing = 1.5
    add_inline(p, text, size=12, color=(0x00, 0x00, 0x00))


def render_quote(doc, text):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    pf = p.paragraph_format
    pf.left_indent = Cm(0.74)
    pf.right_indent = Cm(0.3)
    pf.space_before = Pt(0)
    pf.space_after = Pt(0)
    pf.line_spacing = 1.5
    add_inline(p, text, size=12, color=(0x00, 0x00, 0x00))


def render_list_item(doc, marker, content, level=0, numbered=False):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    pf = p.paragraph_format
    pf.left_indent = Cm(0.95 + 0.55 * level)
    pf.first_line_indent = Cm(-0.55)
    pf.space_before = Pt(0)
    pf.space_after = Pt(0)
    pf.line_spacing = 1.5
    rm = p.add_run(marker + " ")
    set_run_font(rm, size=12, bold=False, color=(0x00, 0x00, 0x00))
    add_inline(p, content, size=12, color=(0x00, 0x00, 0x00))


def render_code_block(doc, code_lines):
    for line in code_lines:
        p = doc.add_paragraph()
        pf = p.paragraph_format
        pf.left_indent = Cm(0.3)
        pf.space_before = Pt(0)
        pf.space_after = Pt(0)
        pf.line_spacing = 1.0
        shade_paragraph(p, CODE_FILL)
        r = p.add_run(line if line else " ")
        set_run_font(r, "Consolas", "宋体", 9, color=(0x00, 0x00, 0x00))
        t = r._element.find(qn("w:t"))
        if t is not None:
            t.set(qn("xml:space"), "preserve")
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.line_spacing = 1.0


def render_table(doc, block_lines):
    rows = []
    for k, raw in enumerate(block_lines):
        s = raw.strip()
        if k == 1 and re.match(r"^\|?[\s:\-|]+\|?$", s):
            continue  # 分隔行
        cells = [c.strip() for c in s.strip().strip("|").split("|")]
        rows.append(cells)
    if not rows:
        return
    ncol = max(len(r) for r in rows)
    table = doc.add_table(rows=len(rows), cols=ncol)
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = True
    set_table_full_width(table)
    set_table_three_line(table)
    for i, row in enumerate(rows):
        for j in range(ncol):
            cell = table.cell(i, j)
            cell.text = ""
            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER if i == 0 else WD_ALIGN_PARAGRAPH.LEFT
            p.paragraph_format.space_before = Pt(1.5)
            p.paragraph_format.space_after = Pt(1.5)
            p.paragraph_format.line_spacing = 1.0
            txt = row[j] if j < len(row) else ""
            add_inline(p, txt, size=10.5, bold=False, color=(0x00, 0x00, 0x00))
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.line_spacing = 1.0


def render_image(doc, alt, rel_path):
    img_path = (MD_PATH.parent / rel_path).resolve()
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(6)
    p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.line_spacing = 1.0
    p.paragraph_format.keep_with_next = True
    if not img_path.exists():
        r = p.add_run(f"[缺失图片：{rel_path}]")
        set_run_font(r, size=10, color=(0x00, 0x00, 0x00), bold=False)
        return
    run = p.add_run()
    width = Cm(15.0) if "screenshots" in rel_path.replace("\\", "/") else Cm(14.2)
    run.add_picture(str(img_path), width=width)


def render_caption(doc, text):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    is_table = text.strip().startswith("表")
    p.paragraph_format.space_before = Pt(8 if is_table else 0)
    p.paragraph_format.space_after = Pt(4 if is_table else 10)
    p.paragraph_format.line_spacing = 1.0
    p.paragraph_format.keep_with_next = is_table
    r = p.add_run(text)
    set_run_font(r, size=10.5, color=(0x00, 0x00, 0x00), italic=False)


def render_math(doc, formula):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(2)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.line_spacing = 1.0
    r = p.add_run(clean_math(formula))
    set_run_font(r, "Cambria Math", "宋体", 11, italic=True, color=(0x00, 0x00, 0x00))


def render_toc(doc):
    title = doc.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title.paragraph_format.space_before = Pt(0)
    title.paragraph_format.space_after = Pt(18)
    title.paragraph_format.line_spacing = 1.2
    tr = title.add_run("目　录")
    set_run_font(tr, "Times New Roman", "黑体", 16, bold=False, color=(0x00, 0x00, 0x00))

    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.line_spacing = 1.5
    add_field(p, 'TOC \\o "1-3" \\h \\z \\u', "目录将在更新域后显示", size=12, color=(0x00, 0x00, 0x00))


# ---------------- 主解析 ----------------
def build():
    text = MD_PATH.read_text(encoding="utf-8")
    lines = text.split("\n")

    doc = Document()
    force_all_text_black(doc)
    clear_heading_numbering(doc)

    # 页面：A4；页边距、页眉页脚位置按参考模板设置
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Cm(21.0), Cm(29.7)
    sec.top_margin = Cm(2.8)
    sec.bottom_margin = Cm(2.2)
    sec.left_margin = Cm(3.17)
    sec.right_margin = Cm(2.4)
    sec.header_distance = Cm(1.5)
    sec.footer_distance = Cm(2.0)
    add_header_footer(sec)

    # Normal 样式
    normal = doc.styles["Normal"]
    normal.font.name = "Times New Roman"
    normal.font.size = Pt(12)
    rPr = normal.element.get_or_add_rPr()
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts")
        rPr.append(rFonts)
    rFonts.set(qn("w:eastAsia"), "宋体")
    normal.paragraph_format.line_spacing = 1.5
    normal.paragraph_format.space_after = Pt(0)

    # 标题样式供目录域识别，同时保持模板字号与字体
    for name, size in (("Heading 1", 16), ("Heading 2", 15), ("Heading 3", 14)):
        st = doc.styles[name]
        st.font.name = "Times New Roman"
        st.font.size = Pt(size)
        st.font.bold = False
        st.font.color.rgb = RGBColor(0, 0, 0)
        srPr = st.element.get_or_add_rPr()
        srFonts = srPr.find(qn("w:rFonts"))
        if srFonts is None:
            srFonts = OxmlElement("w:rFonts")
            srPr.append(srFonts)
        srFonts.set(qn("w:eastAsia"), "黑体")
        st.paragraph_format.keep_with_next = True
        st.paragraph_format.line_spacing = 1.2
    doc.styles["Heading 1"].paragraph_format.page_break_before = True

    doc.core_properties.title = "面向计算机岗位笔试面试的智能体设计与实现"
    doc.core_properties.author = "唐月蓉 20244350328"

    i, n = 0, len(lines)
    while i < n:
        line = lines[i]
        s = line.strip()

        if s == "":
            i += 1
            continue

        if s == "@@PAGEBREAK@@":
            doc.add_page_break()
            i += 1
            continue

        if s == "[[TOC]]":
            render_toc(doc)
            i += 1
            continue

        # 代码块
        if s.startswith("```"):
            buf = []
            i += 1
            while i < n and not lines[i].strip().startswith("```"):
                buf.append(lines[i])
                i += 1
            i += 1  # 跳过结束 ```
            render_code_block(doc, buf)
            continue

        # 表格
        if s.startswith("|"):
            block = []
            while i < n and lines[i].strip().startswith("|"):
                block.append(lines[i])
                i += 1
            render_table(doc, block)
            continue

        # 图片
        m_img = re.match(r"^!\[(.*?)\]\((.*?)\)\s*$", s)
        if m_img:
            render_image(doc, m_img.group(1), m_img.group(2))
            i += 1
            continue

        # 图注 <center>...</center>
        m_cap = re.match(r"^<center>(.*?)</center>\s*$", s)
        if m_cap:
            render_caption(doc, m_cap.group(1))
            i += 1
            continue

        # 公式块 \[ ... \]
        if s == "\\[":
            buf = []
            i += 1
            while i < n and lines[i].strip() != "\\]":
                buf.append(lines[i].strip())
                i += 1
            i += 1
            render_math(doc, " ".join(buf))
            continue

        # 标题
        m_h = re.match(r"^(#{1,4})\s+(.*)$", s)
        if m_h:
            render_heading(doc, m_h.group(2).strip(), len(m_h.group(1)))
            i += 1
            continue

        # 引用（连续 > 行）
        if s.startswith(">"):
            quote_parts = []
            while i < n and lines[i].strip().startswith(">"):
                part = lines[i].strip().lstrip(">").strip()
                if part:
                    quote_parts.append(part)
                i += 1
            quote_text = ""
            for part in quote_parts:
                quote_text = join_soft(quote_text, part)
            if quote_text:
                render_quote(doc, quote_text)
            continue

        # 列表项（含被硬换行拆开的续行）
        m_bul = re.match(r"^(\s*)[-*]\s+(.*)$", line)
        m_num = re.match(r"^(\s*)(\d+)\.\s+(.*)$", line)
        if m_bul or m_num:
            if m_bul:
                indent = len(m_bul.group(1))
                level = 1 if indent >= 2 else 0
                marker, content = "•", m_bul.group(2).strip()
                numbered = False
            else:
                indent = len(m_num.group(1))
                level = 1 if indent >= 2 else 0
                marker, content = m_num.group(2) + ".", m_num.group(3).strip()
                numbered = True
            # 收集后续“非新块、非新列表项”的续行，合并为同一条目
            j = i + 1
            while j < n:
                st = lines[j].strip()
                if st == "":
                    break
                if (st.startswith(("```", "|", "!", "#", ">", "<center>", "\\[", "@@"))
                        or re.match(r"^[-*]\s+", st)
                        or re.match(r"^\d+\.\s+", st)
                        or re.match(r"^-{3,}$", st)):
                    break
                content = join_soft(content, st)
                j += 1
            render_list_item(doc, marker, content, level=level, numbered=numbered)
            i = j
            continue

        # 分隔线
        if re.match(r"^-{3,}$", s):
            i += 1
            continue

        # 普通段落（合并连续普通行）
        buf = [s]
        i += 1
        while i < n:
            nxt = lines[i].strip()
            if (nxt == "" or nxt.startswith(("#", "|", "!", ">", "```", "<center>",
                                            "\\[", "@@")) or
                    re.match(r"^[-*]\s+", nxt) or re.match(r"^\d+\.\s+", nxt) or
                    re.match(r"^-{3,}$", nxt)):
                break
            buf.append(nxt)
            i += 1
        render_paragraph(doc, " ".join(buf))

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    set_update_fields(doc)
    doc.save(OUT_PATH)
    print(f"DOCX saved: {OUT_PATH}")
    print(f"paragraphs={len(doc.paragraphs)} tables={len(doc.tables)} "
          f"images={len(doc.inline_shapes)}")


if __name__ == "__main__":
    build()
