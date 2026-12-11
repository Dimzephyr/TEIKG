// 宁夏全区2025健康与服务指标输入表 v1
// 前置：01脚本的全区分类与置信度资产已经完成。
// 输出：53,140个固定1 km格网；只以grid_id作为跨版本主键。
// 限制：NPP与盐度为明确代理；AHP和价值系数仍为代理专家情景。

var ASSET_ROOT = ''; // Set to your own Earth Engine asset collection.
if (!ASSET_ROOT) { throw new Error('Set ASSET_ROOT to the project asset collection.'); }
var TARGET_YEAR = 2025;
var REFERENCE_YEAR = 2020;
var VERSION = '2025_nx_full_candidate_v3_complete_v1';
var NDVI_P75_THRESHOLD = 0.12;
var CLASS_CODES = [1, 2, 3, 4, 5, 6, 7, 8];

var boundaryCollection = ee.FeatureCollection(
  ASSET_ROOT + '/ningxia_boundary_admin202509_v2'
);
var ningxia = boundaryCollection.geometry();
var fullGrid = ee.FeatureCollection(
  ASSET_ROOT + '/ningxia_grid_1km_v2'
);
var classificationAsset = ASSET_ROOT +
  '/nx_full_classification_10m_2025_candidate_v3_v2';
var confidenceAsset = ASSET_ROOT +
  '/nx_full_classification_confidence_10m_2025_candidate_v3_v2';
var classificationBundle = ee.Image(classificationAsset);
var classification = classificationBundle.select('eco_code');
var classificationSource = classificationBundle
  .select('classification_source');
var classificationConfidence = ee.Image(confidenceAsset)
  .select('classification_confidence');

function yearDates(year, startMonth, endMonth) {
  return {
    start: ee.Date.fromYMD(year, startMonth, 1),
    end: ee.Date.fromYMD(year, endMonth, 1).advance(1, 'month')
  };
}

function sentinelCollection(region, year, startMonth, endMonth) {
  var dates = yearDates(year, startMonth, endMonth);
  var sr = ee.ImageCollection('COPERNICUS/S2_SR_HARMONIZED')
    .filterBounds(region)
    .filterDate(dates.start, dates.end)
    .filter(ee.Filter.lte('CLOUDY_PIXEL_PERCENTAGE', 70));
  var cloud = ee.ImageCollection('COPERNICUS/S2_CLOUD_PROBABILITY')
    .filterBounds(region)
    .filterDate(dates.start, dates.end);
  var joined = ee.ImageCollection(ee.Join.saveFirst('cloud_probability').apply({
    primary: sr,
    secondary: cloud,
    condition: ee.Filter.equals({
      leftField: 'system:index',
      rightField: 'system:index'
    })
  })).filter(ee.Filter.notNull(['cloud_probability']));
  return joined.map(function(image) {
    var probability = ee.Image(image.get('cloud_probability'))
      .select('probability');
    var scl = image.select('SCL');
    var clear = probability.lt(40)
      .and(scl.neq(3))
      .and(scl.neq(8))
      .and(scl.neq(9))
      .and(scl.neq(10))
      .and(scl.neq(11));
    return image.select(['B2', 'B3', 'B4', 'B8', 'B11', 'B12'])
      .multiply(0.0001)
      .updateMask(clear)
      .copyProperties(image, image.propertyNames());
  });
}

var s2TargetCollection = sentinelCollection(
  ningxia, TARGET_YEAR, 1, 12
);
var targetComposite = s2TargetCollection
  .filter(ee.Filter.calendarRange(5, 9, 'month'))
  .median()
  .clip(ningxia);
var ndvi2025 = targetComposite.normalizedDifference(['B8', 'B4'])
  .rename('NDVI');
var ndviPercentiles = ndvi2025.reduceRegion({
  reducer: ee.Reducer.percentile([5, 95]),
  geometry: ningxia,
  scale: 60,
  maxPixels: 1e9,
  tileScale: 4
});
var ndviSoil = ee.Number(ndviPercentiles.get('NDVI_p5'));
var ndviVegetation = ee.Number(ndviPercentiles.get('NDVI_p95'));
var fvcClassFallback = classification.remap(
  CLASS_CODES, [0.65, 0.45, 0.55, 0.60, 0, 0, 0.08, 0.03], 0
).float();
var fvc = ndvi2025.subtract(ndviSoil)
  .divide(ndviVegetation.subtract(ndviSoil).max(0.05))
  .clamp(0, 1)
  .unmask(fvcClassFallback)
  .rename('fvc_class_proxy');

