// Run once in an empty database after constraints.cypher. The node and relationship CSV files belong in the Neo4j import directory.

LOAD CSV WITH HEADERS FROM 'file:///nodes_data_resources.csv' AS row
CALL (row) {
  CREATE (n:TEIKG:DataResource)
  SET n.id = row.id,
    n.data_name = row.data_name,
    n.aliases = row.aliases,
    n.data_category = row.data_category
} IN TRANSACTIONS OF 3500 ROWS;

LOAD CSV WITH HEADERS FROM 'file:///nodes_dimensions.csv' AS row
CALL (row) {
  CREATE (n:TEIKG:Dimension)
  SET n.id = row.id,
    n.code = row.code,
    n.name_zh = row.name_zh
} IN TRANSACTIONS OF 3500 ROWS;

LOAD CSV WITH HEADERS FROM 'file:///nodes_documents.csv' AS row
CALL (row) {
  CREATE (n:TEIKG:Document)
  SET n.id = row.id,
    n.year = toInteger(row.year),
    n.primary_ecosystem = row.primary_ecosystem,
    n.regional_fit = row.regional_fit,
    n.total_pages = toInteger(row.total_pages),
    n.title = row.title,
    n.doi = row.doi,
    n.journal = row.journal,
    n.title_source = row.title_source,
    n.doi_source = row.doi_source,
    n.journal_source = row.journal_source
} IN TRANSACTIONS OF 3500 ROWS;

LOAD CSV WITH HEADERS FROM 'file:///nodes_ecosystems.csv' AS row
CALL (row) {
  CREATE (n:TEIKG:Ecosystem)
  SET n.id = row.id,
    n.code = row.code,
    n.name_zh = row.name_zh
} IN TRANSACTIONS OF 3500 ROWS;

LOAD CSV WITH HEADERS FROM 'file:///nodes_evidence.csv' AS row
CALL (row) {
  CREATE (n:TEIKG:Evidence)
  SET n.id = row.id,
    n.document_id = row.document_id,
    n.pdf_page = toInteger(row.pdf_page),
    n.claim_type = row.claim_type,
    n.machine_candidate_score = toFloat(row.machine_candidate_score)
} IN TRANSACTIONS OF 3500 ROWS;

LOAD CSV WITH HEADERS FROM 'file:///nodes_indicators.csv' AS row
CALL (row) {
  CREATE (n:TEIKG:Indicator)
  SET n.id = row.id,
    n.preferred_name = row.preferred_name,
    n.indicator_kind = row.indicator_kind,
    n.dimension_id = row.dimension_id,
    n.polarity = row.polarity,
    n.unit_hint = row.unit_hint,
    n.ecosystem_scope = row.ecosystem_scope,
    n.entity_type = row.entity_type,
    n.aliases = row.aliases,
    n.data_availability_nx = row.data_availability_nx,
    n.complexity = row.complexity
} IN TRANSACTIONS OF 3500 ROWS;

LOAD CSV WITH HEADERS FROM 'file:///nodes_methods.csv' AS row
CALL (row) {
  CREATE (n:TEIKG:Method)
  SET n.id = row.id,
    n.method_name = row.method_name,
    n.aliases = row.aliases,
    n.method_role = row.method_role
} IN TRANSACTIONS OF 3500 ROWS;

LOAD CSV WITH HEADERS FROM 'file:///relationships_evidence_supports_indicator_candidate.csv' AS row
CALL (row) {
  MATCH (a:TEIKG {id: row.source_id}), (b:TEIKG {id: row.target_id})
  CREATE (a)-[r:EVIDENCE_SUPPORTS_INDICATOR_CANDIDATE]->(b)
  SET r.id = row.id,
    r.record_layer = row.record_layer,
    r.evidence_id = row.evidence_id,
    r.document_id = row.document_id,
    r.claim_id = row.claim_id,
    r.claim_type = row.claim_type,
    r.human_review_status = row.human_review_status,
    r.adjudicated_verdict = row.adjudicated_verdict,
    r.claim_entity_type = row.claim_entity_type,
    r.claim_machine_candidate_score = toFloat(row.claim_machine_candidate_score)
} IN TRANSACTIONS OF 3500 ROWS;

