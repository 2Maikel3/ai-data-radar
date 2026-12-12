# Summarization model benchmark (2026-12-12)

Goal: pick the local Ollama model with the best efficiency for summarizing
radar documents, where efficiency = quality / (response time × model weight).

## Method

- Script: `scripts/benchmark_summarizers.py` (read-only on the DB, results in
  `storage/benchmarks/`, which is git-ignored).
- Task: the production prompt and JSON schema from
  `intelligence/summarization/digest.py`, `think=false`, temperature 0.2,
  context 4096.
- Sample: 10 real documents taken in a fixed order (by id) among those with at
  least 300 characters of text: 6 arXiv preprints and 4 GitHub releases.
- Machine: Apple M5, 24 GB RAM.
- Each model starts unloaded. The first call is the cold call (includes model
  load) and is excluded from the warm mean (9 warm calls per model).
- **Time** = mean warm response time per summary. **Weight** = memory of the
  loaded model as reported by Ollama (`/api/ps`).
- **Quality** (1–5) was scored by reading every summary against its source:
  5 = accurate and useful, 3 = correct but vague or with a minor flaw, 1 =
  wrong language or fabricated content. Scoring was done by one reviewer
  (Claude) on only 10 documents, so differences below ~0.5 are noise.
- Automatic checks: valid JSON, Spanish output, at most two sentences, numbers
  in the summary that do not appear in the source text.

## Results

| Model | Weight (GB) | Cold first call (s) | Warm mean (s) | Tokens/s | Valid JSON | Spanish | ≤ 2 sentences | Quality (1–5) | Efficiency Q/(t·GB) |
|---|---|---|---|---|---|---|---|---|---|
| qwen3:1.7b | 1.45 | 1.0 | 1.1 | 90 | 10/10 | 9/10 | 8/10 | 2.7 | 1.69 |
| qwen3:4b | 3.18 | 1.3 | 2.9 | 44 | 10/10 | 10/10 | 9/10 | 3.9 | 0.42 |
| gemma3:4b | 2.33 | 1.8 | 1.9 | 44 | 10/10 | 9/10 | 10/10 | 2.9 | 0.66 |
| qwen3:8b | 5.08 | 2.1 | 4.0 | 24 | 10/10 | 10/10 | 10/10 | 3.7 | 0.18 |

Note: all four models were flagged once for "number not in source"; it is the
same false positive (`2.12` from the title of the PyTorch 2.12.1 release, which
is in the prompt but not in the text body). No model invented a number.

Per-document quality scores (docs in the order of the sample: DriveVerse,
recurrent-attention energy, XGBoost depression, phishing, WISE-GRPO, OTC
medication, pydantic 2.14.4, PyTorch 2.12.1, PyTorch 2.9.0, scikit-learn 1.7.2):

| Model | Scores |
|---|---|
| qwen3:1.7b | 3 3 3 2 1 2 3 3 3 4 |
| qwen3:4b | 4 4 4 4 4 4 3 4 4 4 |
| gemma3:4b | 3 3 3 3 4 3 2 3 1 4 |
| qwen3:8b | 4 3 4 4 4 3 3 4 4 4 |

Notable failures:

- qwen3:1.7b answered in English once (WISE-GRPO), added claims not in the text
  (phishing: "superando modelos propietarios"), and misreported a figure
  (OTC: an "84 %" average accuracy).
- gemma3:4b answered in English once (PyTorch 2.9.0) and mistranslated
  ("embalaje" for packaging).
- qwen3:8b made a small error (eager execution rendered as "ejecución
  diferida") and a typo ("sufiere").

## Decision

The formula alone picks qwen3:1.7b (efficiency 1.69, four times the next), but
its quality is below what is acceptable for a digest: wrong language, invented
claims and misquoted figures. Efficiency is therefore applied **among models
with a quality of at least 3.5 and Spanish in 10 of 10 summaries**:

- qwen3:4b: quality 3.9, efficiency 0.42.
- qwen3:8b: quality 3.7, efficiency 0.18.

**qwen3:4b is the default**: about 2.3× more efficient than qwen3:8b, 30 %
faster, 38 % lighter, and at least as good on this sample (the quality gap
between the two is within noise).

The model is configurable: set `SUMMARY_MODEL` in `.env` (for example
`SUMMARY_MODEL=qwen3:8b`) or pass `--digest-model` / `--model` to the jobs.
Every stored summary records the model that produced it.

## Search does not use a model

Search is a classic engine: SQLite FTS5 with BM25 ranking (title weighted 5×
over the abstract), prefix matching and accent folding. It answers in
milliseconds with no model loaded, so there is nothing to optimize with an LLM.

## Limits of this measurement

- 10 documents and a single scorer; repeat with more documents and a second
  scorer before relying on small differences.
- Releases and preprints only; Hugging Face model cards have no text to
  summarize.
- Times are on this machine with nothing else heavy running.

Reproduce: `python scripts/benchmark_summarizers.py --models qwen3:1.7b qwen3:4b gemma3:4b qwen3:8b`
(Ollama must be running and the models pulled).