function s2NdviForP75(image) {
  var scl = image.select('SCL');
  var clear = scl.neq(3).and(scl.neq(8)).and(scl.neq(9))
    .and(scl.neq(10)).and(scl.neq(11));
  return image.normalizedDifference(['B8', 'B4'])
    .updateMask(clear)
    .rename('NDVI');
}
var ndviP75 = ee.ImageCollection('COPERNICUS/S2_SR_HARMONIZED')
  .filterBounds(ningxia)
  .filterDate('2025-04-01', '2025-11-01')
  .filter(ee.Filter.lte('CLOUDY_PIXEL_PERCENTAGE', 80))
  .map(s2NdviForP75)
  .reduce(ee.Reducer.percentile([75]))
  .rename('ndvi_p75_grass_desert')
  .clip(ningxia);

var DW_BANDS = [
  'water', 'trees', 'grass', 'flooded_vegetation', 'crops',
  'shrub_and_scrub', 'built', 'bare', 'snow_and_ice'
];
var dynamicWorld = ee.ImageCollection('GOOGLE/DYNAMICWORLD/V1')
  .filterBounds(ningxia)
  .filterDate('2025-01-01', '2026-01-01')
  .select(DW_BANDS)
  .mean()
  .clip(ningxia);
var dwTopProbability = dynamicWorld.reduce(ee.Reducer.max());
var dwLabel = dynamicWorld.toArray().arrayArgmax().arrayGet([0]);
var dwAgreement = classification.eq(1).and(dwLabel.eq(1))
  .or(classification.eq(2)
    .and(dwLabel.eq(2).or(dwLabel.eq(5))))
  .or(classification.eq(3).and(dwLabel.eq(4)))
  .or(classification.eq(4).and(dwLabel.eq(3)))
  .or(classification.eq(5).or(classification.eq(6))
    .and(dwLabel.eq(0)))
  .or(classification.eq(7).and(dwLabel.eq(7)))
  .or(classification.eq(8).and(dwLabel.eq(6)))
  .rename('dw_agreement')
  .updateMask(dwTopProbability.gte(0.50));

function classFraction(code) {
  return classification.eq(code)
    .rename('class_' + code + '_fraction')
    .float();
}
var classFractionStack = ee.Image.cat(CLASS_CODES.map(function(code) {
  return classFraction(code);
}));
var ecologicalLand = classification.remap(
  CLASS_CODES, [1, 1, 0, 1, 1, 1, 1, 0], 0
).rename('ecological_land_ratio').float();

function maskPsn(image) {
  var qc = image.select('Psn_QC');
  var good = qc.bitwiseAnd(1).eq(0)
    .and(qc.rightShift(5).bitwiseAnd(7).lte(1));
  return image.select('PsnNet').multiply(0.0001).updateMask(good);
}
var nppProxy = ee.ImageCollection('MODIS/061/MOD17A2HGF')
  .filterBounds(ningxia)
  .filterDate('2025-01-01', '2026-01-01')
  .map(maskPsn)
  .sum()
  .multiply(1000)
  .unmask(0)
  .rename('npp_class_proxy_gC_m2_year')
  .clip(ningxia);

function maskLandsatTemperature(image) {
  var qa = image.select('QA_PIXEL');
  var clear = qa.bitwiseAnd(1 << 1).eq(0)
    .and(qa.bitwiseAnd(1 << 2).eq(0))
    .and(qa.bitwiseAnd(1 << 3).eq(0))
    .and(qa.bitwiseAnd(1 << 4).eq(0));
  return image.select('ST_B10')
    .multiply(0.00341802).add(149.0).subtract(273.15)
    .rename('LST_C')
    .updateMask(clear)
    .copyProperties(image, image.propertyNames());
}
var landsatTemperatureCollection = ee.ImageCollection(
  'LANDSAT/LC08/C02/T1_L2'
).merge(ee.ImageCollection('LANDSAT/LC09/C02/T1_L2'))
  .filterBounds(ningxia)
  .filterDate('2025-05-01', '2025-10-01')
  .filter(ee.Filter.eq('PROCESSING_LEVEL', 'L2SP'));
var landsatTemperature = landsatTemperatureCollection
  .map(maskLandsatTemperature)
  .median()
  .clip(ningxia);
