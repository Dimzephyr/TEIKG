// Each statement returns an observed integer and its expected value for this release.

MATCH (n:DataResource) WITH count(n) AS observed RETURN observed, 12 AS expected, 'nodes DataResource' AS test;

MATCH (n:DataResource) WHERE n.id IS NULL OR n.data_name IS NULL OR n.aliases IS NULL OR n.data_category IS NULL WITH count(n) AS observed RETURN observed, 0 AS expected, 'required properties DataResource' AS test;

MATCH (n:Dimension) WITH count(n) AS observed RETURN observed, 11 AS expected, 'nodes Dimension' AS test;

MATCH (n:Dimension) WHERE n.id IS NULL OR n.code IS NULL OR n.name_zh IS NULL WITH count(n) AS observed RETURN observed, 0 AS expected, 'required properties Dimension' AS test;

MATCH (n:Document) WITH count(n) AS observed RETURN observed, 9938 AS expected, 'nodes Document' AS test;

MATCH (n:Document) WHERE n.id IS NULL OR n.year IS NULL OR n.primary_ecosystem IS NULL OR n.regional_fit IS NULL OR n.total_pages IS NULL WITH count(n) AS observed RETURN observed, 0 AS expected, 'required properties Document' AS test;

MATCH (n:Ecosystem) WITH count(n) AS observed RETURN observed, 8 AS expected, 'nodes Ecosystem' AS test;

MATCH (n:Ecosystem) WHERE n.id IS NULL OR n.code IS NULL OR n.name_zh IS NULL WITH count(n) AS observed RETURN observed, 0 AS expected, 'required properties Ecosystem' AS test;

MATCH (n:Evidence) WITH count(n) AS observed RETURN observed, 191302 AS expected, 'nodes Evidence' AS test;

MATCH (n:Evidence) WHERE n.id IS NULL OR n.document_id IS NULL OR n.pdf_page IS NULL OR n.claim_type IS NULL OR n.machine_candidate_score IS NULL WITH count(n) AS observed RETURN observed, 0 AS expected, 'required properties Evidence' AS test;

MATCH (n:Indicator) WITH count(n) AS observed RETURN observed, 63 AS expected, 'nodes Indicator' AS test;

MATCH (n:Indicator) WHERE n.id IS NULL OR n.preferred_name IS NULL OR n.indicator_kind IS NULL OR n.dimension_id IS NULL OR n.polarity IS NULL OR n.unit_hint IS NULL OR n.ecosystem_scope IS NULL OR n.entity_type IS NULL OR n.aliases IS NULL OR n.data_availability_nx IS NULL OR n.complexity IS NULL WITH count(n) AS observed RETURN observed, 0 AS expected, 'required properties Indicator' AS test;

MATCH (n:Method) WITH count(n) AS observed RETURN observed, 18 AS expected, 'nodes Method' AS test;

MATCH (n:Method) WHERE n.id IS NULL OR n.method_name IS NULL OR n.aliases IS NULL OR n.method_role IS NULL WITH count(n) AS observed RETURN observed, 0 AS expected, 'required properties Method' AS test;

MATCH (a:Evidence)-[r:EVIDENCE_SUPPORTS_INDICATOR_CANDIDATE]->(b:Indicator) WITH count(r) AS observed RETURN observed, 210622 AS expected, 'typed EVIDENCE_SUPPORTS_INDICATOR_CANDIDATE' AS test;

MATCH ()-[r:EVIDENCE_SUPPORTS_INDICATOR_CANDIDATE]->() WHERE r.id IS NULL OR r.record_layer IS NULL OR r.evidence_id IS NULL OR r.document_id IS NULL OR r.claim_id IS NULL OR r.claim_type IS NULL OR r.human_review_status IS NULL OR r.claim_entity_type IS NULL OR r.claim_machine_candidate_score IS NULL WITH count(r) AS observed RETURN observed, 0 AS expected, 'required properties EVIDENCE_SUPPORTS_INDICATOR_CANDIDATE' AS test;

MATCH (a:Evidence)-[r:EVIDENCE_VALIDATES_WITH_METRIC]->(b:Indicator) WITH count(r) AS observed RETURN observed, 17999 AS expected, 'typed EVIDENCE_VALIDATES_WITH_METRIC' AS test;

MATCH ()-[r:EVIDENCE_VALIDATES_WITH_METRIC]->() WHERE r.id IS NULL OR r.record_layer IS NULL OR r.evidence_id IS NULL OR r.document_id IS NULL OR r.claim_id IS NULL OR r.claim_type IS NULL OR r.human_review_status IS NULL OR r.claim_entity_type IS NULL OR r.claim_machine_candidate_score IS NULL WITH count(r) AS observed RETURN observed, 0 AS expected, 'required properties EVIDENCE_VALIDATES_WITH_METRIC' AS test;

