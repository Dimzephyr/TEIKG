"""Label the two regional map frames with the coordinates calculated by QGIS."""
import argparse
import json
import os
from pathlib import Path
import pymupdf as fitz
def text(page, point, label, font, size, color):
    writer = fitz.TextWriter(page.rect)
    writer.append(point, label, font=font, fontsize=size)
    writer.write_text(page, color=color)


def printed_frames(page):
    frames = []
    for obj in page.get_drawings():
        rect = obj["rect"]
        if obj["type"] == "s" and len(obj["items"]) < 8 and rect.width>130 and rect.height>130:
            frames.append(rect)
    assert len(frames)==3
    return {"b":max(frames,key=lambda rec:rec.y0),"c":max(frames,key=lambda rec:rec.x0)}


def add_ticks(page, overlay, geo, font):
    boxes = printed_frames(page)
    ink=(.16,.16,.16)
    label_area=[]
    for panel,spec in geo["panels"].items():
        frame=boxes[panel]
        for tick in spec["ticks"]:
            label, frac = tick["label"],tick["fraction"]
            size = 4.70 if panel=="b" else 5.00
            length=font.text_length(label,fontsize=size)
            if tick["edge"]=="top":
                x=frame.x0+frac*frame.width
                start,end=(x,frame.y0),(x,frame.y0+1.7)
                baseline=(x-length/2,frame.y0+2.5+size*.82)
            else:
                y=frame.y0+frac*frame.height
                start,end=(frame.x1,y),(frame.x1-1.7,y)
                baseline=(frame.x1-3.0-length,y+size*.31)
            rect=fitz.Rect(baseline[0],baseline[1]-.9*size,baseline[0]+length,baseline[1]+.24*size)
            label_area.append((panel,label,rect))
            for target in [page, overlay]:
                target.draw_line(start,end,color=ink,width=.34,overlay=True)
                text(target,fitz.Point(*baseline),label,font,size,ink)
    return label_area



def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, required=True)
    parser.add_argument("--ticks", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args=parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    fonts=os.environ.get("TEIKG_FONT_DIR")
    regular=fitz.Font(fontfile=str(Path(fonts)/"times.ttf")) if fonts else fitz.Font(fontname="tiro")
    geo=json.loads(args.ticks.read_text(encoding="utf8"))
    with fitz.open(args.base) as book, fitz.open() as overlay:
        pg=book[0]
        tmp=overlay.new_page(width=pg.rect.width,height=pg.rect.height)
        add_ticks(pg,tmp,geo,regular)
        book.save(args.output/"Figure_01.pdf",deflate=True)
        pg.get_pixmap(dpi=300,alpha=False).save(args.output/"Figure_01.png")

if __name__=="__main__":
    main()
