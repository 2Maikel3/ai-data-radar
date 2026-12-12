"""Benchmark embedding models for question -> document retrieval.

Ground truth is automatic: a local chat model writes, for sampled documents,
one Spanish question that the document answers (without copying its title).
Each retriever then has to find that document among the whole corpus:

* ``vector``  cosine over embeddings of the question as written (Spanish);
* ``bm25``    FTS5 BM25 over English keywords the model extracts (the RAG path);
* ``hybrid``  reciprocal-rank fusion of both.

Metrics: recall@1/5/10 and MRR; plus corpus embedding time and vector size.
The database is read-only here; vectors stay in memory.

    python scripts/benchmark_embeddings.py --models all-minilm nomic-embed-text
"""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.app.core.config import settings
from intelligence.embeddings import vectors
from intelligence.embeddings.service import MAX_TEXT_CHARS, PREFIXES
from intelligence.providers.ollama import OllamaProvider

QUESTION_SCHEMA = {
    "type": "object",
    "properties": {"question": {"type": "string"}},
    "required": ["question"],
}
QUESTION_SYSTEM = (
    "Escribe UNA pregunta en español, natural, que un científico de datos "
    "haría y que este documento responde. No copies el título ni uses sus "
    "palabras exactas más raras: parafrasea el tema. Solo JSON."
)
TOPIC_SYSTEM = (
    "Escribe UNA pregunta en español, natural, que un científico de datos "
    "haría y que este documento responde. NO uses nombres propios, nombres "
    "de modelos o de métodos, siglas, marcas ni números: describe solo el "
    "tema y la idea con palabras generales. Solo JSON."
)
KEYWORDS_SCHEMA = {
    "type": "object",
    "properties": {"keywords": {"type": "array", "items": {"type": "string"}}},
    "required": ["keywords"],
}
KEYWORDS_SYSTEM = (
    "Convierte la pregunta del usuario en 3 a 8 palabras clave de búsqueda "
    "en inglés (términos técnicos, nombres propios, sinónimos útiles). "
    "Responde solo con JSON."
)
TERM = re.compile(r"\w+", re.UNICODE)


def load_corpus(db: str) -> list[dict]:
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    rows = [
        dict(r)
        for r in con.execute(
            "SELECT id, title, content_type, abstract FROM documents ORDER BY id"
        )
    ]
    for row in rows:
        abstract = " ".join((row["abstract"] or "").split())[:MAX_TEXT_CHARS]
        row["text"] = f"{row['title']}\n\n{abstract}".strip()
    return rows


def make_questions(
    corpus: list[dict], count: int, cache: Path, style: str
) -> list[dict]:
    if cache.exists():
        return json.loads(cache.read_text())
    pool = [d for d in corpus if len(d["abstract"] or "") >= 300]
    if style == "topic":  # releases cannot be told apart by topic alone
        pool = [d for d in pool if d["content_type"] == "research"]
    step = max(len(pool) // count, 1)
    sample = pool[::step][:count]
    questions = []
    with OllamaProvider(model_name=settings.summary_model) as chat:
        for doc in sample:
            result = chat.generate_json(
                system=TOPIC_SYSTEM if style == "topic" else QUESTION_SYSTEM,
                prompt=f"Título: {doc['title']}\n\n{doc['text'][:1500]}",
                schema=QUESTION_SCHEMA,
            )
            questions.append({"doc_id": doc["id"], "question": result.data["question"]})
            print("Q:", questions[-1]["question"], flush=True)
        for item in questions:
            item["keywords"] = chat.generate_json(
                system=KEYWORDS_SYSTEM, prompt=item["question"], schema=KEYWORDS_SCHEMA
            ).data["keywords"]
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(questions, ensure_ascii=False, indent=1))
    return questions


