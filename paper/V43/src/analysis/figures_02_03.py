"""Render Figures 2 and 3 with PyMuPDF and Times New Roman (Windows)."""
from __future__ import annotations

import argparse
import csv
import os
from pathlib import Path
from typing import List, Tuple

import fitz  # PyMuPDF

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = Path(__file__).resolve().parent / "figures"
OUT_DIR.mkdir(parents=True, exist_ok=True)

FONTDIR = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
FONT_REG = str(FONTDIR / "times.ttf")
FONT_BOLD = str(FONTDIR / "timesbd.ttf")
FONT_ITAL = str(FONTDIR / "timesi.ttf")
FONT_BOLD_ITAL = str(FONTDIR / "timesbi.ttf")

PT_BODY = 7.4


def rgb(hex_str: str) -> Tuple[float, float, float]:
    h = hex_str.lstrip("#")
    return tuple(int(h[i : i + 2], 16) / 255.0 for i in (0, 2, 4))


class VectorCanvas:
    """Clean PyMuPDF vector drawing helper with automatic text-width verification."""

    def __init__(self, width_pt: float, height_pt: float):
        self.w = width_pt
        self.h = height_pt
        self.doc = fitz.open()
        self.page = self.doc.new_page(width=width_pt, height=height_pt)
        self.f_reg = fitz.Font(fontfile=FONT_REG)
        self.f_bold = fitz.Font(fontfile=FONT_BOLD)
        self.f_ital = fitz.Font(fontfile=FONT_ITAL)
        self.f_bold_ital = fitz.Font(fontfile=FONT_BOLD_ITAL)
        self.page.draw_rect(fitz.Rect(0, 0, width_pt, height_pt), fill=(1, 1, 1), color=None)
        self.overflows: List[str] = []

    def _font_obj(self, style: str) -> fitz.Font:
        if style == "bold":
            return self.f_bold
        if style == "italic":
            return self.f_ital
        if style == "bold_italic":
            return self.f_bold_ital
        return self.f_reg

    def box(
        self,
        x: float,
        y: float,
        w: float,
        h: float,
        fill: str | None = None,
        stroke: str | None = None,
        lw: float = 0.7,
        dash: str | None = None,
    ) -> None:
        r = fitz.Rect(x, y, x + w, y + h)
        self.page.draw_rect(
            r,
            color=rgb(stroke) if stroke else None,
            fill=rgb(fill) if fill else None,
            width=lw,
            dashes=dash,
        )

    def line(
        self,
        x1: float,
        y1: float,
        x2: float,
        y2: float,
        color: str = "#1E293B",
        lw: float = 0.8,
        dash: str | None = None,
    ) -> None:
        self.page.draw_line(
            fitz.Point(x1, y1),
            fitz.Point(x2, y2),
            color=rgb(color),
            width=lw,
            dashes=dash,
        )

    def arrow(
        self,
        x1: float,
        y1: float,
        x2: float,
        y2: float,
        color: str = "#0B4F8C",
        lw: float = 1.1,
        head_len: float = 4.2,
        head_half: float = 2.6,
    ) -> None:
        dx, dy = x2 - x1, y2 - y1
        dist = max((dx * dx + dy * dy) ** 0.5, 1e-6)
        ux, uy = dx / dist, dy / dist
        bx, by = x2 - ux * head_len, y2 - uy * head_len
        self.page.draw_line(
            fitz.Point(x1, y1),
            fitz.Point(bx + ux * 0.5, by + uy * 0.5),
            color=rgb(color),
            width=lw,
        )
        pts = [
            fitz.Point(x2, y2),
            fitz.Point(bx - uy * head_half, by + ux * head_half),
            fitz.Point(bx + uy * head_half, by - ux * head_half),
        ]
        shape = self.page.new_shape()
        shape.draw_polyline(pts + [pts[0]])
        shape.finish(color=rgb(color), fill=rgb(color), width=0.2)
        shape.commit()

    def text_lines(
        self,
        x: float,
        y: float,
        w: float,
        h: float,
        lines: List[str],
        size: float = PT_BODY,
        style: str = "regular",
        color: str = "#111827",
        align: str = "center",
        line_gap: float = 1.20,
        pad_x: float = 2.5,
    ) -> None:
        fobj = self._font_obj(style)
        col = rgb(color)
        step = size * line_gap
        total_h = (len(lines) - 1) * step + size * 0.72
        y_start = y + (h - total_h) / 2.0 + size * 0.72
        tw_writer = fitz.TextWriter(self.page.rect)
        for idx, ln in enumerate(lines):
            tw = fobj.text_length(ln, fontsize=size)
            if tw > w - 1.5:
                self.overflows.append(f"OVERFLOW ({tw:.1f} > {w-1.5:.1f}): {ln!r}")
            if align == "center":
                tx = x + (w - tw) / 2.0
            elif align == "right":
                tx = x + w - tw - pad_x
            else:
                tx = x + pad_x
            ty = y_start + idx * step
            tw_writer.append(fitz.Point(tx, ty), ln, font=fobj, fontsize=size)
        tw_writer.write_text(self.page, color=col)

    def save(self, stem: Path, dpi: int = 600) -> None:
        if self.overflows:
            raise ValueError(f"{stem.name}: text exceeds its box: " + ", ".join(self.overflows))
        pdf_path = stem.with_suffix(".pdf")
        png_path = stem.with_suffix(".png")
        self.doc.save(pdf_path, deflate=True)
        zoom = dpi / 72.0
        pix = self.page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
        pix.set_dpi(dpi, dpi)
        pix.save(str(png_path))
        self.doc.close()
        print(f"Saved {png_path} ({pix.width}x{pix.height}) and {pdf_path} | overflows={len(self.overflows)}")


