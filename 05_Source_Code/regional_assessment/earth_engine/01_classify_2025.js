// 宁夏全区2025八类分类 candidate_v3 v2（跨计算项目重试）
// 依据：项目负责人确认盐池candidate_v3作为全区参数起点。
// 口径：2020伪样本只作流程训练；Dynamic World一致性不等于独立精度。
// 版本隔离：全部使用全新区级资产名，不覆盖2020与盐池资产。

var ASSET_ROOT = ''; // Set to your own Earth Engine asset collection.
if (!ASSET_ROOT) { throw new Error('Set ASSET_ROOT to the project asset collection.'); }
var TARGET_YEAR = 2025;
var REFERENCE_YEAR = 2020;
var VERSION = '2025_nx_full_candidate_v3_v2';
var NDVI_P75_THRESHOLD = 0.12;
var CLASS_CODES = [1, 2, 3, 4, 5, 6, 7, 8];
var CLASS_PALETTE = [
  '1B5E20', '7CB342', 'F9A825', '26A69A',
  '42A5F5', '1565C0', 'C2B280', '6D4C41'
];
var TREND_CRS = 'EPSG:32648';
var TREND_TRANSFORM = [30, 0, 436630, 0, -30, 4360900];
var TREND_EXTENT = ee.Geometry.Rectangle(
  [436630, 3899980, 734140, 4360900], TREND_CRS, false
);

var ASSETS = {
  boundary: ASSET_ROOT + '/ningxia_boundary_admin202509_v2',
  grid: ASSET_ROOT + '/ningxia_grid_1km_v2',
  training: ASSET_ROOT + '/ningxia_pseudo_training_2020_v1',
  validation: ASSET_ROOT + '/ningxia_pseudo_validation_2020_v1'
};

var boundaryCollection = ee.FeatureCollection(ASSETS.boundary);
var ningxia = boundaryCollection.geometry();
var fullGrid = ee.FeatureCollection(ASSETS.grid);
var trainingPoints = ee.FeatureCollection(ASSETS.training);
var validationPoints = ee.FeatureCollection(ASSETS.validation);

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

function addSpectralFeatures(image, region) {
  var ndvi = image.normalizedDifference(['B8', 'B4']).rename('NDVI');
  var evi = image.expression(
    '2.5 * (nir - red) / (nir + 6 * red - 7.5 * blue + 1)',
    {
      nir: image.select('B8'),
      red: image.select('B4'),
      blue: image.select('B2')
    }
  ).rename('EVI');
  var ndwi = image.normalizedDifference(['B3', 'B8']).rename('NDWI');
  var mndwi = image.normalizedDifference(['B3', 'B11']).rename('MNDWI');
  var ndbi = image.normalizedDifference(['B11', 'B8']).rename('NDBI');
  var bsi = image.expression(
    '((swir + red) - (nir + blue)) / ((swir + red) + (nir + blue))',
    {
      swir: image.select('B11'),
      red: image.select('B4'),
      nir: image.select('B8'),
      blue: image.select('B2')
    }
  ).rename('BSI');
  var dem = ee.Image('USGS/SRTMGL1_003')
    .select('elevation').rename('DEM').clip(region);
  var slope = ee.Terrain.slope(dem).rename('SLOPE');
  return image.addBands([
    ndvi, evi, ndwi, mndwi, ndbi, bsi, dem, slope
  ]).float();
}

var FEATURE_BANDS = [
  'B2', 'B3', 'B4', 'B8', 'B11', 'B12',
  'NDVI', 'EVI', 'NDWI', 'MNDWI', 'NDBI', 'BSI', 'DEM', 'SLOPE'
];

var s2ReferenceCollection = sentinelCollection(
  ningxia, REFERENCE_YEAR, 5, 9
);
var s2TargetFullYear = sentinelCollection(
  ningxia, TARGET_YEAR, 1, 12
);
var referenceFeatures = addSpectralFeatures(
  s2ReferenceCollection.median().clip(ningxia), ningxia
).select(FEATURE_BANDS);
var targetComposite = s2TargetFullYear
  .filter(ee.Filter.calendarRange(5, 9, 'month'))
  .median()
  .clip(ningxia);
var targetFeatures = addSpectralFeatures(
  targetComposite, ningxia
).select(FEATURE_BANDS);

var trainingSample = referenceFeatures.sampleRegions({
  collection: trainingPoints,
  properties: ['eco_code', 'smp_id', 'pilot_id', 'qa_flag'],
  scale: 20,
  tileScale: 4,
  geometries: false
}).filter(ee.Filter.notNull(FEATURE_BANDS));

