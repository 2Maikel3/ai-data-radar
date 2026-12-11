# Data Model

## 1. Design principles

The data model must support heterogeneous documents,
source traceability, versioning and relationships between
research, models and technologies.

Documents are the central information entity.

## 2. Core entities

### sources

Configured information providers.

Fields:

- id
- name
- source_type
- base_url
- connector_type
- configuration
- polling_interval
- enabled
- last_success_at
- last_cursor
- created_at
- updated_at

### ingestion_runs

Execution history.

Fields:

- id
- source_id
- started_at
- finished_at
- status
- items_discovered
- items_created
- items_updated
- items_skipped
- error_message

### documents

Canonical normalized documents.

Fields:

- id
- title
- abstract
- content_type
- canonical_url
- published_at
- updated_at
- discovered_at
- language
- raw_metadata
- content_hash
- status
- created_at

Initial content types:

- research
- model
- release
- technology
- article

### document_sources

Records where a document was discovered.

Fields:

- id
- document_id
- source_id
- external_id
- source_url
- first_seen_at
- last_seen_at
- source_metadata

### document_identifiers

External identifiers.

Fields:

- id
- document_id
- identifier_type
- identifier_value

Examples:

- DOI
- arXiv ID
- GitHub repository
- Hugging Face repository
- canonical URL

Identifier type and value must be unique together.

### document_versions

Version history.

Fields:

- id
- document_id
- version_identifier
- content_hash
- published_at
- retrieved_at
- metadata

### categories

Technology taxonomy. Defined in code (`intelligence/classification/taxonomy.py`) and upserted by slug.

Fields:

- id
- slug (unique, stable key; names may change)
- name
- parent_id
- description

### document_categories

Many-to-many document classification.

Fields:

- document_id
- category_id
- classification_method
- confidence

`classification_method = "arxiv_category_mapping"` marks deterministic assignments from arXiv subject codes (`intelligence/classification/arxiv_mapping.py`); confidence stays NULL. Re-classification only replaces assignments of that method.

### entities

Technological entities.

Fields:

- id
- name
- entity_type
- canonical_identifier
- description
- metadata

Entity types:

- model_family
- model
- architecture
- framework
- library
- organization
- dataset
- technology

### document_entities

Relationships between documents and entities.

Fields:

- document_id
- entity_id
- relationship_type
- evidence_reference

### ai_analyses

Versioned AI analysis results.

Fields:

- id
- document_id
- analysis_type
- provider
- model_name
- prompt_version
- schema_version
- structured_output
- confidence
- created_at

### analysis_evidence

Evidence supporting generated claims.

Fields:

- id
- analysis_id
- claim_path
- source_reference
- excerpt
- page_number
- evidence_type

### document_relations

Relationships between documents.

Fields:

- id
- source_document_id
- target_document_id
- relation_type
- confidence
- evidence_reference
- created_at

### user_library

Personal saved documents.

Fields:

- id
- document_id
- status
- saved_at
- updated_at

Statuses:

- to_review
- reading
- understood
- implemented
- discarded

### notes

Personal notes.

Fields:

- id
- document_id
- title
- content
- created_at
- updated_at

### tags

Personal tags.

Fields:

- id
- name

### document_tags

Many-to-many tag relationships.

Fields:

- document_id
- tag_id

### jobs

Persistent background tasks.

Fields:

- id
- job_type
- status
- payload
- attempts
- scheduled_at
- started_at
- finished_at
- error_message

### ai_usage

AI usage and cost tracking.

Fields:

- id
- analysis_id
- provider
- model_name
- input_tokens
- output_tokens
- estimated_cost
- currency
- created_at

## 3. Important relationships

- Sources have many ingestion runs.
- Documents have many source observations.
- Documents have many identifiers and versions.
- Documents have many categories.
- Documents can reference many entities.
- Documents can have multiple AI analyses.
- Analyses can have multiple evidence records.
- Documents can relate to other documents.
- Documents can be saved in the personal library.
- Documents can have notes and tags.

## 4. Integrity rules

- Use UUIDs for internal identifiers.
- Use foreign key constraints.
- Preserve source provenance.
- Avoid duplicate external identifiers.
- Keep analysis history.
- Use UTC timestamps internally.
- Use nullable fields for unavailable information.
- Never treat missing data as zero.
- Preserve original source metadata.

## 5. Initial implementation priorities

First:

- sources
- ingestion_runs
- documents
- document_sources
- document_identifiers
- categories
- document_categories

Then:

- entities
- document_entities
- document_versions
- ai_analyses
- analysis_evidence

Later:

- document_relations
- user_library
- notes
- tags
- jobs
- ai_usage

The exact physical schema and indexes will be finalized
during implementation and migration design.

## 6. Content storage

### document_contents

Stores extracted document content separately from canonical metadata.

Fields:

- id
- document_version_id
- content_format
- content_text
- storage_uri
- content_hash
- extraction_status
- retrieved_at

Large content should use local file storage through a storage
abstraction. The database stores metadata and storage references.

The MVP may initially retain abstracts and available metadata
without downloading every full document.

## 7. Additional integrity constraints

- document_identifiers: UNIQUE(identifier_type, identifier_value).
- document_sources: UNIQUE(source_id, external_id).
- document_versions: UNIQUE(document_id, version_identifier).
- document_categories: UNIQUE(document_id, category_id).
- document_tags: UNIQUE(document_id, tag_id).
- document_relations: prevent duplicate equivalent relationships.

Document identifiers must be normalized before persistence.

A source observation must not automatically create a new
canonical document when an existing identifier matches.

## 8. Background job execution

The jobs table must additionally support:

- idempotency_key
- max_attempts
- locked_until
- created_at
- updated_at

Only one worker should claim a write job at a time in the
initial SQLite deployment.

## 9. Configuration and secrets

Source configuration must not contain plaintext API secrets.

Secrets must be referenced through environment variables
or a dedicated secret-management mechanism.

## 10. Implemented physical constraints

The initial SQLAlchemy implementation includes the following additional constraints:

- `document_relations`: UNIQUE(source_document_id, target_document_id, relation_type).
- `document_relations`: source and target documents must be different.
- `user_library`: UNIQUE(document_id) for the initial single-user deployment.
- `user_library`: status restricted to to_review, reading, understood, implemented or discarded.
- `tags`: UNIQUE(name).
- `jobs`: UNIQUE(idempotency_key), allowing NULL values.
- `jobs`: indexes on status, job_type and scheduled_at combinations.
- `ai_usage`: input_tokens and output_tokens must be non-negative.
- `ai_usage`: estimated_cost must be NULL or non-negative.

Foreign keys use RESTRICT deletion behavior to preserve historical records and prevent accidental deletion of referenced data.

ORM relationships are defined in both directions wherever appropriate.

## 11. Initial deployment limitations

- The initial library is designed for one user. Multi-user support will require introducing user identifiers and revising library and ownership constraints.
- SQLite permits multiple NULL values in UNIQUE constraints. Therefore, document source observations without external identifiers require application-level deduplication.
- Background job claiming must be implemented transactionally to ensure that only one worker claims a write job at a time.
- Identifier normalization and canonical document resolution belong to the ingestion and persistence layers, not to database uniqueness constraints alone.