# Palette shared by the study design and evidence diagram. Dimensions are PDF points.
TEAL, BLUE, GREEN, AMBER, SLATE = "#0F766E", "#233FAA", "#16803B", "#BE6207", "#475569"
MINT, SKY, LEAF, SAND, MIST = "#CCFAF1", "#DFEBFE", "#DCFCE5", "#FFECD2", "#E6EBF1"
INK, RULE, WHITE = "#18283D", "#CBD5E1", "#FFFFFF"
BODY, SMALL, HEAD = 9.6, 9.0, 11.4
DASH = "[2.7 1.7] 0"


def write(c, x, y, w, h, lines, size=BODY, *, style="regular", color=INK):
    if isinstance(lines, str):
        lines = [lines]
    if (len(lines) - 1) * size * 1.12 + size > h + 1.3:
        raise ValueError(f"Lines too tall for {h} pt: {lines}")
    c.text_lines(x, y, w, h, lines, size=size, style=style, color=color, line_gap=1.12, pad_x=0)


def path(c, pts, *, edge=None, fill=None, width=0.85, close=True, dash=None):
    shape = c.page.new_shape()
    shape.draw_polyline([fitz.Point(*p) for p in pts])
    shape.finish(color=rgb(edge) if edge else None, fill=rgb(fill) if fill else None,
                 width=width, closePath=close, dashes=dash)
    shape.commit()


def cut_box(c, x, y, w, h, edge, fill=WHITE, cut=5):
    path(c, [(x+cut,y),(x+w-cut,y),(x+w,y+cut),(x+w,y+h-cut),
             (x+w-cut,y+h),(x+cut,y+h),(x,y+h-cut),(x,y+cut)], edge=edge, fill=fill, width=1)


def oval(c, x, y, w, h, edge, fill=None, width=.85, dash=None):
    c.page.draw_oval(fitz.Rect(x,y,x+w,y+h), color=rgb(edge) if edge else None,
                     fill=rgb(fill) if fill else None, width=width, dashes=dash)


def dot(c, x, y, radius, edge, fill=None):
    oval(c, x-radius,y-radius,2*radius,2*radius,edge,fill)


