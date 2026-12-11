"""Build the editable 2025 QGIS layout and export at the manuscript's physical size."""

import argparse
import math
import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from qgis.PyQt.QtCore import QPointF, QSize, Qt
from qgis.PyQt.QtGui import QColor, QFont, QFontDatabase, QFontMetricsF, QPolygonF
from qgis.core import (
    Qgis, QgsApplication, QgsCategorizedSymbolRenderer, QgsCoordinateReferenceSystem,
    QgsCoordinateTransform, QgsFillSymbol, QgsGeometry, QgsInvertedPolygonRenderer, QgsLayoutExporter, QgsLayoutItemLabel,
    QgsLayoutItemMap, QgsLayoutItemPolygon, QgsLayoutItemPolyline, QgsLayoutItemShape,
    QgsLayoutPoint, QgsLayoutSize, QgsLineSymbol, QgsPalettedRasterRenderer,
    QgsPrintLayout, QgsProject, QgsRasterLayer, QgsRectangle, QgsRendererCategory,
    QgsSingleSymbolRenderer, QgsTextBufferSettings, QgsTextFormat, QgsVectorLayer, QgsVectorSimplifyMethod,
)
from pyproj import Geod, Transformer

OUTPUT = None
GPKG = None
RASTER = None
W, H = 1269, 952
MM = (5274310 / 36000) / W  # DOCX inline image width in EMU
PT = MM * 72 / 25.4
DPI = 25.4 / MM
TIMES = "Times New Roman"
BLACK = "#171717"
PROJ_A = "+proj=aea +lat_0=0 +lon_0=110 +lat_1=25 +lat_2=47 +datum=WGS84 +units=m +no_defs"
# Map A contains all official provinces and the supplied linework to its southern end.
PLACE_A = (312.9, 425.0, 14500.0)
REGIONAL_EXTENT = (425000.,3891000.,746000.,4370000.)  # EPSG:32648, identical in B and C


def regional_view(center_x, top, height):
    xmin,ymin,xmax,ymax=REGIONAL_EXTENT
    units=(ymax-ymin)/height
    width=(xmax-xmin)/units
    left=center_x-width/2
    return (left,top,width,height),(left-xmin/units,top+ymax/units,units)


RECT_B,PLACE_B=regional_view(282,457,463)
RECT_C,PLACE_C=regional_view(917,49,884)
CITY_COLORS = {"Shizuishan": "#beddf8", "Yinchuan": "#fdf4a6", "Wuzhong": "#d0aff9",
               "Zhongwei": "#fac3b1", "Guyuan": "#b7efa7"}
COVER = {2: "#87bd50", 3: "#f8dd61", 5: "#0689fc", 9: "#fbfae9"}
LEGEND_C = ["#79b53c", "#ffd72d", "#037cf4"]


def crs_proj(value):
    crs = QgsCoordinateReferenceSystem()
    if not crs.createFromProj(value):
        raise ValueError(value)
    return crs


def fill(color=None, stroke=None, px=0.7):
    return QgsFillSymbol.createSimple({"color": color or "#ffffff", "style": "solid" if color else "no",
           "outline_color": stroke or BLACK, "outline_style": "solid" if stroke else "no",
           "outline_width": str(px*MM), "joinstyle": "round"})


def line(color=BLACK, px=0.8, dashed=False):
    properties = {"line_color": color, "line_width": str(px*MM), "capstyle": "flat", "joinstyle": "round"}
    if dashed:
        properties.update({"use_custom_dash": "1", "customdash": f"{4*MM};{3.3*MM}"})
    return QgsLineSymbol.createSimple(properties)


