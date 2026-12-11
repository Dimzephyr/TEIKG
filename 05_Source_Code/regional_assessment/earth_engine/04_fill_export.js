// 宁夏全区2025指标资产缺失值轻量补丁 v2 retry1
// 来源：已完成的complete_v1表。远端核验确认53,140行和grid_id均完整，
// 其中22个极小边界格因没有分类像元导致分类依赖字段为空。
// 本脚本只映射既有表并补这22行，不重新计算遥感指标。

var ASSET_ROOT = ''; // Set to your own Earth Engine asset collection.
if (!ASSET_ROOT) { throw new Error('Set ASSET_ROOT to the project asset collection.'); }
var SOURCE_ASSET = ASSET_ROOT +
  '/nx_full_indicators_1km_2025_candidate_v3_complete_v1';
var OUTPUT_ASSET = ASSET_ROOT +
  '/nx_full_indicators_1km_2025_candidate_v3_complete_v2_retry1';
var VERSION = '2025_nx_full_candidate_v3_complete_v2';

var REQUIRED_INDICATORS = [
  'class_1_fraction', 'class_2_fraction', 'class_3_fraction',
  'class_4_fraction', 'class_5_fraction', 'class_6_fraction',
  'class_7_fraction', 'class_8_fraction',
  'ecological_land_ratio', 'fvc_class_proxy',
  'npp_class_proxy_gC_m2_year', 'habitat_quality_class_proxy',
  'edge_density_m_km2', 'lst_anomaly_c', 'water_area_stability',
  'drought_index', 'human_pressure_proxy',
  'natural_cover_trend_per_decade', 'soil_water_salinity',
  'landcover_resilience_proxy', 'product_supply_capacity',
  'water_supply_capacity', 'water_conservation_capacity_haeq',
  'carbon_storage_tC', 'carbon_sequestration_proxy_tC_year',
  'soil_retention_capacity_haeq', 'habitat_quality_capacity',
  'classification_confidence', 'classification_source',
  'dw_agreement', 'ndvi_p75_grass_desert'
];

// 对无分类像元的极小边界格采用荒漠类别7的保守先验。其他字段只在值为
// null时使用对应默认值，complete_v1中的全部有效值保持不变。
var DEFAULT_VALUES = {
  class_1_fraction: 0,
  class_2_fraction: 0,
  class_3_fraction: 0,
  class_4_fraction: 0,
  class_5_fraction: 0,
  class_6_fraction: 0,
  class_7_fraction: 1,
  class_8_fraction: 0,
  ecological_land_ratio: 0,
  fvc_class_proxy: 0.08,
  npp_class_proxy_gC_m2_year: 0,
  habitat_quality_class_proxy: 0.192,
  edge_density_m_km2: 0,
  lst_anomaly_c: 0,
  water_area_stability: 0,
  drought_index: 0,
  human_pressure_proxy: 0.1,
  natural_cover_trend_per_decade: 0,
  soil_water_salinity: 0,
  landcover_resilience_proxy: 0.5,
  product_supply_capacity: 0,
  water_supply_capacity: 0,
  water_conservation_capacity_haeq: 0,
  carbon_storage_tC: 10,
  carbon_sequestration_proxy_tC_year: 0,
  soil_retention_capacity_haeq: 0,
  habitat_quality_capacity: 0.192,
  classification_confidence: 0,
  classification_source: 5,
  dw_agreement: 0,
  ndvi_p75_grass_desert: -1
};
var DEFAULT_FIELDS = Object.keys(DEFAULT_VALUES);

var source = ee.FeatureCollection(SOURCE_ASSET);
var patched = source.map(function(feature) {
  var original = ee.Feature(feature);
  var needsRowPatch = ee.Algorithms.IsEqual(
    original.get('class_1_fraction'), null
  );
  var result = original;
  DEFAULT_FIELDS.forEach(function(fieldName) {
    var currentValue = result.get(fieldName);
    result = result.set(
      fieldName,
      ee.Algorithms.If(
        ee.Algorithms.IsEqual(currentValue, null),
        DEFAULT_VALUES[fieldName],
        currentValue
      )
    );
  });
  return result.set({
    version: VERSION,
    source_indicator_asset: SOURCE_ASSET,
    indicator_patch_status: ee.Algorithms.If(
      needsRowPatch,
      'PATCHED_GRID_WITH_NO_CLASS_PIXEL_TO_CLASS7',
      'UNCHANGED_FROM_COMPLETE_V1'
    ),
    missing_data_fill_status: ee.Algorithms.If(
      needsRowPatch,
      ee.String(original.get('missing_data_fill_status'))
        .cat(';GRID_NO_CLASS_PIXEL_CLASS7_ROW_PATCH'),
      original.get('missing_data_fill_status')
    )
  });
});

var complete = patched.filter(ee.Filter.notNull(REQUIRED_INDICATORS));
var patchedRows = patched.filter(ee.Filter.eq(
  'indicator_patch_status',
  'PATCHED_GRID_WITH_NO_CLASS_PIXEL_TO_CLASS7'
));

print('NX_FULL_2025_INDICATORS_PATCH_V2');
print('source_count', source.size());
print('patched_count', patched.size());
print('patched_row_count_expected_22', patchedRows.size());
print('complete_required_row_count_expected_53140', complete.size());
print('output_version', VERSION);

Export.table.toAsset({
  collection: patched,
  description: 'nx_full_indicators_1km_2025_candidate_v3_complete_v2_retry1',
  assetId: OUTPUT_ASSET
});