def bm25_ranking(con: sqlite3.Connection, keywords: list[str], limit: int) -> list[str]:
    terms = list(dict.fromkeys(t for k in keywords for t in TERM.findall(k)))[:12]
    if not terms:
        return []
    query = " OR ".join(f'"{t}"*' for t in terms)
    rows = con.execute(
        "SELECT doc_id FROM documents_fts WHERE documents_fts MATCH ? "
        "ORDER BY bm25(documents_fts, 0, 5.0, 1.0) LIMIT ?",
        (query, limit),
    )
    return [r[0] for r in rows]


def metrics(ranks: list[int | None]) -> dict:
    n = len(ranks)

    def hit(k):
        return sum(1 for r in ranks if r is not None and r <= k) / n

    return {
        "recall@1": hit(1),
        "recall@5": hit(5),
        "recall@10": hit(10),
        "mrr": sum(1 / r for r in ranks if r) / n,
    }


def rank_of(target: str, ranking: list[str]) -> int | None:
    return ranking.index(target) + 1 if target in ranking else None


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", default="storage/ai_data_radar.db")
    parser.add_argument("--models", nargs="+", required=True)
    parser.add_argument("--questions", type=int, default=40)
    parser.add_argument("--style", choices=["named", "topic"], default="named")
    parser.add_argument("--out", default="storage/benchmarks")
    args = parser.parse_args()

    corpus = load_corpus(args.db)
    out_dir = Path(args.out)
    cache = out_dir / (
        "eval_questions.json" if args.style == "named" else "eval_questions_topic.json"
    )
    questions = make_questions(corpus, args.questions, cache, args.style)
    con = sqlite3.connect(f"file:{args.db}?mode=ro", uri=True)
    # DB ids are stored as 32-char hex strings; keep them as the join key.
    ids = [d["id"] for d in corpus]

    bm25 = {q["doc_id"]: bm25_ranking(con, q["keywords"], 50) for q in questions}
    results: dict = {
        "bm25": metrics([rank_of(q["doc_id"], bm25[q["doc_id"]]) for q in questions])
    }

    with OllamaProvider(model_name=settings.summary_model) as client:
        for model in args.models:
            q_prefix, d_prefix = PREFIXES.get(model.split(":")[0], ("", ""))
            started = time.perf_counter()
            doc_vectors = []
            for i in range(0, len(corpus), 16):
                batch = [d_prefix + d["text"] for d in corpus[i : i + 16]]
                doc_vectors += [
                    vectors.normalize(v) for v in client.embed(batch, model=model)
                ]
            corpus_s = time.perf_counter() - started

            started = time.perf_counter()
            q_vectors = [
                vectors.normalize(
                    client.embed([q_prefix + q["question"]], model=model)[0]
                )
                for q in questions
            ]
            query_ms = (time.perf_counter() - started) / len(questions) * 1000

            vec_ranks, hyb_ranks = [], []
            for q, qv in zip(questions, q_vectors, strict=True):
                ranked = vectors.rank(qv, zip(ids, doc_vectors, strict=True), limit=50)
                vec = [k for k, _ in ranked]
                hyb = [
                    k
                    for k, _ in vectors.reciprocal_rank_fusion([vec, bm25[q["doc_id"]]])
                ]
                vec_ranks.append(rank_of(q["doc_id"], vec))
                hyb_ranks.append(rank_of(q["doc_id"], hyb))
            results[model] = {
                "dimensions": len(doc_vectors[0]),
                "corpus_embed_s": corpus_s,
                "docs_per_s": len(corpus) / corpus_s,
                "query_embed_ms": query_ms,
                "vector": metrics(vec_ranks),
                "hybrid": metrics(hyb_ranks),
            }
            print(model, json.dumps(results[model]), flush=True)
            client._client.post(
                f"{client.base_url}/api/generate",
                json={"model": model, "keep_alive": 0},
            )

    path = out_dir / f"embeddings-{args.style}-{datetime.now(UTC):%Y%m%d-%H%M%S}.json"
    path.write_text(
        json.dumps(
            {"n_docs": len(corpus), "n_questions": len(questions), "results": results},
            indent=1,
        )
    )
    print(json.dumps(results["bm25"]), path)


if __name__ == "__main__":
    main()