def route(c, pts, color, *, arrow=True, dash=None):
    for p, q in zip(pts, pts[1:]):
        if q == pts[-1] and arrow:
            c.arrow(*p,*q,color=color,lw=1,head_len=3.2,head_half=2)
        else:
            c.line(*p,*q,color=color,lw=.85,dash=dash)


def lane(c, y, h, title, color, label_fill, panel_fill):
    c.box(1, y, 16, h, fill=label_fill, stroke=color)
    c.box(20, y, 446, h, fill=panel_fill, stroke=RULE, lw=.55)
    f=c.f_bold
    width=f.text_length(title,fontsize=9.6)
    if width > h-3:
        raise ValueError(f"Lane label does not fit: {title}")
    c.page.insert_text(fitz.Point(12.3,y+(h+width)/2),title,fontname="TNVertical",
                       fontfile=FONT_BOLD, fontsize=9.6, color=rgb(color),rotate=90)


def cylinder(c,x,y,w,h,title,lines,edge=TEAL,cap=MINT):
    lip=8
    light = "#F0FDF9" if edge == TEAL else "#F2FCF3"
    s=c.page.new_shape()
    s.draw_line((x,y+lip),(x,y+h-lip))
    s.draw_bezier((x,y+h-lip),(x,y+h+lip*.34),(x+w,y+h+lip*.34),(x+w,y+h-lip))
    s.draw_line((x+w,y+h-lip),(x+w,y+lip))
    s.finish(fill=rgb(light), color=rgb(edge), width=.95, closePath=True)
    s.commit()
    oval(c,x,y,w,lip*2,edge,cap,1)
    write(c,x+2,y+1,w-4,14,title,10.6,style="bold",color=edge)
    write(c,x+3,y+18,w-6,h-23,lines)


def banner(c,x,y,w,h,title,fill,color=BLUE,size=HEAD):
    c.box(x,y,w,h,fill=fill)
    write(c,x+1,y,w-2,h,title,size,style="bold",color=color)


def shield(c,x,y,color):
    path(c,[(x,y+2),(x+4,y),(x+8,y+2),(x+7,y+6),(x+4,y+9),(x+1,y+6)],
         edge=color,fill=None,width=.9)
    route(c,[(x+2,y+4),(x+3.8,y+5.8),(x+6.3,y+2.8)],color,arrow=False)


def key(c,y,items):
    c.box(1,y,465,16,fill="#F8FAFC",stroke=RULE,lw=.55)
    x=7
    for name,edge,fill in items:
        dot(c,x+3,y+8,2.8,edge,fill)
        width=c.f_reg.text_length(name,fontsize=SMALL)
        write(c,x+9,y+1,width+2,14,name,SMALL)
        x+=width+19
    if x>471:
        raise ValueError("Legend exceeds figure width")


def eval_card(c,x,w,title,body,question,icon,highlight=False):
    y=299;h=77
    c.box(x,y,w,h,fill=WHITE,stroke=GREEN,lw=.9)
    banner(c,x+0.5,y+0.5,w-1,17,title,GREEN if highlight else LEAF,WHITE if highlight else GREEN,10.7)
    cx=x+15;cy=y+36
    if icon=="overlap":
        oval(c,cx-8,cy-5,12,12,SLATE,MIST)
        oval(c,cx-1,cy-5,12,12,BLUE,None)
    elif icon=="grid":
        c.box(cx-7,cy-6,14,14,fill=MINT,stroke=TEAL)
        c.line(cx,cy-6,cx,cy+8,TEAL)
        c.line(cx-7,cy+1,cx+7,cy+1,TEAL)
    else:
        dot(c,cx,cy+1,7,GREEN);dot(c,cx,cy+1,3,AMBER,SAND)
    write(c,x+27,y+21,w-31,31,body,BODY)
    c.line(x+5,y+55,x+w-5,y+55,RULE,.55)
    write(c,x+0.8,y+57,w-1.6,18,question,SMALL,style="bold_italic",color=GREEN)


