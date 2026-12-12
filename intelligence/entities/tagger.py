"""Rule-based entity tagging: a user-editable dictionary matched against text.

No AI involved. Matches are whole-word, case-insensitive unless an entry sets
``case_sensitive``. Each match is stored as a ``mentions`` relationship with the
field it was found in (``title`` or ``abstract``) as evidence. Tagging is
idempotent: existing links are never duplicated, and links are never removed
(the document text itself is the evidence, so they stay valid).
"""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from database.models.document import Document
from database.models.document_entity import DocumentEntity
from database.models.entity import Entity

DEFAULT_ENTITIES_PATH = Path("config/entities.toml")
RELATIONSHIP = "mentions"
MAX_TEXT_CHARS = 3000
ENTITY_TYPES = {"model", "library", "company", "technique", "database", "tool"}


class EntitiesConfigError(ValueError):
    """Raised when the entity dictionary is malformed."""


@dataclass(frozen=True, slots=True)
class EntityRule:
    name: str
    entity_type: str
    pattern: re.Pattern[str]

    @property
    def key(self) -> str:
        return self.name.lower()


def parse_rules(data: dict) -> list[EntityRule]:
    rules: list[EntityRule] = []
    seen: set[str] = set()
    for index, entry in enumerate(data.get("entity", [])):
        where = f"entity[{index}]"
        if not isinstance(entry, dict) or not isinstance(entry.get("name"), str):
            raise EntitiesConfigError(f"{where}: 'name' is required")
        kind = entry.get("type")
        if kind not in ENTITY_TYPES:
            raise EntitiesConfigError(
                f"{where}: type must be one of {sorted(ENTITY_TYPES)}"
            )
        name = entry["name"].strip()
        if name.lower() in seen:
            raise EntitiesConfigError(f"{where}: duplicate entity {name}")
        seen.add(name.lower())
        aliases = entry.get("aliases", [])
        if not isinstance(aliases, list) or not all(
            isinstance(a, str) for a in aliases
        ):
            raise EntitiesConfigError(f"{where}: aliases must be a list of strings")
        terms = sorted({name, *aliases}, key=len, reverse=True)
        body = "|".join(re.escape(term) for term in terms if term.strip())
        flags = 0 if entry.get("case_sensitive") else re.IGNORECASE
        pattern = re.compile(rf"(?<![\w-])(?:{body})(?![\w-])", flags)
        rules.append(EntityRule(name, kind, pattern))
    return rules


def load_rules(path: Path = DEFAULT_ENTITIES_PATH) -> list[EntityRule]:
    with path.open("rb") as handle:
        return parse_rules(tomllib.load(handle))


@dataclass(frozen=True, slots=True)
class TaggingStats:
    documents: int
    new_links: int


def match_document(rules: list[EntityRule], title: str, abstract: str | None):
    """Yield ``(rule, field)`` for each rule found, preferring the title."""
    text = (abstract or "")[:MAX_TEXT_CHARS]
    for rule in rules:
        if rule.pattern.search(title):
            yield rule, "title"
        elif text and rule.pattern.search(text):
            yield rule, "abstract"


def tag_documents(session: Session, rules: list[EntityRule]) -> TaggingStats:
    """Link every document to the dictionary entities it mentions. Caller commits."""
    entities = {
        e.canonical_identifier: e
        for e in session.scalars(select(Entity)).all()
        if e.canonical_identifier
    }
    for rule in rules:
        entity = entities.get(rule.key)
        if entity is None:
            entity = Entity(
                name=rule.name,
                entity_type=rule.entity_type,
                canonical_identifier=rule.key,
            )
            session.add(entity)
            entities[rule.key] = entity
        else:
            entity.name, entity.entity_type = rule.name, rule.entity_type
    session.flush()

    existing = {
        (str(d), str(e))
        for d, e in session.execute(
            select(DocumentEntity.document_id, DocumentEntity.entity_id).where(
                DocumentEntity.relationship_type == RELATIONSHIP
            )
        )
    }
    documents = 0
    created = 0
    for doc_id, title, abstract in session.execute(
        select(Document.id, Document.title, Document.abstract)
    ):
        documents += 1
        for rule, field in match_document(rules, title, abstract):
            entity_id = entities[rule.key].id
            if (str(doc_id), str(entity_id)) in existing:
                continue
            session.add(
                DocumentEntity(
                    document_id=doc_id,
                    entity_id=entity_id,
                    relationship_type=RELATIONSHIP,
                    evidence_reference=field,
                )
            )
            created += 1
    session.flush()
    return TaggingStats(documents, created)