def add_layers(project):
    source = GPKG
    admin = project.layerTreeRoot().addGroup("Official administrative geography")
    science = project.layerTreeRoot().addGroup("2025 candidate classification")
    def vector(table, title, renderer, group):
        layer = QgsVectorLayer(f"{source.as_posix()}|layername={table}", title, "ogr")
        if not layer.isValid():
            raise RuntimeError(table)
        layer.setRenderer(renderer)
        setting=QgsVectorSimplifyMethod()
        setting.setSimplifyHints(Qgis.VectorRenderingSimplificationFlag.NoSimplification)
        layer.setSimplifyMethod(setting)
        project.addMapLayer(layer, False)
        group.addLayer(layer)
        return layer
    def simple(symbol):
        return QgsSingleSymbolRenderer(symbol)
    def classes(field, colors, stroke, px):
        return QgsCategorizedSymbolRenderer(field, [QgsRendererCategory(k, fill(v, stroke, px), str(k))
                                                   for k, v in colors.items()])
    d = {}
    d["provinces"] = vector("china_provinces", "Provincial boundaries", simple(fill("#ededeb", "#3a3a39", .56)), admin)
    d["national"] = vector("china_outline", "National boundary", simple(fill(None, BLACK, .96)), admin)
    d["lines"] = vector("china_supplied_boundary_lines", "Supplementary national boundary lines",
                        simple(line(BLACK,.85)), admin)
    d["nx_red"] = vector("ningxia_boundary", "Ningxia location", simple(fill("#ef120d", BLACK, .95)), admin)
    d["cities"] = vector("ningxia_prefectures", "Five Ningxia prefectures",
                         classes("label_en", CITY_COLORS, "#433a3d", .61), admin)
    city_lines=fill(None,"#fff9eb",2.25)
    upper_city_line=fill(None,"#2a211b",1.12)
    city_lines.appendSymbolLayer(upper_city_line.symbolLayer(0).clone())
    d["city_edges"] = vector("ningxia_prefectures", "Prefecture boundaries", simple(city_lines), admin)
    d["nx_border"] = vector("ningxia_boundary", "Ningxia boundary", simple(fill(None, BLACK, 1.85)), admin)
    outside=QgsInvertedPolygonRenderer(simple(fill("#ffffff")))
    outside.setPreprocessingEnabled(True)
    d["outside"] = vector("ningxia_boundary","Outside Ningxia · exact Tianditu display mask",outside,admin)
    raster = QgsRasterLayer(str(RASTER), "2025 grassland, cropland and river · 30 m")
    if not raster.isValid():
        raise RuntimeError("Unable to open the clipped classification")
    raw_colors = {2: ("#83b64f","Grassland"), 3: ("#ffdc3a","Cropland"), 5: ("#0d83f3","River")}
    renderer = QgsPalettedRasterRenderer(raster.dataProvider(), 1,
        [QgsPalettedRasterRenderer.Class(i, QColor(c), name) for i, (c,name) in raw_colors.items()])
    raster.setRenderer(renderer)
    project.addMapLayer(raster, False)
    science.addLayer(raster)
    d["raster"] = raster
    for k in ["provinces","national","lines","nx_red","cities"]:
        project.layerTreeRoot().findLayer(d[k].id()).setItemVisibilityChecked(False)
    return d


def page_box(item, x, y, w, h):
    item.attemptMove(QgsLayoutPoint(x*MM, y*MM))
    item.attemptResize(QgsLayoutSize(w*MM, h*MM))


def add_map(layout, rect, crs, placement, layers, title):
    x, y, w, h = rect
    sx, sy, units = placement
    item = QgsLayoutItemMap(layout)
    item.setId(title)
    layout.addLayoutItem(item)
    page_box(item, *rect)
    item.setCrs(crs)
    item.setLayers(layers)
    item.setKeepLayerSet(True)
    item.setBackgroundEnabled(False)
    item.setFrameEnabled(False)
    item.zoomToExtent(QgsRectangle((x-sx)*units, (sy-y-h)*units,
                                   (x+w-sx)*units, (sy-y)*units))
    item.setZValue(1)
    return item


def label(layout, x, y, text, size, width, *, bold=False, italic=False, color=BLACK, center=False, halo=False):
    """Place text in source-design units around a known line center."""
    item = QgsLayoutItemLabel(layout)
    item.setId(text + f" ({x:g},{y:g})")
    item.setText(text)
    item.setMargin(0)
    font = QFont(TIMES)
    font.setBold(bold)
    font.setItalic(italic)
    fmt = QgsTextFormat()
    fmt.setFont(font)
    fmt.setSize(size*PT)
    fmt.setColor(QColor(color))
    if halo:
        buf = QgsTextBufferSettings()
        buf.setEnabled(True)
        buf.setSize(1.55*MM)
        buf.setColor(QColor("#f9f7e9"))
        fmt.setBuffer(buf)
    item.setTextFormat(fmt)
    item.setHAlign(Qt.AlignmentFlag.AlignHCenter if center else Qt.AlignmentFlag.AlignLeft)
    item.setVAlign(Qt.AlignmentFlag.AlignVCenter)
    layout.addLayoutItem(item)
    page_box(item, x-width/2 if center else x, y-size*.85, width, size*1.70)
    item.setZValue(6)
    return item