def build_figure2(output_dir=OUT_DIR):
    c=VectorCanvas(468,404)
    lane(c,3,95,"CONTEXT",TEAL,MINT,"#F3FAF9")
    lane(c,106,172,"SCREENING DESIGN",BLUE,SKY,"#F5F8FF")
    lane(c,288,94,"EVALUATION",GREEN,LEAF,"#F3FAF5")
    cylinder(c,25,12,111,78,"Literature evidence",
             ["9,938 papers · 8 types","Shared claim records","59 indicators (Fig. 3)"])
    cylinder(c,346,12,111,78,"Regional data",
             ["Ningxia inventory","Preliminary mappings","Processed 1 km grid"])
    cut_box(c,144,14,194,72,BLUE)
    banner(c,168,7,146,16,"Scientific question",BLUE,WHITE)
    write(c,148,28,186,53,["How do evidence and selection","rules affect measurability and","coverage of monitoring targets?"],10.6,style="bold_italic")
    route(c,[(136,51),(144,51)],TEAL)
    route(c,[(346,51),(338,51)],TEAL)
    # Common literature feeds both branches. Only TEIKG uses regional feasibility.
    route(c,[(80,90),(80,125)],TEAL)
    route(c,[(80,116),(194,116),(194,125)],BLUE)
    dot(c,80,116,1.45,TEAL,TEAL)
    route(c,[(401,90),(401,115),(287,115),(287,125)],TEAL)
    # The same regional source independently reaches the later check of both lists.
    route(c,[(457,52),(462,52),(462,293),(271,293),(271,299)],TEAL)

    cut_box(c,25,125,112,82,SLATE,"#F9FAFC")
    banner(c,28,130,106,17,"Frequency baseline",MIST,SLATE,10.8)
    for i,bar in enumerate([8,6,4]):
        c.box(29,155+i*3,bar,1.6,fill=SLATE)
    write(c,37,150,95,53,["Rank by distinct","supporting papers","within each domain","and ecosystem"])
    cut_box(c,146,125,205,82,BLUE)
    banner(c,150,130,197,17,"TEIKG uses actions and regional data",BLUE,WHITE)
    for x,w,title,lines in [
        (150,92,"Eligibility",["Within scope","Paper or mapping","Feasibility criteria"]),
        (253,94,"Allocation",["Rank by six criteria","Select a shared core","and additions"])]:
        c.box(x,151,w,50,fill="#EFF6FF",stroke="#A1C5F8",lw=.65)
        write(c,x+2,152,w-4,13,title,10.3,style="bold",color=BLUE)
        write(c,x+2,167,w-4,32,lines,9.4)
    route(c,[(242,177),(253,177)],BLUE)
    c.box(359,136,98,64,fill="#FFFBF0",stroke=AMBER)
    banner(c,359.5,136.5,97,16,"Robustness",SAND,"#894507",10.6)
    shield(c,363,140,AMBER)
    write(c,360,153,96,46,["Weights (Fig. 6)","Claims (Fig. 8b–d)","Ecosystem attribution","(Table S2)"],9.1)
    route(c,[(351,169),(359,169)],AMBER)

    # Span the baseline, TEIKG and robustness columns, inside the regional-data route.
    left, right = 25, 457
    top, bottom = 219, 267
    center_x, center_y = (left + right) / 2, (top + bottom) / 2
    route(c, [(80,207), (80,top)], SLATE)
    route(c, [(248,207), (248,top)], BLUE)
    path(c, [(left,center_y), (left+8,top), (right-8,top), (right,center_y),
             (right-8,bottom), (left+8,bottom)], fill=WHITE, edge=GREEN, width=1.1)
    write(c, left+8, top+2, right-left-16, 16, "Matched quotas for grasslands, croplands, and rivers",
          11.1, style="bold", color=GREEN)
    quotas = [("22 per list", GREEN, "#F0FDF4"), ("14 health", BLUE, SKY),
              ("6 physical service", GREEN, LEAF), ("2 monetary", SLATE, MIST)]
    inset, gap = 12, 6
    label_width = (right - left - 2*inset - (len(quotas)-1)*gap) / len(quotas)
    for i, (label, edge, fill) in enumerate(quotas):
        x = left + inset + i*(label_width + gap)
        c.box(x, top+22, label_width, 17, fill=fill, stroke=edge, lw=.55)
        write(c, x, top+22, label_width, 17, label, 9.9, style="bold", color=edge)
    c.line(center_x, bottom, center_x, 284, GREEN, .85)
    route(c, [(center_x,284), (92.5,284), (92.5,299)], GREEN)
    route(c, [(center_x,284), (386,284), (386,299)], GREEN)
    route(c, [(center_x,284), (center_x,299)], GREEN)
    dot(c, center_x, 284, 1.4, GREEN, GREEN)
    eval_card(c,25,135,"Selection divergence",["List overlap and","differences (Figs. 4–5)"],"Which indicators change?","overlap")
    eval_card(c,168,139,"Regional measurability",["Both methods on the","2025 grid (Fig. 7)"],"Which indicators can be calculated?","grid",True)
    eval_card(c,315,142,"Monitoring targets",["Direct matches to","34 measures (Fig. 8a)"],"Which targets are covered?","target")
    key(c,386,[("Data and context",TEAL,MINT),("TEIKG screening",BLUE,SKY),("Checks",AMBER,SAND),
               ("Evaluation",GREEN,LEAF),("Frequency baseline",SLATE,MIST)])
    c.save(output_dir/"Figure_02")