MATCH (a:Indicator)-[r:INDICATOR_COOCCURS_WITH_METHOD]->(b:Method) WITH count(r) AS observed RETURN observed, 12248 AS expected, 'typed INDICATOR_COOCCURS_WITH_METHOD' AS test;

MATCH ()-[r:INDICATOR_COOCCURS_WITH_METHOD]->() WHERE r.id IS NULL OR r.record_layer IS NULL OR r.evidence_id IS NULL OR r.document_id IS NULL OR r.claim_id IS NULL WITH count(r) AS observed RETURN observed, 0 AS expected, 'required properties INDICATOR_COOCCURS_WITH_METHOD' AS test;

MATCH (a:Indicator)-[r:INDICATOR_COOCCURS_WITH_DATA_RESOURCE]->(b:DataResource) WITH count(r) AS observed RETURN observed, 35408 AS expected, 'typed INDICATOR_COOCCURS_WITH_DATA_RESOURCE' AS test;

MATCH ()-[r:INDICATOR_COOCCURS_WITH_DATA_RESOURCE]->() WHERE r.id IS NULL OR r.record_layer IS NULL OR r.evidence_id IS NULL OR r.document_id IS NULL OR r.claim_id IS NULL WITH count(r) AS observed RETURN observed, 0 AS expected, 'required properties INDICATOR_COOCCURS_WITH_DATA_RESOURCE' AS test;

MATCH (a:Document)-[r:HAS_EVIDENCE]->(b:Evidence) WITH count(r) AS observed RETURN observed, 191302 AS expected, 'typed HAS_EVIDENCE' AS test;

MATCH ()-[r:HAS_EVIDENCE]->() WHERE r.id IS NULL OR r.record_layer IS NULL WITH count(r) AS observed RETURN observed, 0 AS expected, 'required properties HAS_EVIDENCE' AS test;

MATCH (a:Document)-[r:HAS_PRIMARY_ECOSYSTEM]->(b:Ecosystem) WITH count(r) AS observed RETURN observed, 9938 AS expected, 'typed HAS_PRIMARY_ECOSYSTEM' AS test;

MATCH ()-[r:HAS_PRIMARY_ECOSYSTEM]->() WHERE r.id IS NULL OR r.record_layer IS NULL WITH count(r) AS observed RETURN observed, 0 AS expected, 'required properties HAS_PRIMARY_ECOSYSTEM' AS test;

MATCH (a:Indicator)-[r:HAS_DIMENSION]->(b:Dimension) WITH count(r) AS observed RETURN observed, 63 AS expected, 'typed HAS_DIMENSION' AS test;

MATCH ()-[r:HAS_DIMENSION]->() WHERE r.id IS NULL OR r.record_layer IS NULL WITH count(r) AS observed RETURN observed, 0 AS expected, 'required properties HAS_DIMENSION' AS test;

MATCH (a:Indicator)-[r:IN_LEXICON_SCOPE]->(b:Ecosystem) WITH count(r) AS observed RETURN observed, 377 AS expected, 'typed IN_LEXICON_SCOPE' AS test;

MATCH ()-[r:IN_LEXICON_SCOPE]->() WHERE r.id IS NULL OR r.record_layer IS NULL WITH count(r) AS observed RETURN observed, 0 AS expected, 'required properties IN_LEXICON_SCOPE' AS test;

MATCH (n) WITH count(n) AS observed RETURN observed, 201352 AS expected, 'all nodes' AS test;

MATCH ()-[r]->() WITH count(r) AS observed RETURN observed, 477957 AS expected, 'all edges' AS test;

MATCH ()-[r]->() WITH count(DISTINCT r.id) AS observed RETURN observed, 477957 AS expected, 'relation ids' AS test;

MATCH (:Evidence)-[r:EVIDENCE_SUPPORTS_INDICATOR_CANDIDATE|EVIDENCE_VALIDATES_WITH_METRIC]->(:Indicator) WITH count(DISTINCT r.claim_id) AS observed RETURN observed, 228621 AS expected, 'claim id multiplicity' AS test;

MATCH (n:Document)-[:HAS_EVIDENCE]->(:Evidence) WITH count(DISTINCT n) AS observed RETURN observed, 9537 AS expected, 'all distinct papers with evidence' AS test;

MATCH (d:Document)-[:HAS_EVIDENCE]->(e:Evidence) WHERE d.id<>e.document_id OR e.pdf_page<1 OR e.pdf_page>d.total_pages WITH count(e) AS observed RETURN observed, 0 AS expected, 'source page range' AS test;