var lstMean = ee.Number(landsatTemperature.reduceRegion({
  reducer: ee.Reducer.mean(),
  geometry: ningxia,
  scale: 120,
  maxPixels: 1e9,
  tileScale: 4
}).get('LST_C'));
var lstAnomaly = landsatTemperature.subtract(lstMean)
  .unmask(0)
  .rename('lst_anomaly_c');

var waterMonths = ee.List.sequence(4, 10);
var monthlyWaterCollection = ee.ImageCollection.fromImages(
  waterMonths.map(function(month) {
    var monthly = s2TargetCollection
      .filter(ee.Filter.calendarRange(month, month, 'month'))
      .median();
    var mndwi = monthly.normalizedDifference(['B3', 'B11']);
    var ndvi = monthly.normalizedDifference(['B8', 'B4']);
    return mndwi.gt(0.10).and(ndvi.lt(0.25))
      .rename('water')
      .updateMask(monthly.select('B3').mask())
      .set('month', month);
  })
);
var waterObservationCount = monthlyWaterCollection.map(function(image) {
  return image.mask().rename('valid');
}).sum();
var waterStability = monthlyWaterCollection.sum()
  .divide(waterObservationCount.max(1))
  .unmask(0)
  .rename('water_area_stability');

function annualPrecipitation(year) {
  year = ee.Number(year);
  return ee.ImageCollection('UCSB-CHG/CHIRPS/DAILY')
    .filterBounds(ningxia)
    .filterDate(
      ee.Date.fromYMD(year, 1, 1),
      ee.Date.fromYMD(year.add(1), 1, 1)
    )
    .select('precipitation')
    .sum()
    .rename('precipitation_mm')
    .set('year', year);
}
var precip2025 = annualPrecipitation(2025);
var baselinePrecipitation = ee.ImageCollection.fromImages(
  ee.List.sequence(2016, 2024).map(function(year) {
    return annualPrecipitation(ee.Number(year));
  })
);
var precipMean = baselinePrecipitation.mean();
var precipStd = baselinePrecipitation
  .reduce(ee.Reducer.stdDev()).rename('precipitation_mm');
var droughtIndex = precipMean.subtract(precip2025)
  .divide(precipStd.max(1))
  .rename('drought_index');

var nightlight = ee.ImageCollection(
  'NOAA/VIIRS/DNB/MONTHLY_V1/VCMSLCFG'
).filterBounds(ningxia)
  .filterDate('2025-01-01', '2026-01-01')
  .map(function(image) {
    return image.select('avg_rad')
      .updateMask(image.select('cf_cvg').gte(1));
  })
  .median()
  .max(0)
  .add(1)
  .log()
  .rename('nightlight_log');
var nightlightP95Dictionary = ee.Dictionary(
  nightlight.unmask(0).reduceRegion({
    reducer: ee.Reducer.percentile([95]),
    geometry: ningxia,
    scale: 500,
    maxPixels: 1e8,
    tileScale: 4
  })
);
var nightlightP95 = ee.Number(ee.Algorithms.If(
  nightlightP95Dictionary.contains('nightlight_log_p95'),
  nightlightP95Dictionary.get('nightlight_log_p95'),
  ee.Algorithms.If(
    nightlightP95Dictionary.contains('nightlight_log'),
    nightlightP95Dictionary.get('nightlight_log'),
    1
  )
));
var nightlightNormalized = nightlight.divide(
  nightlightP95.max(0.1)
).clamp(0, 1);
var humanPressure = nightlightNormalized.multiply(0.6)
  .add(classification.eq(8).multiply(0.4))
  .clamp(0, 1)
  .rename('human_pressure_proxy');

function annualModisNdvi(year) {
  year = ee.Number(year);
  var start = ee.Date.fromYMD(year, 5, 1);
  var end = ee.Date.fromYMD(year, 10, 1);
  var ndvi = ee.ImageCollection('MODIS/061/MOD13Q1')
    .filterBounds(ningxia)
    .filterDate(start, end)
    .map(function(image) {
      return image.select('NDVI').multiply(0.0001)
        .updateMask(image.select('SummaryQA').lte(1));
    })
    .mean()
    .rename('ndvi');
  return ee.Image.constant(year.subtract(2016)).toFloat()
    .rename('time')
    .addBands(ndvi.toFloat())
    .set('year', year);
}
var annualNdvi = ee.ImageCollection.fromImages(
  ee.List.sequence(2016, 2025).map(annualModisNdvi)
);
var ndviFit = annualNdvi.select(['time', 'ndvi'])
  .reduce(ee.Reducer.linearFit());