def chevron(c,x,y,w,h,title,edge,fill,first=False):
    notch=0 if first else 4
    path(c,[(x,y),(x+w-5,y),(x+w,y+h/2),(x+w-5,y+h),(x,y+h),(x+notch,y+h/2)],
         edge="#99A9C0",fill=fill,width=.6)
    write(c,x+3,y,w-9,h,title,9.9,style="bold",color=edge)


def verify_card(c,x,w,title,body,accent=False):
    y=132
    c.box(x,y,w,52,fill=WHITE if accent else "#FFFBF0",stroke=AMBER,lw=.75)
    c.box(x+.4,y+.4,w-.8,16,fill=AMBER if accent else SAND)
    shield(c,x+3,y+4,WHITE if accent else AMBER)
    write(c,x+13,y+1,w-15,14,title,9.65,style="bold",color=WHITE if accent else "#8B4309")
    write(c,x+2,y+19,w-4,30,body,9.3)


def circle_node(c,x,y,r,lines,edge,fill,white=False):
    dot(c,x,y,r,edge,fill)
    write(c,x-r+1,y-r+1,2*r-2,2*r-2,lines,9.8,style="bold",color=WHITE if white else INK)


def rollup(c,y,h,head,body,edge,fill):
    cut_box(c,306,y,151,h,edge,fill)
    write(c,309,y+2,145,16,head,10.8,style="bold",color=edge)
    write(c,309,y+18,145,h-21,body,9.55)


