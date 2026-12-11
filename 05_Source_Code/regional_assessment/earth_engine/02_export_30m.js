// 宁夏全区2025分类：固定30 m趋势格网精确导出 v3
// 前置条件：10 m全区分类资产已完成。
// v2本地QA发现GEE对与格网边缘完全重合的region向外多取一行一列，且
// 10 m分类中的局部掩膜在宁夏边界内形成NoData。v3将导出区域向内缩
// 0.001 m以固定为9917×15364，并用邻域众数、最后用类别7透明兜底。
// 有效分类像元保持不变；旧v2资产、任务和无效GeoTIFF均保留作审计。

var ASSET_ROOT = ''; // Set to your own Earth Engine asset collection.
if (!ASSET_ROOT) { throw new Error('Set ASSET_ROOT to the project asset collection.'); }
var SOURCE_ASSET = ASSET_ROOT +
  '/nx_full_classification_10m_2025_candidate_v3_v2';
var BOUNDARY_ASSET = ASSET_ROOT +
  '/ningxia_boundary_admin202509_v2';
var OUTPUT_ASSET = ASSET_ROOT +
  '/nx_full_classification_30m_2025_trend_aligned_v3';
var TREND_CRS = 'EPSG:32648';
var TREND_TRANSFORM = [30, 0, 436630, 0, -30, 4360900];
var TREND_EXTENT = ee.Geometry.Rectangle(
  [436630, 3899980, 734140, 4360900], TREND_CRS, false
);
// GEE会把与像元外边缘完全重合的region向外扩展一行一列。向内缩一个
// 毫米仍会吸附到同一格网起点，但只覆盖目标的9917列和15364行。
var EXPORT_REGION = ee.Geometry.Rectangle(
  [436630.001, 3899980.001, 734139.999, 4360899.999],
  TREND_CRS,
  false
);
var ningxia = ee.FeatureCollection(BOUNDARY_ASSET).geometry();

var sourceClassification = ee.Image(SOURCE_ASSET)
  .select('eco_code')
  .toByte();

// 仅为源分类的掩膜像元建立兜底。第一层采用周边有效类别众数；若局部
// 连续缺测仍无法填满，最后使用宁夏常见的裸地类别7，并通过属性明确
// 记录。源影像已有的1—8类像元不会被改写。
var localModeFallback = sourceClassification.focal_mode({
  radius: 90,
  units: 'meters',
  iterations: 3
});
var boundaryMask = ee.Image.constant(1).clip(ningxia);
var filledClassification = sourceClassification
  .unmask(localModeFallback)
  .unmask(7)
  .updateMask(boundaryMask)
  .rename('eco_code')
  .toByte();

// Earth Engine对分类影像默认采用最近邻采样。导出时直接指定历史格网的
// crsTransform，使2025年像元中心、行列数和空间范围与历史栅格一致。
var trendClassificationV3 = filledClassification
  .unmask({value: 0, sameFootprint: false})
  .clip(TREND_EXTENT)
  .rename('eco_code')
  .toByte()
  .set({
    target_year: 2025,
    version: '2025_nx_full_candidate_v3_trend_v3',
    source_asset: SOURCE_ASSET,
    boundary_asset: BOUNDARY_ASSET,
    alignment_method:
      'NEAREST_FIXED_30M_WITH_LOCAL_MODE_AND_CLASS7_FALLBACK',
    missing_fill_primary: 'FOCAL_MODE_90M_ITERATIONS_3',
    missing_fill_final: 'CLASS_7_BARE_LAND',
    export_region_inset_m: 0.001,
    purpose: 'TREND_ALIGNED_WITH_GLOBELAND30_2000_2010_2020',
    nodata_code: 0,
    expected_width: 9917,
    expected_height: 15364,
    status: 'PROVISIONAL_FULL_REGION_NO_INDEPENDENT_2025_TRUTH'
  });

print('NX_FULL_2025_TREND_30M_EXACT_V3');
print('source_asset', SOURCE_ASSET);
print('output_asset', OUTPUT_ASSET);
print(
  'alignment_method',
  'NEAREST_FIXED_30M_WITH_LOCAL_MODE_AND_CLASS7_FALLBACK'
);
print('expected_transform', TREND_TRANSFORM);
print('expected_extent', [436630, 3899980, 734140, 4360900]);
print('expected_width_height', [9917, 15364]);

Map.centerObject(TREND_EXTENT, 7);
Map.addLayer(trendClassificationV3, {
  min: 1,
  max: 8,
  palette: [
    '1B5E20', '7CB342', 'F9A825', '26A69A',
    '42A5F5', '1565C0', 'C2B280', '6D4C41'
  ]
}, 'Ningxia 2025 fixed 30m v3');

Export.image.toAsset({
  image: trendClassificationV3,
  description: 'nx_full_classification_30m_2025_trend_aligned_v3',
  assetId: OUTPUT_ASSET,
  region: EXPORT_REGION,
  crs: TREND_CRS,
  crsTransform: TREND_TRANSFORM,
  pyramidingPolicy: {'.default': 'mode'},
  maxPixels: 1e13
});

Export.image.toDrive({
  image: trendClassificationV3,
  description: 'nx_full_classification_30m_2025_trend_aligned_v3_drive',
  folder: 'NX_ECOSYSTEM_STAGE_C_V1',
  fileNamePrefix: 'nx_full_classification_30m_2025_trend_aligned_v3',
  region: EXPORT_REGION,
  crs: TREND_CRS,
  crsTransform: TREND_TRANSFORM,
  maxPixels: 1e13,
  fileFormat: 'GeoTIFF',
  formatOptions: {cloudOptimized: true, noData: 0}
});
