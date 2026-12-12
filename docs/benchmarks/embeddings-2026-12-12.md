# Embedding model benchmark (2026-12-12)

Goal: pick the local Ollama embedding model for "question → document"
retrieval (the RAG), using efficiency = quality / (time × model weight).

## Method

- Script: `scripts/benchmark_embeddings.py` (DB read-only, vectors in memory).
- Corpus: the 525 documents in the radar (title + first 2000 characters of the
  abstract). Machine: Apple M5, 24 GB.
- Ground truth, generated automatically: `qwen3:4b` writes one Spanish
  question per sampled document that the document answers.
  - **named** set (40 docs, research + releases): questions may mention the
    method, product or version (as real questions often do).
  - **topic** set (40 research docs): questions with no proper names, acronyms
    or numbers, only the idea (hardest for keyword search).
- A retriever must return the source document of each question. Metrics:
  recall@1/5/10 and MRR (mean reciprocal rank) over 40 questions per set.
- Retrievers: `vector` (cosine over the Spanish question as written), `bm25`
  (FTS5 over English keywords that `qwen3:4b` extracts: the keyword path of
  the RAG) and `hybrid` (reciprocal-rank fusion of both).
- Weight = model size on disk as reported by Ollama.

## Results (MRR; higher is better)

| Model | Weight | Dim. | Corpus embed (s) | Query (ms) | Vector named / topic | **Hybrid** named / topic |
|---|---|---|---|---|---|---|
| all-minilm | 45 MB | 384 | 2.4 | 3.6 | 0.44 / 0.30 | 0.84 / 0.69 |
| nomic-embed-text | 274 MB | 768 | 11–15 | 10 | 0.78 / 0.68 | 0.89 / 0.87 |
| bge-m3 | 1.2 GB | 1024 | 28–39 | 21 | 0.95 / 0.98 | 0.97 / 0.99 |
| qwen3-embedding:0.6b | 639 MB | 1024 | 30–41 | 22 | 0.92 / 0.97 | 0.94 / 1.00 |
| *BM25 only (no vectors)* | – | – | – | – | 0.93 (named) / 0.94 (topic) | |

Recall@1 of the hybrid retriever, named / topic: all-minilm 0.78 / 0.58,
nomic 0.85 / 0.83, bge-m3 0.95 / 0.98, qwen3-embedding 0.90 / 1.00.

## Decision

Mean hybrid MRR / (query ms × GB): all-minilm 4.7, nomic 0.31,
qwen3-embedding 0.069, bge-m3 0.038. The formula alone picks all-minilm, but
its quality is far lower (it misses the right document at rank 1 in a quarter
to four tenths of questions), the same trap as with the summarizer. Among models
with MRR ≥ 0.94 on both sets, **qwen3-embedding:0.6b is the default**: equal
quality to bge-m3 (0.97 vs 0.98 mean, within noise) at about half the size, so
1.8× more efficient. Both are multilingual, which matters because the corpus
is English and the questions are Spanish.

Configurable with `EMBEDDING_MODEL` in `.env` (e.g. `bge-m3`). Vectors are
stored per model (`document_embeddings.model_name`), so switching models only
re-embeds; nothing is overwritten. The same `qwen3-embedding` model is what
`pgvector` would store after a Supabase migration (1024 dimensions).

## What the numbers say and do not say

- BM25 alone is already strong on a 525-document corpus (MRR 0.93 / 0.94)
  because LLM-extracted English keywords bridge the language gap. Vectors add
  robustness (hybrid wins or ties in every set) and are what scales to a larger
  corpus and to paraphrased questions; they do not transform quality here.
- Questions are generated from the target document by a model, so they are
  friendlier to it than real questions. 40 questions per set: differences
  below ~0.05 MRR are noise.
- Embedding the corpus takes 30–40 s once; afterwards only new documents.
  Brute-force cosine in pure Python is instant at this size; revisit
  (numpy or pgvector) in the tens of thousands of documents.

Reproduce: `python scripts/benchmark_embeddings.py --style named --models all-minilm nomic-embed-text bge-m3 qwen3-embedding:0.6b`
(then `--style topic`). Questions are cached in `storage/benchmarks/`.
