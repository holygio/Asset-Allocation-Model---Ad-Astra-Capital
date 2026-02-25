"""
render_reports_pdf.py
Renders both Ad Astra institutional reports to styled PDFs.
Pure ASCII source - compatible with fpdf 1.7.2 (latin-1 mode).
"""

from fpdf import FPDF
import re
import os

WHITEPAPER_PATH = "/Users/gio/.gemini/antigravity/brain/6d230a36-d41c-45b1-a5ca-aec9ea48bf69/V2_Methodology_Whitepaper.md"
AUDIT_PATH      = "/Users/gio/.gemini/antigravity/brain/6d230a36-d41c-45b1-a5ca-aec9ea48bf69/Chassis_Audit_Report.md"
OUTPUT_DIR      = "/Users/gio/Desktop/antigravity folder/Asset allocation model - Ad Astra"

# Colors (R, G, B)
NAVY   = (10,  20,  55)
TEAL   = (30, 160, 130)
SILVER = (200, 210, 225)
WHITE  = (255, 255, 255)
LIGHT  = (235, 240, 250)
AMBER  = (220, 170,  40)
DARK   = (15,  18,  40)
MUTED  = (60,  70, 110)

def scrub(text):
    """Force text to latin-1 safe ASCII."""
    tbl = {
        '\u2014': '--', '\u2013': '-', '\u2019': "'", '\u2018': "'",
        '\u201c': '"',  '\u201d': '"', '\u2026': '...', '\u00d7': 'x',
        '\u2265': '>=', '\u2264': '<=', '\u2248': '~', '\u03bc': 'mu',
        '\u03c3': 'sg', '\u03c4': 'tau', '\u03b4': 'del', '\u0394': 'D',
        '\u2211': 'SUM', '\u221a': 'sqrt', '\u00b2': '^2',
        '\u2212': '-', '\u2192': '->', '\u2190': '<-', '\u00a0': ' ',
        '\u03b5': 'e', '\u03b1': 'a', '\u03b2': 'b', '\u2208': 'in',
        '\u2264': '<=', '\u2265': '>=', '\u00b0': 'deg', '\u00b1': '+/-',
        '\u2208': 'in', '\u2225': '||',
    }
    for u, a in tbl.items():
        text = text.replace(u, a)
    return text.encode('latin-1', errors='replace').decode('latin-1')


class ReportPDF(FPDF):
    def __init__(self, title, subtitle):
        super().__init__()
        self.rtitle   = scrub(title)
        self.rsubtitle = scrub(subtitle)
        self.set_auto_page_break(auto=True, margin=18)
        self.set_margins(18, 18, 18)

    def header(self):
        self.set_fill_color(*NAVY)
        self.rect(0, 0, 210, 12, 'F')
        self.set_font('Arial', 'B', 7)
        self.set_text_color(*SILVER)
        self.set_xy(10, 2)
        self.cell(0, 8, 'AD ASTRA QUANTITATIVE FRAMEWORK  |  INSTITUTIONAL -- CONFIDENTIAL', align='L')
        self.set_xy(0, 2)
        self.cell(200, 8, 'Page ' + str(self.page_no()), align='R')
        self.ln(6)

    def footer(self):
        self.set_y(-12)
        self.set_fill_color(*NAVY)
        self.rect(0, 285, 210, 12, 'F')
        self.set_font('Arial', 'I', 7)
        self.set_text_color(*SILVER)
        self.set_xy(10, 287)
        self.cell(0, 6, self.rsubtitle, align='L')

    def cover_page(self, date_str='February 2026'):
        self.add_page()
        self.set_fill_color(*DARK)
        self.rect(0, 0, 210, 297, 'F')
        self.set_fill_color(*TEAL)
        self.rect(0, 90, 210, 4, 'F')
        self.rect(0, 200, 210, 4, 'F')

        self.set_font('Arial', 'B', 28)
        self.set_text_color(*TEAL)
        self.set_xy(0, 50)
        self.cell(210, 18, 'AD ASTRA', align='C')

        self.set_font('Arial', '', 11)
        self.set_text_color(*SILVER)
        self.set_xy(0, 70)
        self.cell(210, 10, 'Quantitative Asset Allocation Framework', align='C')

        self.set_font('Arial', 'B', 18)
        self.set_text_color(*WHITE)
        self.set_xy(20, 105)
        self.multi_cell(170, 12, self.rtitle, align='C')

        self.set_font('Arial', 'I', 10)
        self.set_text_color(*SILVER)
        self.set_xy(20, 150)
        self.multi_cell(170, 7, self.rsubtitle, align='C')

        self.set_font('Arial', '', 9)
        self.set_text_color(*AMBER)
        self.set_xy(0, 212)
        self.cell(210, 8, 'Version 2.0  |  ' + date_str, align='C')

        self.set_font('Arial', 'I', 7.5)
        self.set_text_color(120, 130, 150)
        self.set_xy(25, 255)
        self.multi_cell(160, 5,
            'CONFIDENTIAL. This document is intended solely for institutional '
            'review. Micro Engine results are placeholders pending live equity '
            'team input and must not be interpreted as investment projections.',
            align='C')