def shape(layout, x,y,w,h, color=None, stroke=BLACK, px=1):
    item = QgsLayoutItemShape(layout)
    item.setShapeType(QgsLayoutItemShape.Shape.Rectangle)
    item.setSymbol(fill(color, stroke, px))
    layout.addLayoutItem(item)
    page_box(item,x,y,w,h)
    item.setZValue(4)
    return item


def vertices(layout, points, *, color=BLACK, px=.9, closed=False, stroke=None, dashed=False):
    x = min(v[0] for v in points)
    y = min(v[1] for v in points)
    polygon = QPolygonF([QPointF((a-x)*MM,(b-y)*MM) for a,b in points])
    if closed:
        item = QgsLayoutItemPolygon(polygon, layout)
        item.setSymbol(fill(color,stroke,px))
    else:
        item = QgsLayoutItemPolyline(polygon, layout)
        item.setSymbol(line(color,px,dashed))
    layout.addLayoutItem(item)
    item.attemptMove(QgsLayoutPoint(x*MM,y*MM))
    item.setZValue(5)
    return item


def arrow(layout, start, end, color=BLACK, dashed=False, head=8):
    shaft=vertices(layout,[start,end],color=color,px=1.05,dashed=dashed)
    if dashed:
        shaft.setZValue(4.5)
    dx,dy=end[0]-start[0],end[1]-start[1]
    length=math.hypot(dx,dy)
    ux,uy=dx/length,dy/length
    mid=(end[0]-ux*head,end[1]-uy*head)
    vertices(layout,[end,(mid[0]-.36*head*uy,mid[1]+.36*head*ux),
                     (mid[0]+.36*head*uy,mid[1]-.36*head*ux)],closed=True,color=color)


def north(layout, x, y, size=1.0):
    label(layout,x,y-9*size,"N",16*size,30,center=True)
    pts=lambda p:[(x+a*size,y+b*size) for a,b in p]
    vertices(layout,pts([(0,0),(-10,31),(0,18)]),closed=True,color="#070707",stroke="#080808",px=.8)
    vertices(layout,pts([(0,0),(10,31),(0,18)]),closed=True,color="#ffffff",stroke="#080808",px=1.4)


def scale_bar(layout, x, y, km, length_px, ticks, body_size=13.0):
    # Native editable layout shapes with the same four distance breaks as the source.
    splits = sorted({0, ticks[1]/2, ticks[1], 1.5*ticks[1], ticks[2], ticks[3], km})
    for i, (a,b) in enumerate(zip(splits,splits[1:])):
        shape(layout, x+length_px*a/km,y,length_px*(b-a)/km,8, "#101010" if i%2==0 else "#ffffff",
              "#161616",.9)
    for v in ticks:
        label(layout, x+length_px*v/km,y-9, f"{v:,}",body_size,49,center=True)
    label(layout,x+length_px+9,y+4,"km",body_size+2,36)


def projected_bar(crs, place, reference_xy, length_km):
    # Ground distance at the center latitude of this projected panel, along its horizontal axis.
    x,y,units = place
    xx=(reference_xy[0]-x)*units
    yy=(y-reference_xy[1])*units
    t=Transformer.from_crs(crs,4326,always_xy=True)
    lon1,lat1=t.transform(xx-500,yy)
    lon2,lat2=t.transform(xx+500,yy)
    metres=Geod(ellps="WGS84").inv(lon1,lat1,lon2,lat2)[2]
    return length_km*1000 / (units*metres/1000)