var naturalTrend = ndviFit.select('scale').multiply(10)
  .unmask(0)
  .rename('natural_cover_trend_per_decade');
var annualNdviMean = annualNdvi.select('ndvi').mean();
var annualNdviStd = annualNdvi.select('ndvi')
  .reduce(ee.Reducer.stdDev());
var resilience = ee.Image(1).divide(
  ee.Image(1).add(
    annualNdviStd.divide(annualNdviMean.abs().max(0.05))
  )
).clamp(0, 1).rename('landcover_resilience_proxy');
resilience = resilience.unmask(0.5);

var salinitySpectralProxy = targetComposite
  .normalizedDifference(['B4', 'B8'])
  .add(0.2).divide(0.6).clamp(0, 1)
  .where(classification.eq(5).or(classification.eq(6))
    .or(classification.eq(8)), 0)
  .unmask(0)
  .rename('soil_water_salinity');

var edgeMask = classification.focal_max({radius: 1, units: 'pixels'})
  .neq(classification.focal_min({radius: 1, units: 'pixels'}));
var edgeDensity = edgeMask.multiply(100000)
  .rename('edge_density_m_km2').float();
var habitatBase = classification.remap(
  CLASS_CODES, [0.90, 0.75, 0.55, 0.95, 0.90, 0.95, 0.20, 0.05], 0
).rename('habitat_base_class_score').float();
var habitatQuality = habitatBase.multiply(
  ee.Image(1).subtract(humanPressure.multiply(0.4))
).clamp(0, 1).rename('habitat_quality_class_proxy');

var productSupply = classification.eq(3).multiply(5508.689)
  .rename('product_supply_capacity');
var waterSupply = precip2025.multiply(
  classification.remap(
    CLASS_CODES,
    [0.70, 0.55, 0.45, 0.95, 1.00, 1.00, 0.20, 0.05],
    0
  )
).rename('water_supply_capacity');
var waterConservation = precip2025.multiply(
  classification.remap(
    CLASS_CODES,
    [0.90, 0.70, 0.45, 1.00, 0.90, 1.00, 0.25, 0.05],
    0
  )
).rename('water_conservation_capacity_haeq');
var carbonStorage = classification.remap(
  CLASS_CODES, [120, 45, 35, 150, 0, 0, 10, 5], 0
).rename('carbon_storage_tC');
var carbonSequestration = nppProxy.multiply(0.01)
  .multiply(ecologicalLand)
  .rename('carbon_sequestration_proxy_tC_year');
var slopeProtection = ee.Terrain.slope(
  ee.Image('USGS/SRTMGL1_003').select('elevation')
).divide(30).clamp(0, 1);
var coverProtection = classification.remap(
  CLASS_CODES, [0.95, 0.80, 0.55, 0.95, 0.90, 0.90, 0.15, 0.05], 0
);
var soilRetention = coverProtection.multiply(slopeProtection)
  .multiply(precip2025.divide(300).clamp(0, 2))
  .clamp(0, 1)
  .rename('soil_retention_capacity_haeq');

var healthStack = ee.Image.cat([
  ecologicalLand,
  fvc,
  nppProxy,
  habitatQuality,
  edgeDensity,
  lstAnomaly,
  waterStability,
  droughtIndex,
  humanPressure,
  naturalTrend,
  salinitySpectralProxy,
  resilience
]).float().clip(ningxia);
var serviceStack = ee.Image.cat([
  productSupply,
  waterSupply,
  waterConservation,
  carbonStorage,
  carbonSequestration,
  soilRetention,
  habitatQuality.rename('habitat_quality_capacity')
]).float().clip(ningxia);
var indicatorStack = classFractionStack
  .addBands(healthStack)
  .addBands(serviceStack)
  .addBands(classificationConfidence)
  .addBands(classificationSource)
  .addBands(dwAgreement.unmask(-1))
  .addBands(ndviP75.unmask(-1))
  .float();