var classifier = ee.Classifier.smileRandomForest(
  300, null, 2, 0.7, null, 20260729
).train({
  features: trainingSample,
  classProperty: 'eco_code',
  inputProperties: FEATURE_BANDS
});

var rfClass = targetFeatures.classify(classifier).rename('rf_class');
var probabilityClassifier = classifier.setOutputMode('MULTIPROBABILITY');
var rfProbabilityArray = targetFeatures.classify(probabilityClassifier);
var rfConfidence = rfProbabilityArray
  .arrayReduce(ee.Reducer.max(), [0])
  .arrayGet([0])
  .rename('rf_confidence');

var DW_BANDS = [
  'water', 'trees', 'grass', 'flooded_vegetation', 'crops',
  'shrub_and_scrub', 'built', 'bare', 'snow_and_ice'
];
var dynamicWorldAnnualCollection = ee.ImageCollection('GOOGLE/DYNAMICWORLD/V1')
  .filterBounds(ningxia)
  .filterDate('2025-01-01', '2026-01-01')
  .select(DW_BANDS);
var dynamicWorldAnnual = dynamicWorldAnnualCollection
  .mean().clip(ningxia);
var dwAnnualTopProbability = dynamicWorldAnnual
  .reduce(ee.Reducer.max()).rename('dw_top_probability');
var dwAnnualLabel = dynamicWorldAnnual.toArray()
  .arrayArgmax().arrayGet([0]).rename('dw_label');

var highWater = dynamicWorldAnnual.select('water').gte(0.55);
var highTrees = dynamicWorldAnnual.select('trees').gte(0.60);
var highGrass = dynamicWorldAnnual.select('grass')
  .add(dynamicWorldAnnual.select('shrub_and_scrub')).gte(0.62);
var highWetland = dynamicWorldAnnual
  .select('flooded_vegetation').gte(0.50);
var highCrops = dynamicWorldAnnual.select('crops').gte(0.60);
var highBuilt = dynamicWorldAnnual.select('built').gte(0.60);
var highBare = dynamicWorldAnnual.select('bare').gte(0.62);
var refinedMask = highWater.or(highTrees).or(highGrass)
  .or(highWetland).or(highCrops).or(highBuilt).or(highBare);

var classificationV1 = rfClass
  .where(highTrees, 1)
  .where(highGrass, 2)
  .where(highCrops, 3)
  .where(highWetland, 4)
  .where(highBare, 7)
  .where(highBuilt, 8)
  .where(highWater.and(rfClass.eq(6)), 6)
  .where(highWater.and(rfClass.neq(6)), 5)
  .rename('eco_code')
  .toByte()
  .clip(ningxia);
var confidenceV1 = rfConfidence
  .where(refinedMask, dwAnnualTopProbability)
  .rename('classification_confidence')
  .float()
  .clip(ningxia);

var dynamicWorldGrowingCollection = ee.ImageCollection(
  'GOOGLE/DYNAMICWORLD/V1'
).filterBounds(ningxia)
  .filterDate('2025-04-01', '2025-11-01')
  .select(DW_BANDS);
var dynamicWorldGrowing = dynamicWorldGrowingCollection
  .mean().clip(ningxia);
var dwGrowingTopProbability = dynamicWorldGrowing
  .reduce(ee.Reducer.max()).rename('dw_growing_top_probability');
var dwGrowingLabel = dynamicWorldGrowing.toArray()
  .arrayArgmax().arrayGet([0]).rename('dw_growing_label');
var dwMapped = dwGrowingLabel.remap(
  [0, 1, 2, 3, 4, 5, 6, 7, 8],
  [5, 1, 2, 4, 3, 2, 8, 7, 7]
).rename('dw_mapped');
dwMapped = dwMapped.where(
  dwGrowingLabel.eq(0).and(classificationV1.eq(6)), 6
);
var reliableDw = dwGrowingTopProbability.gte(0.35)
  .or(dynamicWorldGrowing.select('flooded_vegetation').gte(0.25));
var implausibleV1 = classificationV1.eq(8)
  .and(dynamicWorldGrowing.select('built').lt(0.20))
  .or(classificationV1.eq(3)
    .and(dynamicWorldGrowing.select('crops').lt(0.20)))
  .or(classificationV1.eq(7)
    .and(dynamicWorldGrowing.select('bare').lt(0.20)))
  .or(classificationV1.eq(1)
    .and(dynamicWorldGrowing.select('trees').lt(0.15)));