def draw_legends(layout):
    label(layout,26,275,"Legend",16,115,bold=True)
    for y, txt in [(300,"National boundary"),(321,"Provincial boundary")]:
        vertices(layout,[(26,y),(60,y)],px=1.55 if y==300 else .8)
        label(layout,70,y,txt,14.2,148)
    shape(layout,26,335,34,19,"#ef150f",None).setZValue(5.2)
    label(layout,70,345,"Ningxia",14.2,92)
    scale_bar(layout,31,390,3000,projected_bar(PROJ_A,PLACE_A,(285,166),3000),
              [0,500,1000,2000,3000],12)
    label(layout,24,830,"Legend",16,120,bold=True)
    vertices(layout,[(25,853),(48,853)],px=.8)
    label(layout,57,853,"Prefecture-level boundary",12.4,181)
    shape(layout,25,867,22,12,None,BLACK,1.2)
    label(layout,57,873,"Ningxia boundary",12.4,153)
    scale_bar(layout,29,916,200,projected_bar("EPSG:32648",PLACE_B,(282,688.5),200),[0,50,100,200],12)
    label(layout,618,797,"Ecosystem types",17.7,161,bold=True)
    for i,(title,col) in enumerate(zip(["Grassland","Cropland","River"], LEGEND_C)):
        y=815+i*25.5
        shape(layout,619,y,49,20,col,None)
        label(layout,678,y+10,title,17.7,128)
    scale_bar(layout,620,915,150,projected_bar("EPSG:32648",PLACE_C,(917,491),150),
              [0,25,50,100,150],12)


def label_location(geometry, name):
    central,_=geometry.poleOfInaccessibility(90)
    pole=central.asPoint()
    font=QFont(TIMES)
    font.setBold(True)
    font.setPixelSize(160)
    advance=QFontMetricsF(font).horizontalAdvance(name)/160
    offsets=sorted(((dx,dy) for dx in range(-24,25,2) for dy in range(-24,25,2)),
                   key=lambda delta:delta[0]**2+delta[1]**2)
    for size in (15.5,14.5,13.5):
        halfw=(advance*size/2+1.7)*PLACE_B[2]
        halfh=(.41*size+1.6)*PLACE_B[2]
        for dx,dy in offsets:
            x,y=pole.x()+1000*dx,pole.y()+1000*dy
            text_rect=QgsRectangle(x-halfw,y-halfh,x+halfw,y+halfh)
            if geometry.contains(QgsGeometry.fromRect(text_rect)):
                return x,y,size
    raise ValueError(f"No unobstructed prefecture label position: {name}")


def city_labels(layout, d, project):
    tx=QgsCoordinateTransform(d["cities"].crs(),QgsCoordinateReferenceSystem("EPSG:32648"),project)
    for feature in d["cities"].getFeatures():
        geom=feature.geometry()
        geom.transform(tx)
        name=feature["label_en"]
        e,n,b_size=label_location(geom,name)
        for place,size,halo in ((PLACE_B,b_size,False),(PLACE_C,18,True)):
            x=place[0]+e/place[2]
            y=place[1]-n/place[2]
            label(layout,x,y,name,size,112,bold=True,center=True,halo=halo)


def layout_for(project, d):
    lo=QgsPrintLayout(project)
    lo.initializeDefaults()
    lo.setName("Verified 2025 classification, 30 m")
    lo.renderContext().setDpi(DPI)
    lo.pageCollection().pages()[0].setPageSize(QgsLayoutSize(W*MM,H*MM))
    a=crs_proj(PROJ_A)
    regional=QgsCoordinateReferenceSystem("EPSG:32648")
    layer_a=[d[k] for k in ["nx_red","lines","national","provinces"]]
    add_map(lo,(18,11,550,398),a,PLACE_A,layer_a,"A · China")
    add_map(lo,RECT_B,regional,PLACE_B,[d["nx_border"],d["cities"]],"B · Ningxia prefectures")
    theme=[d["raster"]]
    c_name="C · Verified 30 m classification"
    add_map(lo,RECT_C,regional,PLACE_C,[d["nx_border"],d["city_edges"],d["outside"],*theme],c_name)
    for x,y,w,h in [(12,8.5,561,405),(12,430,552,512),(603,8.5,655,933)]:
        shape(lo,x,y,w,h,None,BLACK,1.35)
    label(lo,22,28,"(a)",23.6,231,bold=True)
    label(lo,21,449,"(b)",22.0,528,bold=True)
    title="(c)"
    label(lo,615,29,title,22.7,617,bold=True)
    north(lo,546,41,.95)
    north(lo,531,463,1.08)
    north(lo,1219,54,1.15)
    # The dashed rectangle identifies Ningxia and the leaders link the three panels.
    tx=QgsCoordinateTransform(d["nx_red"].crs(),a,project)
    g=next(d["nx_red"].getFeatures()).geometry()
    g.transform(tx)
    eb=g.boundingBox()
    x0=PLACE_A[0]+eb.xMinimum()/PLACE_A[2]-5
    x1=PLACE_A[0]+eb.xMaximum()/PLACE_A[2]+5
    y0=PLACE_A[1]-eb.yMaximum()/PLACE_A[2]-5
    y1=PLACE_A[1]-eb.yMinimum()/PLACE_A[2]+5
    vertices(lo,[(x0,y0),(x1,y0),(x1,y1),(x0,y1),(x0,y0)],dashed=True,px=.76)
    x_at=lambda y: x0+(13-x0)*(y-y1)/(428-y1)
    vertices(lo,[(x0,y1),(x_at(262),262)],dashed=True,px=.97)
    vertices(lo,[(x_at(358),358),(x_at(371),371)],dashed=True,px=.97)
    arrow(lo,(x_at(402),402),(13,428),dashed=True)
    arrow(lo,(x1,y1),(562,428),dashed=True)
    arrow(lo,(563,417),(602,10),dashed=True)
    arrow(lo,(566,942),(603,942),dashed=True)
    draw_legends(lo)
    city_labels(lo,d,project)
    e,n=632455.,4253665.
    tip=(PLACE_C[0]+e/PLACE_C[2],PLACE_C[1]-n/PLACE_C[2])
    arrow(lo,(1074,238),tip,color="#0875c4",head=8)
    label(lo,1080,235,"Yellow River",20.3,155,bold=True,italic=True,color="#0871c7")
    project.layoutManager().addLayout(lo)
    return lo


