"""Read the published Figure 1 QGIS layout and calculate geographic ticks at its existing frames."""
import argparse
import json
import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from qgis.core import (
    Qgis, QgsApplication, QgsCoordinateReferenceSystem, QgsCoordinateTransform,
    QgsLayoutItemMap, QgsLayoutItemShape, QgsPointXY, QgsProject,
)


def box(item):
    pos, dim = item.positionWithUnits(), item.sizeWithUnits()
    return [pos.x(), pos.y(), dim.width(), dim.height()]


def locate(item, frame, tx, side, target):
    map_x, map_y, map_w, map_h = box(item)
    ext = item.extent()
    x, y, width, height = frame

    def geographic(fraction):
        px = x + (fraction if side == "top" else 1.0) * width
        py = y + (0.0 if side == "top" else fraction) * height
        east = ext.xMinimum() + (px-map_x)/map_w * ext.width()
        north = ext.yMaximum() - (py-map_y)/map_h * ext.height()
        point = tx.transform(QgsPointXY(east, north))
        return point.x(), point.y()

    def residual(fraction):
        lon, lat = geographic(fraction)
        return (lon if side == "top" else lat) - target

    low, high = 0.0, 1.0
    assert residual(low) * residual(high) < 0
    increasing = residual(high) > residual(low)
    for _ in range(55):
        mid = (low + high)/2
        if (residual(mid) < 0) == increasing:
            low = mid
        else:
            high = mid
    f = (low + high)/2
    assert abs(residual(f)) < 1e-9
    return {"edge": side, "fraction": f, "longitude_latitude": geographic(f),
            "label": f"{target}°{'E' if side == 'top' else 'N'}"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, required=True, help="Archived editable Figure1.qgz")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    app = QgsApplication([], False)
    app.setPrefixPath(os.environ["QGIS_PREFIX_PATH"], True)
    app.initQgis()
    project = QgsProject.instance()
    if not project.read(str(args.project)):
        raise ValueError("Could not read the archived map project.")
    layout = next(lo for lo in project.layoutManager().printLayouts() if "30 m" in lo.name())
    result = {"qgis": Qgis.QGIS_VERSION, "layout": layout.name(), "labels_crs": "EPSG:4326",
              "panels": {}}
    layers = {i.id()[0].lower(): i for i in layout.items() if isinstance(i, QgsLayoutItemMap)}
    for letter, lons, lats in [("b", (105, 107), (36, 38)), ("c", (105, 106, 107), (36, 37, 38, 39))]:
        item = layers[letter]
        assert item.crs().authid() == "EPSG:32648" and item.mapRotation() == 0
        mx, my, mw, mh = box(item)
        rects = [box(s) for s in layout.items() if isinstance(s, QgsLayoutItemShape)]
        frames = [b for b in rects if b[0]<mx and b[1]<my and b[0]+b[2]>mx+mw and b[1]+b[3]>my+mh]
        assert len(frames) == 1
        frame = frames[0]
        tx = QgsCoordinateTransform(item.crs(), QgsCoordinateReferenceSystem("EPSG:4326"), project)
        marks = [locate(item, frame, tx, side, n)
                 for side, numbers in [("top",lons),("right",lats)] for n in numbers]
        e = item.extent()
        extent = [e.xMinimum(),e.yMinimum(),e.xMaximum(),e.yMaximum()]
        assert all(abs(a-b)<1e-5 for a,b in zip(extent,[425000,3891000,746000,4370000]))
        result["panels"][letter] = {"map_crs":item.crs().authid(),"map_extent":extent,
                                    "map_box_mm":box(item),"printed_frame_mm":frame,"ticks":marks}
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")


if __name__ == "__main__":
    main()