def build_figure3(audit, example_table=None, output_dir=OUT_DIR):
    if example_table is None:
        example_table=ROOT/"source_audit/worked_examples.csv"
    with example_table.open(encoding="utf-8-sig",newline="") as f:
        ex,=[r for r in csv.DictReader(f) if r["indicator_id"]=="IND-H-042" and r["primary_ecosystem"]=="river"]
    alias="Ecological Flow Satisfaction Level"
    if alias not in ex["source_sentence"]:
        raise ValueError("The example must match the archived source wording in source_audit/worked_examples.csv")
    with audit.open(encoding="utf-8-sig",newline="") as f:
        audits=list(csv.DictReader(f))
    if len({r["document_id"] for r in audits})!=len(audits):
        raise ValueError("Expected one audited claim per document")
    c=VectorCanvas(468,473)
    write(c,0,1,18,14,"(a)",12,style="bold")
    stages=[("01  Corpus input",TEAL,MINT),("02  Claim extraction",BLUE,SKY),
            ("03  Evidence filter",BLUE,SKY),("04  Aggregation",GREEN,LEAF)]
    xs=[25,135,245,355]
    for i,(name,edge,fill) in enumerate(stages):
        chevron(c,xs[i],2,103,16,name,edge,fill,i==0)
    lane(c,23,85,"GENERATION",BLUE,SKY,"#F5F8FF")
    lane(c,113,81,"CHECKS","#9B4C08",SAND,"#FFFCF4")
    cylinder(c,25,30,102,71,"Corpus and lexicon",
             ["9,938 papers · 8 types","63 lexicon entries","59 candidates +","4 validation metrics"])
    cut_box(c,135,31,102,70,BLUE)
    banner(c,137.5,35,97,14,"Claims by page",SKY,BLUE,10.4)
    write(c,137,51,98,46,["Match names on each","page and assign one of","7 actions per passage"],9.45)
    cut_box(c,245,31,102,70,BLUE)
    banner(c,247.5,35,97,14,"Evidence filter",BLUE,WHITE,10.4)
    write(c,248,51,96,46,["Five actions qualify","used, calculated,","selected, validated,","defined"],9.6)
    cylinder(c,355,30,102,71,"Paper counts",
             ["Count distinct papers","by indicator and","primary ecosystem"],GREEN,LEAF)
    for x in [127,237,347]:
        route(c,[(x,65),(x+8,65)],BLUE)
    fp=sum(r["adjudicated_verdict"]=="False_Positive" for r in audits)
    if fp!=32: raise ValueError("Check the adjudication file")
    with (ROOT/"replay_inputs/claims.csv").open(encoding="utf-8-sig",newline="") as f:
        val=sum(r["claim_type"]=="validated" and r["indicator_id"].startswith(("IND-H-", "IND-S-")) for r in csv.DictReader(f))
    if val!=5487: raise ValueError("Check the number of substantive validation claims")
    # The two tests have separate inputs. Source reading follows the second selection.
    for y,cells in [(118, [("Expert audit",f"{len(audits)} claims from {len(audits)} papers"),
                            ("Remove false positives",f"{fp} of {len(audits)} audited claims"),
                            ("Repeat selection","Compare list membership")]),
                    (157, [("Recode validation",f"{val:,} labels changed to use"),
                            ("Vary two scores","Support and feasibility"),
                            ("Interpret substitutions","Check 11 source pages")])]:
        for ix,(title,body) in enumerate(cells):
            x=25+150*ix
            w=134
            c.box(x,y,w,32,fill=WHITE,stroke=AMBER,lw=.75)
            banner(c,x+.5,y+.5,w-1,15,title,AMBER if ix==0 else SAND,WHITE if ix==0 else "#894507",9.8)
            write(c,x+1,y+16,w-2,14,body,9.3)
            if ix<2:route(c,[(x+w,y+16),(x+150,y+16)],AMBER)
    write(c,0,193,18,14,"(b)",12,style="bold")
    lane(c,208,224,"ORGANIZATION",BLUE,SKY,"#F8FAFC")
    c.box(25,214,272,212,fill=WHITE,stroke=RULE,lw=.65)
    c.box(301,214,159,212,fill=WHITE,stroke=RULE,lw=.65)
    write(c,28,215,264,17,"Entities and relations",HEAD,style="bold",color=BLUE)
    write(c,304,215,152,17,"Evidence aggregation",HEAD,style="bold",color=BLUE)

    # Topology edges terminate at the actual ontology classes.
    route(c,[(68,262),(118,257)],GREEN)
    write(c,63,240,55,13,"primary type",SMALL,style="italic")
    route(c,[(51,282),(62,323)],TEAL)
    write(c,63,295,42,12,"contains",SMALL,style="italic")
    route(c,[(88,337),(127,322)],BLUE)
    write(c,83,337,46,13,"matches",SMALL,style="italic")
    route(c,[(145,296),(143,282)],GREEN)
    write(c,147,280,38,13,"scope",SMALL,style="italic")
    route(c,[(173,317),(204,317)],SLATE)
    write(c,170,296,32,11,"dimension",7.0,style="italic")
    route(c,[(136,337),(112,380)],TEAL,arrow=False,dash=DASH)
    route(c,[(158,338),(176,380)],BLUE,arrow=False,dash=DASH)
    circle_node(c,49,262,20,["Source","paper"],TEAL,MINT)
    circle_node(c,143,257,25,["Ecosystem","8 types"],GREEN,LEAF)
    circle_node(c,66,344,22,["Evidence","passage"],BLUE,SKY)
    circle_node(c,150,318,23,"Indicator",BLUE,BLUE,True)
    circle_node(c,103,398,21,["Data","resource"],TEAL,MINT)
    circle_node(c,181,398,21,"Method",BLUE,SKY)

    c.box(204,237,89,183,fill="#F8FAFC",stroke=SLATE,lw=.7,dash=DASH)
    write(c,205,240,87,22,["11 dimensions"],10.0,style="bold")
    write(c,205,263,87,13,"59 candidates",9.6,style="bold",color=BLUE)
    for y,h,lines,edge,fill in [(280,22,"42 health",BLUE,SKY),(306,28,["15 physical","service"],GREEN,LEAF),
                                (338,21,"2 monetary",SLATE,MIST),(381,32,["4 validation","metrics"],SLATE,"#FFFBF0")]:
        c.box(208,y,81,h,fill=fill,stroke=edge,lw=.65)
        write(c,209,y+1,79,h-2,lines,9.9,style="bold",color=edge)
    write(c,207,363,84,14,"Auxiliary entries",SMALL,style="italic")
    rollup(c,239,53,"1  Claim and source page",
           [f"{ex['canonical_document_id']} · p. {ex['page']}",f"“{alias}”",f"Label · {ex['claim_type']}"],BLUE,"#EFF6FF")
    route(c,[(381,292),(381,308)],BLUE)
    rollup(c,308,45,"2  Support per paper",
           [f"{ex['core_claims_from_example_paper']} qualifying claims here","count as 1 supporting paper"],TEAL,"#F0FDFA")
    route(c,[(381,353),(381,369)],GREEN)
    rollup(c,369,51,"3  Indicator × ecosystem",
           ["59 candidates × 8 ecosystems",f"{ex['distinct_supporting_papers']} river papers support","ecological flow compliance"],GREEN,"#E8FCED")
    key(c,436,[("Data",TEAL,MINT),("Knowledge",BLUE,SKY),("Verification",AMBER,SAND),("Ecosystem / matrix",GREEN,LEAF)])
    for xx,txt,col,dashed in [(6,"Directed relation",BLUE,False),(144,"Named in the same passage",TEAL,True),
                              (330,"Sensitivity test",AMBER,False)]:
        route(c,[(xx,463),(xx+14,463)],col,arrow=not dashed,dash=DASH if dashed else None)
        wid=c.f_reg.text_length(txt,fontsize=SMALL)
        write(c,xx+18,455,wid+3,15,txt,SMALL)
    c.save(output_dir/"Figure_03")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    data = ROOT / "source_audit"
    parser.add_argument("--figure", type=int, choices=(2, 3))
    parser.add_argument("--audit", type=Path, default=data / "adjudicated_100.csv")
    parser.add_argument("--example-table", type=Path, default=data / "worked_examples.csv")
    parser.add_argument("--output-dir", type=Path, default=OUT_DIR)
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    if args.figure in (None, 2):
        build_figure2(args.output_dir)
    if args.figure in (None, 3):
        build_figure3(args.audit, args.example_table, args.output_dir)


if __name__ == "__main__":
    main()