var gridIndicators = indicatorStack.reduceRegions({
  collection: fullGrid,
  reducer: ee.Reducer.mean(),
  scale: 30,
  crs: 'EPSG:32648',
  tileScale: 8
}).map(function(feature) {
  return feature.set({
    target_year: TARGET_YEAR,
    result_year: TARGET_YEAR,
    result_type: 'OBSERVED_AND_PROXY_INPUTS',
    scenario_id: 'observed_2025',
    scenario_assumption: 'NONE_CURRENT_OBSERVATION',
    baseline_year: REFERENCE_YEAR,
    uncertainty_low: -9999,
    uncertainty_high: -9999,
    reference_training_year: REFERENCE_YEAR,
    region_code: 'NX',
    version: VERSION,
    classification_status:
      'PROVISIONAL_FULL_REGION_CANDIDATE_V3_DW_AND_NDVI_CONSTRAINED',
    indicator_patch_status:
      'ALL_CLASSIFICATION_DEPENDENT_FIELDS_COMPUTED_FROM_FULL_REGION_V3',
    ndvi_p75_threshold: NDVI_P75_THRESHOLD,
    classification_asset_reference: classificationAsset,
    confidence_asset_reference: confidenceAsset,
    accuracy_status: 'NO_INDEPENDENT_2025_TRUTH',
    npp_status: 'MOD17A2HGF_PsnNet_8DAY_SUM_PROXY',
    salinity_status: 'SPECTRAL_PROXY_NOT_EC_OR_GL',
    weight_status: 'AGENT_SIMULATED_PRE_REVIEW_ONLY',
    esv_status: 'LOCAL_COEFFICIENT_AGENT_SIMULATION_NOT_OFFICIAL',
    full_region_gate: 'RELEASED_BY_PROJECT_OWNER_2026_07_30',
    highres_reuse_rule:
      'KEEP_GRID_ID_SCHEMA_WEIGHTS_RERUN_CLASS_AND_25_DEPENDENT_FIELDS',
    missing_data_fill_status:
      'FVC_CLASS_FALLBACK;NPP_0;LST_ANOMALY_0;NDVI_TREND_0;' +
      'RESILIENCE_0_5;SALINITY_0;NDVI_P75_NEG1'
  });
});

var indicatorMeans = indicatorStack.reduceRegion({
  reducer: ee.Reducer.mean(),
  geometry: ningxia,
  scale: 300,
  maxPixels: 1e9,
  tileScale: 4
});

print('NX_FULL_2025_INDICATORS_COMPLETE_V1');
print('version', VERSION);
print('full_region_grid_count_expected_53140', fullGrid.size());
print('indicator_band_count', indicatorStack.bandNames().size());
print('indicator_band_names', indicatorStack.bandNames());
print('output_grid_count', gridIndicators.size());
print('first_grid_id', ee.Feature(gridIndicators.first()).get('grid_id'));
print('first_property_count',
  ee.Feature(gridIndicators.first()).propertyNames().size());
print('first_property_names',
  ee.Feature(gridIndicators.first()).propertyNames().sort());
print('ndvi_soil_p5', ndviSoil);
print('ndvi_vegetation_p95', ndviVegetation);
print('s2_target_full_year_scene_count', s2TargetCollection.size());
print('landsat_lst_scene_count', landsatTemperatureCollection.size());
print('mod17a2hgf_2025_scene_count', ee.ImageCollection(
  'MODIS/061/MOD17A2HGF'
).filterBounds(ningxia)
  .filterDate('2025-01-01', '2026-01-01').size());
print('indicator_means_300m_qa', indicatorMeans);
print('full_region_gate', 'RELEASED_BY_PROJECT_OWNER_2026_07_30');
print('qa_limit',
  'PSEUDO_LABELS_NOT_INDEPENDENT;NPP_AND_SALINITY_ARE_EXPLICIT_PROXIES');
indicatorMeans.evaluate(function(result, error) {
  print('indicator_means_json_text',
    error ? 'ERROR: ' + error : JSON.stringify(result));
});

Map.centerObject(boundaryCollection, 7);
Map.addLayer(classification, {
  min: 1,
  max: 8,
  palette: [
    '1B5E20', '7CB342', 'F9A825', '26A69A',
    '42A5F5', '1565C0', 'C2B280', '6D4C41'
  ]
}, 'Ningxia 2025 classification');
Map.addLayer(fvc, {
  min: 0, max: 0.8,
  palette: ['8C510A', 'DFC27D', '01665E']
}, 'FVC 2025', false);
Map.addLayer(droughtIndex, {
  min: -2, max: 2,
  palette: ['2166AC', 'F7F7F7', 'B2182B']
}, 'drought pressure 2025', false);

Export.table.toAsset({
  collection: gridIndicators,
  description: 'nx_full_indicators_1km_2025_candidate_v3_complete_v1',
  assetId: ASSET_ROOT +
    '/nx_full_indicators_1km_2025_candidate_v3_complete_v1'
});
