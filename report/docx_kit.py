"""Small python-docx layer for the AAT report: page setup, numbered headings, captions, equations, tables.

Format (AAT Report Guidelines 2026-27): A4, margins left 1.25", right 1", top/bottom 0.75", 1.5 line
spacing, Times New Roman 12 pt.
"""

from __future__ import annotations

import re
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK, WD_TAB_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Mm, Pt, RGBColor

FONT = "Times New Roman"
BLACK = RGBColor(0, 0, 0)


def _field(run, code: str) -> None:
    """Insert a Word field (PAGE, TOC, ...) into a run; Word fills it in when fields are updated."""
    for tag, attr in (("w:fldChar", "begin"), ("w:instrText", code), ("w:fldChar", "separate"),
                      ("w:t", "Right-click and choose Update Field."), ("w:fldChar", "end")):
        el = OxmlElement(tag)
        if tag == "w:fldChar":
            el.set(qn("w:fldCharType"), attr)
        else:
            el.set(qn("xml:space"), "preserve")
            el.text = attr
        run._r.append(el)


class Report:
    def __init__(self) -> None:
        self.doc = Document()
        self.chapter_no = 0
        self.section_no = 0
        self.fig_no = 0
        self.tab_no = 0
        self.eq_no = 0
        self._setup()

    # ---- page and styles -------------------------------------------------------------------
    def _setup(self) -> None:
        s = self.doc.sections[0]
        s.page_width, s.page_height = Mm(210), Mm(297)
        s.left_margin, s.right_margin = Inches(1.25), Inches(1.0)
        s.top_margin = s.bottom_margin = Inches(0.75)
        st = self.doc.styles
        normal = st["Normal"]
        normal.font.name = FONT
        normal.font.size = Pt(12)
        normal.element.rPr.rFonts.set(qn("w:eastAsia"), FONT)
        pf = normal.paragraph_format
        pf.line_spacing = 1.5
        pf.space_after = Pt(6)
        for name, size, align, before in (("Heading 1", 16, WD_ALIGN_PARAGRAPH.CENTER, 0),
                                          ("Heading 2", 14, WD_ALIGN_PARAGRAPH.LEFT, 12),
                                          ("Heading 3", 12, WD_ALIGN_PARAGRAPH.LEFT, 8)):
            h = st[name]
            h.font.name, h.font.size, h.font.bold, h.font.italic = FONT, Pt(size), True, False
            h.font.color.rgb = BLACK
            rpr = h.element.get_or_add_rPr()
            fonts = rpr.find(qn("w:rFonts"))
            if fonts is None:
                fonts = OxmlElement("w:rFonts")
                rpr.append(fonts)
            for a in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
                fonts.set(qn(a), FONT)
            h.paragraph_format.alignment = align
            h.paragraph_format.space_before = Pt(before)
            h.paragraph_format.space_after = Pt(10 if name == "Heading 1" else 6)
            h.paragraph_format.line_spacing = 1.15
            h.paragraph_format.keep_with_next = True
        cap = st["Caption"]
        cap.font.name, cap.font.size, cap.font.bold, cap.font.italic = FONT, Pt(10.5), False, False
        cap.font.color.rgb = BLACK
        cap.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
        cap.paragraph_format.line_spacing = 1.15
        cap.paragraph_format.space_after = Pt(10)

    # ---- text --------------------------------------------------------------------------------
    def _runs(self, p, text: str, size: float | None = None) -> None:
        """Add text with **bold**, *italic* and `code` spans."""
        for part in re.split(r"(\*\*[^*]+\*\*|\*[^*]+\*|`[^`]+`)", text):
            if not part:
                continue
            if part.startswith("**"):
                r = p.add_run(part[2:-2])
                r.bold = True
            elif part.startswith("*") and len(part) > 1:
                r = p.add_run(part[1:-1])
                r.italic = True
            elif part.startswith("`"):
                r = p.add_run(part[1:-1])
                r.font.name = "Consolas"
                r.font.size = Pt(10.5)
                continue
            else:
                r = p.add_run(part)
            if size:
                r.font.size = Pt(size)

    def para(self, text: str, align=WD_ALIGN_PARAGRAPH.JUSTIFY, size=None, bold=False, space_after=None,
             line=None, keep=False):
        p = self.doc.add_paragraph()
        p.alignment = align
        if bold:
            p.add_run(text).bold = True
            if size:
                p.runs[-1].font.size = Pt(size)
        else:
            self._runs(p, text, size)
        if space_after is not None:
            p.paragraph_format.space_after = Pt(space_after)
        if line is not None:
            p.paragraph_format.line_spacing = line
        if keep:
            p.paragraph_format.keep_with_next = True
        return p

    def bullets(self, items: list[str], numbered: bool = False) -> None:
        for i, t in enumerate(items, 1):
            p = self.doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            p.paragraph_format.left_indent = Inches(0.35)
            p.paragraph_format.first_line_indent = Inches(-0.25)
            p.paragraph_format.space_after = Pt(3)
            p.add_run(f"{i}.\t" if numbered else "•\t")
            p.paragraph_format.tab_stops.add_tab_stop(Inches(0.35))
            self._runs(p, t)

    def chapter(self, title: str, numbered: bool = True) -> None:
        if self.chapter_no or not numbered:
            self.page_break()
        if numbered:
            self.chapter_no += 1
            self.section_no = self.fig_no = self.tab_no = self.eq_no = 0
            title = f"Chapter {self.chapter_no}: {title}"
        self.doc.add_heading(title, level=1)

    def section(self, title: str) -> None:
        self.section_no += 1
        self.doc.add_heading(f"{self.chapter_no}.{self.section_no} {title}", level=2)

    def subsection(self, title: str) -> None:
        self.doc.add_heading(title, level=3)

    def page_break(self) -> None:
        self.doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

    # ---- equations, code -----------------------------------------------------------------------
    def eq(self, text: str) -> str:
        """Centred display equation with a right-aligned number; returns its label, e.g. (7.3)."""
        self.eq_no += 1
        label = f"({self.chapter_no}.{self.eq_no})"
        p = self.doc.add_paragraph()
        sec = self.doc.sections[-1]
        width = sec.page_width - sec.left_margin - sec.right_margin
        p.paragraph_format.tab_stops.add_tab_stop(width // 2, WD_TAB_ALIGNMENT.CENTER)
        p.paragraph_format.tab_stops.add_tab_stop(width, WD_TAB_ALIGNMENT.RIGHT)
        p.paragraph_format.space_after = Pt(4)
        p.add_run("\t")
        r = p.add_run(text)
        r.font.name = "Cambria Math"
        r.italic = True
        p.add_run("\t" + label)
        return label

    def code(self, text: str, caption: str | None = None) -> None:
        tbl = self.doc.add_table(rows=1, cols=1)
        tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        cell = tbl.rows[0].cells[0]
        shade = OxmlElement("w:shd")
        shade.set(qn("w:val"), "clear")
        shade.set(qn("w:fill"), "F3F2EE")
        cell._tc.get_or_add_tcPr().append(shade)
        cell.paragraphs[0].text = ""
        lines = text.strip("\n").split("\n")
        for i, line in enumerate(lines):
            p = cell.paragraphs[0] if i == 0 else cell.add_paragraph()
            p.paragraph_format.line_spacing = 1.0
            p.paragraph_format.space_after = Pt(0)
            r = p.add_run(line)
            r.font.name = "Consolas"
            r.font.size = Pt(9)
        if caption:
            self.caption("Listing", caption)
        else:
            self.doc.add_paragraph().paragraph_format.space_after = Pt(0)

    # ---- figures and tables --------------------------------------------------------------------
    def caption(self, kind: str, text: str) -> str:
        if kind == "Figure":
            self.fig_no += 1
            label = f"Figure {self.chapter_no}.{self.fig_no}"
        elif kind == "Table":
            self.tab_no += 1
            label = f"Table {self.chapter_no}.{self.tab_no}"
        else:
            label = kind
        p = self.doc.add_paragraph(style="Caption")
        r = p.add_run(label + ": ")
        r.bold = True
        self._runs(p, text)
        return label

    def next_label(self, kind: str) -> str:
        n = (self.fig_no if kind == "Figure" else self.tab_no) + 1
        return f"{kind} {self.chapter_no}.{n}"

    def figure(self, path: Path, caption: str, width_in: float = 6.0) -> str:
        p = self.doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.keep_with_next = True
        p.paragraph_format.space_after = Pt(2)
        p.paragraph_format.line_spacing = 1.0
        if Path(path).exists():
            p.add_run().add_picture(str(path), width=Inches(width_in))
        else:
            p.add_run(f"[missing figure: {Path(path).name}]").bold = True
        return self.caption("Figure", caption)

    def table(self, header: list[str], rows: list[list], caption: str, widths: list[float] | None = None,
              size: float = 9.5, align_first_left: bool = True) -> str:
        cap = self.caption("Table", caption)
        # caption goes above the table: keep it with the table
        self.doc.paragraphs[-1].paragraph_format.keep_with_next = True
        self.doc.paragraphs[-1].paragraph_format.space_after = Pt(4)
        t = self.doc.add_table(rows=1 + len(rows), cols=len(header))
        t.style = "Table Grid"
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        for j, h in enumerate(header):
            self._cell(t.rows[0].cells[j], str(h), size, bold=True, shade="E9EEF8")
        for i, row in enumerate(rows, 1):
            for j, v in enumerate(row):
                left = j == 0 and align_first_left
                self._cell(t.rows[i].cells[j], "" if v is None else str(v), size, center=not left)
        if widths:
            for row in t.rows:
                for j, w in enumerate(widths):
                    row.cells[j].width = Inches(w)
        # repeat header row on page breaks
        trpr = t.rows[0]._tr.get_or_add_trPr()
        hdr = OxmlElement("w:tblHeader")
        hdr.set(qn("w:val"), "true")
        trpr.append(hdr)
        spacer = self.doc.add_paragraph()
        spacer.paragraph_format.space_after = Pt(4)
        spacer.paragraph_format.line_spacing = 1.0
        return cap

    def _cell(self, cell, text: str, size: float, bold=False, center=True, shade: str | None = None) -> None:
        p = cell.paragraphs[0]
        p.paragraph_format.line_spacing = 1.0
        p.paragraph_format.space_after = Pt(1)
        p.paragraph_format.space_before = Pt(1)
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER if center or bold else WD_ALIGN_PARAGRAPH.LEFT
        self._runs(p, text, size)
        if bold:
            for r in p.runs:
                r.bold = True
        if shade:
            sh = OxmlElement("w:shd")
            sh.set(qn("w:val"), "clear")
            sh.set(qn("w:fill"), shade)
            cell._tc.get_or_add_tcPr().append(sh)

    # ---- front matter, TOC, page numbers -----------------------------------------------------
    def toc(self) -> None:
        self.para("CONTENTS", align=WD_ALIGN_PARAGRAPH.CENTER, bold=True, size=16, space_after=12)
        p = self.doc.add_paragraph()
        _field(p.add_run(), 'TOC \\o "1-2" \\h \\z \\u')

    def start_body(self) -> None:
        """New section for the chapters: page numbers start at 1 (front matter is unnumbered)."""
        sec = self.doc.add_section(WD_SECTION.NEW_PAGE)
        sec.footer.is_linked_to_previous = False
        p = sec.footer.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        _field(p.add_run(), "PAGE")
        pg = OxmlElement("w:pgNumType")
        pg.set(qn("w:start"), "1")
        sec._sectPr.append(pg)

    def _modern_compat(self) -> None:
        """Mark the file as Word 2013+ so it does not open in Compatibility Mode."""
        settings = self.doc.settings.element
        compat = settings.find(qn("w:compat"))
        if compat is None:
            compat = OxmlElement("w:compat")
            settings.append(compat)
        for el in compat.findall(qn("w:compatSetting")):
            if el.get(qn("w:name")) == "compatibilityMode":
                compat.remove(el)
        cs = OxmlElement("w:compatSetting")
        for k, v in (("name", "compatibilityMode"), ("uri", "http://schemas.microsoft.com/office/word"),
                     ("val", "15")):
            cs.set(qn(f"w:{k}"), v)
        compat.append(cs)

    def save(self, path: Path) -> None:
        self._modern_compat()
        path.parent.mkdir(parents=True, exist_ok=True)
        self.doc.save(str(path))