def export(lo, stem):
    exp=QgsLayoutExporter(lo)
    # A multi-map print page has no single geotransform. Render it with the
    # QGIS layout engine and save a plain PNG instead of writing GIS metadata
    # for a map inset into the composite.
    image=exp.renderPageToImage(0,QSize(W,H))
    if image.isNull() or not image.save(str(OUTPUT/f"{stem}.png"),"PNG"):
        raise RuntimeError(f"PNG export failed: {stem}")
    pdf=QgsLayoutExporter.PdfExportSettings()
    pdf.dpi=420
    pdf.forceVectorOutput=True
    pdf.appendGeoreference=False
    pdf.simplifyGeometries=False
    pdf.textRenderFormat=Qgis.TextRenderFormat.AlwaysText
    error=exp.exportToPdf(str(OUTPUT/f"{stem}.pdf"),pdf)
    if error:
        raise RuntimeError(f"PDF export failed: {error}")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--boundaries", type=Path, required=True, help="Prepared GeoPackage (see prepare_map.py)")
    parser.add_argument("--classification", type=Path, required=True, help="EPSG:32648 30 m raster; codes 2, 3 and 5")
    parser.add_argument("--output", type=Path, required=True)
    args=parser.parse_args()
    global GPKG, RASTER, OUTPUT
    GPKG, RASTER, OUTPUT=args.boundaries.resolve(), args.classification.resolve(), args.output.resolve()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    QgsApplication.setPrefixPath(os.environ["QGIS_PREFIX_PATH"],True)
    app=QgsApplication([],False)
    app.initQgis()
    # Qt's off-screen Windows plugin starts with an empty system font database.
    fonts=Path(os.environ.get("TEIKG_FONT_DIR", "."))
    if TIMES not in QFontDatabase.families() and os.environ.get("TEIKG_FONT_DIR"):
        for filename in ("times.ttf","timesbd.ttf","timesi.ttf","timesbi.ttf"):
            if QFontDatabase.addApplicationFont(str(fonts/filename)) < 0:
                raise FileNotFoundError(fonts/filename)
    prj=QgsProject.instance()
    prj.setFileName(str(OUTPUT/"Figure1.qgz"))
    prj.setFilePathStorage(Qgis.FilePathType.Relative)
    prj.setCrs(QgsCoordinateReferenceSystem("EPSG:32648"))
    prj.setTitle("Ningxia study area and ecosystem distribution")
    d=add_layers(prj)
    extent=QgsRectangle(387000,3880000,782000,4380000)
    from qgis.core import QgsReferencedRectangle
    prj.viewSettings().setDefaultViewExtent(QgsReferencedRectangle(extent,prj.crs()))
    field=layout_for(prj,d)
    if not prj.write():
        raise RuntimeError(prj.error())
    export(field,"Figure_01_base")
    print(f"QGIS layout exported using {Qgis.QGIS_VERSION} at {DPI:.3f} dpi.")


if __name__ == "__main__":
    main()
