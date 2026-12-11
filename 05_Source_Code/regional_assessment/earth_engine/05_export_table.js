// 宁夏全区2025 complete_v2 retry1指标资产导出到Google Drive
// 前置：02a轻量补丁资产已经完成且只读核验通过。

var ASSET_ROOT = ''; // Set to your own Earth Engine asset collection.
if (!ASSET_ROOT) { throw new Error('Set ASSET_ROOT to the project asset collection.'); }
var indicators = ee.FeatureCollection(
  ASSET_ROOT + '/nx_full_indicators_1km_2025_candidate_v3_complete_v2_retry1'
);
var attributesOnly = indicators.map(function(feature) {
  feature = ee.Feature(feature);
  return ee.Feature(null, feature.toDictionary());
});

print('NX_FULL_2025_INDICATORS_DRIVE_EXPORT_V2_RETRY1');
print('feature_count_expected_53140', indicators.size());
print('distinct_grid_id_count', indicators.aggregate_count_distinct('grid_id'));
print('version_values', indicators.aggregate_array('version').distinct());
print('first_property_count',
  ee.Feature(indicators.first()).propertyNames().size());

Export.table.toDrive({
  collection: attributesOnly,
  description:
    'nx_full_indicators_1km_2025_candidate_v3_complete_v2_retry1_drive',
  folder: 'NX_ECOSYSTEM_STAGE_C_V1',
  fileNamePrefix:
    'nx_full_indicators_1km_2025_candidate_v3_complete_v2',
  fileFormat: 'CSV'
});