MATCH (e:Evidence)-[r:EVIDENCE_SUPPORTS_INDICATOR_CANDIDATE|EVIDENCE_VALIDATES_WITH_METRIC]->(:Indicator) WHERE e.id<>r.evidence_id OR e.document_id<>r.document_id OR e.claim_type<>r.claim_type WITH count(r) AS observed RETURN observed, 0 AS expected, 'assertion source page and action' AS test;

MATCH (:Evidence)-[r:EVIDENCE_SUPPORTS_INDICATOR_CANDIDATE]->(:Indicator) WHERE r.claim_type IN ['used','calculated','selected','validated','defined'] WITH count(r) AS observed RETURN observed, 64071 AS expected, 'core5 substantive claims' AS test;

MATCH ()-[r]->() WHERE r.human_review_status="adjudicated" WITH count(r) AS observed RETURN observed, 100 AS expected, 'source-page audits' AS test;

MATCH ()-[r]->() WHERE r.adjudicated_verdict="Exact_Valid" WITH count(r) AS observed RETURN observed, 50 AS expected, 'audit Exact_Valid' AS test;

MATCH ()-[r]->() WHERE r.adjudicated_verdict="Substantive_WrongType" WITH count(r) AS observed RETURN observed, 18 AS expected, 'audit Substantive_WrongType' AS test;

MATCH ()-[r]->() WHERE r.adjudicated_verdict="False_Positive" WITH count(r) AS observed RETURN observed, 32 AS expected, 'audit False_Positive' AS test;

MATCH ()-[r]->() WHERE r.human_review_status="adjudicated" AND r.claim_type="validated" WITH count(r) AS observed RETURN observed, 16 AS expected, 'validation sample' AS test;

MATCH ()-[r]->() WHERE r.adjudicated_verdict="Exact_Valid" AND r.claim_type="validated" WITH count(r) AS observed RETURN observed, 0 AS expected, 'audited validation exact' AS test;

MATCH (k:Ecosystem {id:'river'})<-[:HAS_PRIMARY_ECOSYSTEM]-(d:Document)-[:HAS_EVIDENCE]->(:Evidence)-[r:EVIDENCE_SUPPORTS_INDICATOR_CANDIDATE]->(i:Indicator {id:'IND-H-042'})-[:IN_LEXICON_SCOPE]->(k) WHERE r.claim_type IN ['used','calculated','selected','validated','defined'] WITH count(DISTINCT d) AS observed RETURN observed, 196 AS expected, 'river ecological flow distinct papers' AS test;

MATCH (i:Indicator)-[r:INDICATOR_COOCCURS_WITH_METHOD|INDICATOR_COOCCURS_WITH_DATA_RESOURCE]->() WHERE NOT EXISTS { MATCH (:TEIKG {id:r.evidence_id})-[s:EVIDENCE_SUPPORTS_INDICATOR_CANDIDATE|EVIDENCE_VALIDATES_WITH_METRIC]->(i) WHERE s.claim_id=r.claim_id AND s.document_id=r.document_id } WITH count(r) AS observed RETURN observed, 0 AS expected, 'cooccurrence traceability' AS test;

SHOW CONSTRAINTS YIELD name, type WHERE name STARTS WITH 'teikg_' AND type CONTAINS 'UNIQUENESS'  RETURN count(*) AS observed, 9 AS expected, 'unique constraints' AS test;

SHOW INDEXES YIELD name, state WHERE name STARTS WITH 'teikg_' AND state='ONLINE'  RETURN count(*) AS observed, 11 AS expected, 'online indexes' AS test;

MATCH (d:Document) WHERE d.title IS NOT NULL WITH count(d) AS observed RETURN observed, 8556 AS expected, 'bibliography title' AS test;

MATCH (d:Document) WHERE d.doi IS NOT NULL WITH count(d) AS observed RETURN observed, 9416 AS expected, 'bibliography doi' AS test;

MATCH (d:Document) WHERE d.journal IS NOT NULL WITH count(d) AS observed RETURN observed, 6884 AS expected, 'bibliography journal' AS test;

MATCH (n:DataResource) WHERE any(k IN keys(n) WHERE NOT k IN ["id", "data_name", "aliases", "data_category"]) WITH count(n) AS observed RETURN observed, 0 AS expected, 'undeclared node fields DataResource' AS test;

MATCH (n:Dimension) WHERE any(k IN keys(n) WHERE NOT k IN ["id", "code", "name_zh"]) WITH count(n) AS observed RETURN observed, 0 AS expected, 'undeclared node fields Dimension' AS test;

