"""Prepare administrative map layers from locally authorized Tianditu GeoJSONs."""
import argparse
from pathlib import Path
import geopandas as gpd
NAMES = {"156640100": "Yinchuan", "156640200": "Shizuishan", "156640300": "Wuzhong",
         "156640400": "Guyuan", "156640500": "Zhongwei"}
def read_boundaries(province, municipality, gpkg):
    p = gpd.read_file(province, engine="pyogrio")
    m = gpd.read_file(municipality, engine="pyogrio")
    assert p.crs.to_epsg() == m.crs.to_epsg() == 4490
    assert p.geometry.notna().all() and (~p.is_empty).all() and p.is_valid.all()
    provinces = p[p.geom_type.isin(["Polygon", "MultiPolygon"])].copy()
    linework = p[p.geom_type.isin(["LineString", "MultiLineString"])].copy()
    cities = m[m.gb.isin(NAMES)].copy()
    assert len(provinces) == 34 and len(linework) == 8 and len(cities) == 5
    assert cities.gb.is_unique and cities.is_valid.all()
    cities["label_en"] = cities.gb.map(NAMES)
    nx = provinces.loc[provinces.gb.eq("156640000")].copy()
    assert len(nx) == 1
    gpkg(provinces, "china_provinces")
    gpkg(linework, "china_supplied_boundary_lines")
    gpkg(nx, "ningxia_boundary")
    gpkg(cities, "ningxia_prefectures")
    # Union keeps islands from all 34 polygons. Supplied separate linework is
    # displayed independently so it cannot disappear during a polygon union.
    union = provinces.geometry.union_all()
    gpkg(gpd.GeoDataFrame({"name": ["China"]}, geometry=[union], crs=p.crs), "china_outline")

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--province", type=Path, required=True)
    parser.add_argument("--municipality", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args=parser.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    def save(frame, layer):
        frame.to_file(args.output, layer=layer, driver="GPKG", engine="pyogrio")
    read_boundaries(args.province,args.municipality,save)

if __name__ == "__main__":
    main()
