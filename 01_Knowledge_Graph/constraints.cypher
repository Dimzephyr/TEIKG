// Create the common node key, typed relationship keys, and lookup indexes on an empty database.

CREATE CONSTRAINT teikg_node_id IF NOT EXISTS FOR (n:TEIKG) REQUIRE n.id IS UNIQUE;

CREATE INDEX teikg_document_doi IF NOT EXISTS FOR (n:Document) ON (n.doi);

CREATE INDEX teikg_evidence_document IF NOT EXISTS FOR (n:Evidence) ON (n.document_id);

CREATE CONSTRAINT teikg_evidence_supports_indicator_candidate_id IF NOT EXISTS FOR ()-[r:EVIDENCE_SUPPORTS_INDICATOR_CANDIDATE]-() REQUIRE r.id IS UNIQUE;

CREATE CONSTRAINT teikg_evidence_validates_with_metric_id IF NOT EXISTS FOR ()-[r:EVIDENCE_VALIDATES_WITH_METRIC]-() REQUIRE r.id IS UNIQUE;

CREATE CONSTRAINT teikg_indicator_cooccurs_with_method_id IF NOT EXISTS FOR ()-[r:INDICATOR_COOCCURS_WITH_METHOD]-() REQUIRE r.id IS UNIQUE;

CREATE CONSTRAINT teikg_indicator_cooccurs_with_data_resource_id IF NOT EXISTS FOR ()-[r:INDICATOR_COOCCURS_WITH_DATA_RESOURCE]-() REQUIRE r.id IS UNIQUE;

CREATE CONSTRAINT teikg_has_evidence_id IF NOT EXISTS FOR ()-[r:HAS_EVIDENCE]-() REQUIRE r.id IS UNIQUE;

CREATE CONSTRAINT teikg_has_primary_ecosystem_id IF NOT EXISTS FOR ()-[r:HAS_PRIMARY_ECOSYSTEM]-() REQUIRE r.id IS UNIQUE;

CREATE CONSTRAINT teikg_has_dimension_id IF NOT EXISTS FOR ()-[r:HAS_DIMENSION]-() REQUIRE r.id IS UNIQUE;

CREATE CONSTRAINT teikg_in_lexicon_scope_id IF NOT EXISTS FOR ()-[r:IN_LEXICON_SCOPE]-() REQUIRE r.id IS UNIQUE;