MATCH (n:Document) WHERE any(k IN keys(n) WHERE NOT k IN ["id", "year", "primary_ecosystem", "regional_fit", "total_pages", "title", "doi", "journal", "title_source", "doi_source", "journal_source"]) WITH count(n) AS observed RETURN observed, 0 AS expected, 'undeclared node fields Document' AS test;

MATCH (n:Ecosystem) WHERE any(k IN keys(n) WHERE NOT k IN ["id", "code", "name_zh"]) WITH count(n) AS observed RETURN observed, 0 AS expected, 'undeclared node fields Ecosystem' AS test;

MATCH (n:Evidence) WHERE any(k IN keys(n) WHERE NOT k IN ["id", "document_id", "pdf_page", "claim_type", "machine_candidate_score"]) WITH count(n) AS observed RETURN observed, 0 AS expected, 'undeclared node fields Evidence' AS test;

MATCH (n:Indicator) WHERE any(k IN keys(n) WHERE NOT k IN ["id", "preferred_name", "indicator_kind", "dimension_id", "polarity", "unit_hint", "ecosystem_scope", "entity_type", "aliases", "data_availability_nx", "complexity"]) WITH count(n) AS observed RETURN observed, 0 AS expected, 'undeclared node fields Indicator' AS test;

MATCH (n:Method) WHERE any(k IN keys(n) WHERE NOT k IN ["id", "method_name", "aliases", "method_role"]) WITH count(n) AS observed RETURN observed, 0 AS expected, 'undeclared node fields Method' AS test;

MATCH ()-[r:EVIDENCE_SUPPORTS_INDICATOR_CANDIDATE]->() WHERE any(k IN keys(r) WHERE NOT k IN ["id", "record_layer", "evidence_id", "document_id", "claim_id", "claim_type", "human_review_status", "adjudicated_verdict", "claim_entity_type", "claim_machine_candidate_score"]) WITH count(r) AS observed RETURN observed, 0 AS expected, 'undeclared relationship fields EVIDENCE_SUPPORTS_INDICATOR_CANDIDATE' AS test;

MATCH ()-[r:EVIDENCE_VALIDATES_WITH_METRIC]->() WHERE any(k IN keys(r) WHERE NOT k IN ["id", "record_layer", "evidence_id", "document_id", "claim_id", "claim_type", "human_review_status", "adjudicated_verdict", "claim_entity_type", "claim_machine_candidate_score"]) WITH count(r) AS observed RETURN observed, 0 AS expected, 'undeclared relationship fields EVIDENCE_VALIDATES_WITH_METRIC' AS test;

MATCH ()-[r:INDICATOR_COOCCURS_WITH_METHOD]->() WHERE any(k IN keys(r) WHERE NOT k IN ["id", "record_layer", "evidence_id", "document_id", "claim_id"]) WITH count(r) AS observed RETURN observed, 0 AS expected, 'undeclared relationship fields INDICATOR_COOCCURS_WITH_METHOD' AS test;

MATCH ()-[r:INDICATOR_COOCCURS_WITH_DATA_RESOURCE]->() WHERE any(k IN keys(r) WHERE NOT k IN ["id", "record_layer", "evidence_id", "document_id", "claim_id"]) WITH count(r) AS observed RETURN observed, 0 AS expected, 'undeclared relationship fields INDICATOR_COOCCURS_WITH_DATA_RESOURCE' AS test;

MATCH ()-[r:HAS_EVIDENCE]->() WHERE any(k IN keys(r) WHERE NOT k IN ["id", "record_layer"]) WITH count(r) AS observed RETURN observed, 0 AS expected, 'undeclared relationship fields HAS_EVIDENCE' AS test;

MATCH ()-[r:HAS_PRIMARY_ECOSYSTEM]->() WHERE any(k IN keys(r) WHERE NOT k IN ["id", "record_layer"]) WITH count(r) AS observed RETURN observed, 0 AS expected, 'undeclared relationship fields HAS_PRIMARY_ECOSYSTEM' AS test;

MATCH ()-[r:HAS_DIMENSION]->() WHERE any(k IN keys(r) WHERE NOT k IN ["id", "record_layer"]) WITH count(r) AS observed RETURN observed, 0 AS expected, 'undeclared relationship fields HAS_DIMENSION' AS test;

MATCH ()-[r:IN_LEXICON_SCOPE]->() WHERE any(k IN keys(r) WHERE NOT k IN ["id", "record_layer"]) WITH count(r) AS observed RETURN observed, 0 AS expected, 'undeclared relationship fields IN_LEXICON_SCOPE' AS test;