var classificationV2 = classificationV1
  .where(reliableDw.or(implausibleV1), dwMapped)
  .rename('eco_code')
  .toByte()
  .clip(ningxia);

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
var grassCorrection = classificationV2.eq(7)
  .and(ndviP75.gte(NDVI_P75_THRESHOLD));
var classificationV3 = classificationV2
  .where(grassCorrection, 2)
  .rename('eco_code')
  .toByte()
  .clip(ningxia);
var ruleConfidence = ndviP75.subtract(NDVI_P75_THRESHOLD)
  .divide(0.15).clamp(0, 1)
  .multiply(0.35).add(0.55);
var confidenceV3 = confidenceV1
  .where(grassCorrection, ruleConfidence)
  .rename('classification_confidence')
  .float()
  .clip(ningxia);
var classificationSourceV3 = ee.Image(3)
  .where(grassCorrection, 4)
  .rename('classification_source')
  .toByte()
  .clip(ningxia);

var validationSample = referenceFeatures.sampleRegions({
  collection: validationPoints,
  properties: ['eco_code', 'smp_id', 'pilot_id', 'qa_flag'],
  scale: 20,
  tileScale: 4,
  geometries: false
}).filter(ee.Filter.notNull(FEATURE_BANDS)).classify(classifier);
var pseudoErrorMatrix = validationSample.errorMatrix(
  'eco_code', 'classification', CLASS_CODES
);

var dwAgreement = classificationV3.eq(1).and(dwAnnualLabel.eq(1))
  .or(classificationV3.eq(2)
    .and(dwAnnualLabel.eq(2).or(dwAnnualLabel.eq(5))))
  .or(classificationV3.eq(3).and(dwAnnualLabel.eq(4)))
  .or(classificationV3.eq(4).and(dwAnnualLabel.eq(3)))
  .or(classificationV3.eq(5).or(classificationV3.eq(6))
    .and(dwAnnualLabel.eq(0)))
  .or(classificationV3.eq(7).and(dwAnnualLabel.eq(7)))
  .or(classificationV3.eq(8).and(dwAnnualLabel.eq(6)))
  .rename('dw_agreement')
  .updateMask(dwAnnualTopProbability.gte(0.50));

var areaStack = ee.Image.cat(CLASS_CODES.map(function(code) {
  return ee.Image.pixelArea().divide(1e6)
    .updateMask(classificationV3.eq(code))
    .rename('area_class_' + code + '_km2');
})).unmask(0);
var classAreaDictionary = areaStack.reduceRegion({
  reducer: ee.Reducer.sum(),
  geometry: ningxia,
  scale: 10,
  maxPixels: 1e10,
  tileScale: 4
});
var classNameLookup = ee.Dictionary({
  '1': '森林', '2': '草原', '3': '农田', '4': '湿地',
  '5': '河流', '6': '湖泊', '7': '荒漠', '8': '城市'
});
var classAreaTable = ee.FeatureCollection(
  ee.List(CLASS_CODES).map(function(value) {
    var code = ee.Number(value).toInt();
    var field = ee.String('area_class_')
      .cat(code.format()).cat('_km2');
    return ee.Feature(ningxia.centroid(1), {
      class_code: code,
      class_name: classNameLookup.get(code.format()),
      area_km2: ee.Number(classAreaDictionary.get(field, 0)),
      target_year: TARGET_YEAR,
      region_code: 'NX',
      version: VERSION,
      ndvi_p75_threshold: NDVI_P75_THRESHOLD,
      status: 'PROVISIONAL_FULL_REGION_NO_INDEPENDENT_2025_TRUTH'
    });
  })
).sort('class_code');

var lowConfidenceShare = confidenceV3.lt(0.55)
  .rename('low_confidence').reduceRegion({
    reducer: ee.Reducer.mean(),
    geometry: ningxia,
    scale: 30,
    maxPixels: 1e9,
    tileScale: 4
  }).get('low_confidence');
var dwAgreementShare = dwAgreement.reduceRegion({
  reducer: ee.Reducer.mean(),
  geometry: ningxia,
  scale: 30,
  maxPixels: 1e9,
  tileScale: 4
}).get('dw_agreement');
var grassCorrectionAreaKm2 = ee.Image.pixelArea().divide(1e6)
  .rename('area_km2').updateMask(grassCorrection).reduceRegion({
    reducer: ee.Reducer.sum(),
    geometry: ningxia,
    scale: 10,
    maxPixels: 1e10,
    tileScale: 4
  }).get('area_km2');