LOAD CSV WITH HEADERS FROM 'file:///relationships_evidence_validates_with_metric.csv' AS row
CALL (row) {
  MATCH (a:TEIKG {id: row.source_id}), (b:TEIKG {id: row.target_id})
  CREATE (a)-[r:EVIDENCE_VALIDATES_WITH_METRIC]->(b)
  SET r.id = row.id,
    r.record_layer = row.record_layer,
    r.evidence_id = row.evidence_id,
    r.document_id = row.document_id,
    r.claim_id = row.claim_id,
    r.claim_type = row.claim_type,
    r.human_review_status = row.human_review_status,
    r.adjudicated_verdict = row.adjudicated_verdict,
    r.claim_entity_type = row.claim_entity_type,
    r.claim_machine_candidate_score = toFloat(row.claim_machine_candidate_score)
} IN TRANSACTIONS OF 3500 ROWS;

LOAD CSV WITH HEADERS FROM 'file:///relationships_indicator_cooccurs_with_method.csv' AS row
CALL (row) {
  MATCH (a:TEIKG {id: row.source_id}), (b:TEIKG {id: row.target_id})
  CREATE (a)-[r:INDICATOR_COOCCURS_WITH_METHOD]->(b)
  SET r.id = row.id,
    r.record_layer = row.record_layer,
    r.evidence_id = row.evidence_id,
    r.document_id = row.document_id,
    r.claim_id = row.claim_id
} IN TRANSACTIONS OF 3500 ROWS;

LOAD CSV WITH HEADERS FROM 'file:///relationships_indicator_cooccurs_with_data_resource.csv' AS row
CALL (row) {
  MATCH (a:TEIKG {id: row.source_id}), (b:TEIKG {id: row.target_id})
  CREATE (a)-[r:INDICATOR_COOCCURS_WITH_DATA_RESOURCE]->(b)
  SET r.id = row.id,
    r.record_layer = row.record_layer,
    r.evidence_id = row.evidence_id,
    r.document_id = row.document_id,
    r.claim_id = row.claim_id
} IN TRANSACTIONS OF 3500 ROWS;

LOAD CSV WITH HEADERS FROM 'file:///relationships_has_evidence.csv' AS row
CALL (row) {
  MATCH (a:TEIKG {id: row.source_id}), (b:TEIKG {id: row.target_id})
  CREATE (a)-[r:HAS_EVIDENCE]->(b)
  SET r.id = row.id,
    r.record_layer = row.record_layer
} IN TRANSACTIONS OF 3500 ROWS;

LOAD CSV WITH HEADERS FROM 'file:///relationships_has_primary_ecosystem.csv' AS row
CALL (row) {
  MATCH (a:TEIKG {id: row.source_id}), (b:TEIKG {id: row.target_id})
  CREATE (a)-[r:HAS_PRIMARY_ECOSYSTEM]->(b)
  SET r.id = row.id,
    r.record_layer = row.record_layer
} IN TRANSACTIONS OF 3500 ROWS;

LOAD CSV WITH HEADERS FROM 'file:///relationships_has_dimension.csv' AS row
CALL (row) {
  MATCH (a:TEIKG {id: row.source_id}), (b:TEIKG {id: row.target_id})
  CREATE (a)-[r:HAS_DIMENSION]->(b)
  SET r.id = row.id,
    r.record_layer = row.record_layer
} IN TRANSACTIONS OF 3500 ROWS;

LOAD CSV WITH HEADERS FROM 'file:///relationships_in_lexicon_scope.csv' AS row
CALL (row) {
  MATCH (a:TEIKG {id: row.source_id}), (b:TEIKG {id: row.target_id})
  CREATE (a)-[r:IN_LEXICON_SCOPE]->(b)
  SET r.id = row.id,
    r.record_layer = row.record_layer
} IN TRANSACTIONS OF 3500 ROWS;