def strip_md(text):
    text = re.sub(r'\*\*(.+?)\*\*', r'\1', text)
    text = re.sub(r'\*(.+?)\*',   r'\1', text)
    text = re.sub(r'`([^`]+)`',   r'\1', text)
    text = re.sub(r'\[([^\]]+)\]\([^\)]+\)', r'\1', text)
    text = re.sub(r'\$\$(.+?)\$\$', r'  [\1]', text, flags=re.DOTALL)
    text = re.sub(r'\$([^$]+?)\$', r'[\1]', text)
    return text.strip()


def flush_code(pdf, buf):
    if not buf:
        return
    pdf.set_fill_color(20, 24, 50)
    pdf.set_draw_color(*TEAL)
    lh = 4.5
    bh = len(buf) * lh + 6
    y0 = pdf.get_y()
    pdf.rect(16, y0, 178, bh, 'DF')
    pdf.set_xy(20, y0 + 2)
    pdf.set_font('Courier', '', 7.5)
    pdf.set_text_color(*TEAL)
    for cl in buf:
        line = scrub(cl.rstrip())
        if len(line) > 110:
            line = line[:107] + '...'
        pdf.cell(0, lh, line, ln=True)
    pdf.ln(3)
    pdf.set_text_color(*NAVY)


def render_md(pdf, md_path):
    with open(md_path, 'r', encoding='latin-1') as f:
        raw = f.read()

    lines   = raw.splitlines()
    in_code = False
    in_table = False
    code_buf = []

    for raw_line in lines:
        line = raw_line.rstrip('\n')

        # Code block fence
        if line.strip().startswith('```'):
            if in_code:
                flush_code(pdf, code_buf)
                code_buf = []
                in_code = False
            else:
                in_code = True
            continue
        if in_code:
            code_buf.append(line)
            continue

        # Alert blocks
        am = re.match(r'^>\s*\[!(NOTE|IMPORTANT|WARNING|CAUTION|TIP)\]', line)
        if am:
            kind = am.group(1)
            cols = {'NOTE': TEAL, 'IMPORTANT': AMBER, 'WARNING': (220,80,80),
                    'CAUTION': (220,80,80), 'TIP': (80,180,120)}
            c = cols.get(kind, TEAL)
            pdf.set_fill_color(*c)
            pdf.set_text_color(*WHITE)
            pdf.set_font('Arial', 'B', 8)
            y0 = pdf.get_y()
            pdf.rect(16, y0, 4, 6, 'F')
            pdf.set_xy(22, y0)
            pdf.cell(0, 6, scrub(kind), ln=True)
            pdf.set_text_color(*NAVY)
            continue

        if line.startswith('>'):
            body = scrub(strip_md(line.lstrip('> ')))
            if body:
                pdf.set_font('Arial', 'I', 9)
                pdf.set_text_color(*MUTED)
                pdf.set_x(22)
                pdf.multi_cell(168, 5, body)
                pdf.set_text_color(*NAVY)
            continue

        # Tables
        if line.startswith('|'):
            cells = [c.strip() for c in line.strip('|').split('|')]
            if all(re.match(r'^[-: ]+$', c) for c in cells):
                in_table = True
                continue
            in_table = True
            cw = 174 / max(len(cells), 1)
            pdf.set_font('Arial', '', 8)
            pdf.set_text_color(*NAVY)
            for i, ct in enumerate(cells):
                is_last = (i == len(cells) - 1)
                fill = (i % 2 == 0)
                pdf.set_fill_color(*LIGHT)
                pdf.set_x(18 + i * cw)
                pdf.cell(cw, 6, scrub(strip_md(ct))[:35],
                         border='B', fill=fill, ln=is_last)
            continue
        else:
            if in_table:
                pdf.ln(2)
            in_table = False

        # Headings
        h1 = re.match(r'^# (.+)', line)
        h2 = re.match(r'^## (.+)', line)
        h3 = re.match(r'^### (.+)', line)
        h4 = re.match(r'^#### (.+)', line)

        if h1:
            pdf.add_page()
            pdf.set_fill_color(*NAVY)
            y0 = pdf.get_y()
            pdf.rect(0, y0 - 2, 210, 14, 'F')
            pdf.set_font('Arial', 'B', 15)
            pdf.set_text_color(*WHITE)
            pdf.cell(0, 12, scrub(strip_md(h1.group(1))), ln=True, align='C')
            pdf.set_text_color(*NAVY)
            pdf.ln(4)

        elif h2:
            pdf.ln(4)
            pdf.set_fill_color(*TEAL)
            pdf.set_text_color(*WHITE)
            pdf.set_font('Arial', 'B', 11)
            y0 = pdf.get_y()
            pdf.rect(16, y0, 178, 9, 'F')
            pdf.set_xy(18, y0 + 1)
            pdf.cell(0, 7, scrub(strip_md(h2.group(1))), ln=True)
            pdf.set_text_color(*NAVY)
            pdf.ln(2)

        elif h3:
            pdf.ln(3)
            pdf.set_font('Arial', 'B', 10)
            pdf.set_text_color(*NAVY)
            pdf.cell(0, 7, scrub(strip_md(h3.group(1))), ln=True)
            pdf.set_fill_color(*TEAL)
            y0 = pdf.get_y()
            pdf.rect(18, y0, 55, 0.5, 'F')
            pdf.ln(3)

        elif h4:
            pdf.set_font('Arial', 'BI', 9)
            pdf.set_text_color(40, 60, 120)
            pdf.cell(0, 6, scrub(strip_md(h4.group(1))), ln=True)
            pdf.set_text_color(*NAVY)

        elif re.match(r'^[*\-] ', line):
            txt = scrub(strip_md(line[2:]))
            pdf.set_font('Arial', '', 9.5)
            pdf.set_text_color(*NAVY)
            pdf.set_x(22)
            pdf.cell(4, 5.5, chr(149))
            pdf.multi_cell(168, 5.5, txt)

        elif re.match(r'^\s{2,}[*\-] ', line):
            txt = scrub(strip_md(line.lstrip().lstrip('*- ')))
            pdf.set_font('Arial', '', 9)
            pdf.set_x(28)
            pdf.cell(4, 5, '-')
            pdf.multi_cell(160, 5, txt)

        elif re.match(r'^\d+\. ', line):
            txt = scrub(strip_md(re.sub(r'^\d+\. ', '', line)))
            pdf.set_font('Arial', '', 9.5)
            pdf.set_x(22)
            pdf.multi_cell(168, 5.5, txt)

        elif line.strip() == '---':
            pdf.set_draw_color(*TEAL)
            pdf.set_line_width(0.3)
            pdf.line(18, pdf.get_y(), 192, pdf.get_y())
            pdf.ln(4)

        elif line.strip():
            txt = scrub(strip_md(line))
            pdf.set_font('Arial', '', 9.5)
            pdf.set_text_color(*NAVY)
            pdf.multi_cell(0, 5.5, txt)

        else:
            pdf.ln(2)


def build(md_path, title, subtitle, out_name):
    pdf = ReportPDF(title, subtitle)
    pdf.cover_page()
    pdf.add_page()
    render_md(pdf, md_path)
    out = os.path.join(OUTPUT_DIR, out_name)
    pdf.output(out)
    print('Saved: ' + out)


if __name__ == '__main__':
    print('Rendering reports to PDF...\n')

    build(
        md_path  = WHITEPAPER_PATH,
        title    = 'V2 Methodology & Architecture Whitepaper',
        subtitle = 'Dual-Engine Architecture | NRC Routing | Data Integrity Protocols',
        out_name = 'Ad_Astra_V2_Methodology_Whitepaper.pdf'
    )

    build(
        md_path  = AUDIT_PATH,
        title    = 'Asset Allocation Audit & Mechanics Report',
        subtitle = 'Chassis-Only Audit | Signal Efficacy | Structural Solvency',
        out_name = 'Ad_Astra_Chassis_Audit_Report.pdf'
    )

    print('\nBoth PDFs rendered successfully.')