var qaTable = ee.FeatureCollection([
  ee.Feature(ningxia.centroid(1), {
    region_code: 'NX',
    target_year: TARGET_YEAR,
    reference_training_year: REFERENCE_YEAR,
    version: VERSION,
    boundary_feature_count: boundaryCollection.size(),
    grid_feature_count: fullGrid.size(),
    training_asset_count: trainingPoints.size(),
    training_sample_after_mask_count: trainingSample.size(),
    validation_asset_count: validationPoints.size(),
    validation_sample_after_mask_count: validationSample.size(),
    s2_reference_scene_count: s2ReferenceCollection.size(),
    s2_target_full_year_scene_count: s2TargetFullYear.size(),
    dynamic_world_annual_scene_count: dynamicWorldAnnualCollection.size(),
    dynamic_world_growing_scene_count: dynamicWorldGrowingCollection.size(),
    pseudo_validation_overall_accuracy_not_formal:
      pseudoErrorMatrix.accuracy(),
    pseudo_validation_kappa_not_formal: pseudoErrorMatrix.kappa(),
    classification_low_confidence_share_lt_0_55: lowConfidenceShare,
    dynamic_world_agreement_share_top_prob_ge_0_50: dwAgreementShare,
    grass_correction_area_km2: grassCorrectionAreaKm2,
    ndvi_p75_threshold: NDVI_P75_THRESHOLD,
    full_region_gate: 'RELEASED_BY_PROJECT_OWNER_2026_07_30',
    accuracy_status: 'NO_INDEPENDENT_2025_TRUTH',
    confidence_method: 'YANCHI_V3_BASE_CONFIDENCE_PLUS_NDVI_RULE',
    trend_grid: 'EPSG32648_30M_ORIGIN_436630_4360900',
    highres_reuse: 'RERUN_CLASSIFICATION_AND_25_DEPENDENT_FIELDS_ONLY'
  })
]);

var classificationBundle = classificationV3
  .addBands(classificationSourceV3)
  .set({
    target_year: TARGET_YEAR,
    version: VERSION,
    class_codes: '1,2,3,4,5,6,7,8',
    ndvi_p75_threshold: NDVI_P75_THRESHOLD,
    status: 'PROVISIONAL_FULL_REGION_NO_INDEPENDENT_2025_TRUTH'
  });
var confidenceOutput = confidenceV3.set({
  target_year: TARGET_YEAR,
  version: VERSION,
  status: 'PROVISIONAL_FULL_REGION_NO_INDEPENDENT_2025_TRUTH'
});
var trendClassification = classificationV3
  .reduceResolution({
    reducer: ee.Reducer.mode(),
    maxPixels: 1024
  })
  .reproject({
    crs: TREND_CRS,
    crsTransform: TREND_TRANSFORM
  })
  .unmask(0)
  .clip(TREND_EXTENT)
  .rename('eco_code')
  .toByte()
  .set({
    target_year: TARGET_YEAR,
    version: VERSION,
    purpose: 'TREND_ALIGNED_WITH_GLOBELAND30_2000_2010_2020',
    nodata_code: 0,
    status: 'PROVISIONAL_FULL_REGION_NO_INDEPENDENT_2025_TRUTH'
  });

print('NX_FULL_2025_CANDIDATE_V3_CLASSIFICATION_RETRY_V2');
print('version', VERSION);
print('compute_project', ASSET_ROOT);
print('output_asset_project', ASSET_ROOT);
print('reason', 'WBY_PROJECT_MONTHLY_EECU_95_44_PERCENT_V1_CANCELLED');

Export.image.toAsset({
  image: classificationBundle,
  description: 'nx_full_classification_10m_2025_candidate_v3_v2',
  assetId: ASSET_ROOT +
    '/nx_full_classification_10m_2025_candidate_v3_v2',
  region: ningxia,
  scale: 10,
  crs: 'EPSG:32648',
  pyramidingPolicy: {'.default': 'mode'},
  maxPixels: 1e13
});
Export.image.toAsset({
  image: confidenceOutput,
  description: 'nx_full_classification_confidence_10m_2025_candidate_v3_v2',
  assetId: ASSET_ROOT +
    '/nx_full_classification_confidence_10m_2025_candidate_v3_v2',
  region: ningxia,
  scale: 10,
  crs: 'EPSG:32648',
  pyramidingPolicy: {'.default': 'mean'},
  maxPixels: 1e13
});
