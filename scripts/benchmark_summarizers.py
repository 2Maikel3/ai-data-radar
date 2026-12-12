"""Benchmark local Ollama models on the real summarization task.

Uses the production prompt and schema from ``intelligence.summarization.digest``
on a fixed sample of real documents, and records for each model: load time,
warm response time, generation speed, loaded memory and automatic quality
checks (valid JSON, Spanish, <= 2 sentences, no numbers absent from the
source). Summary text is saved so quality can be judged by reading it.

The database is opened read-only. Usage:

    python scripts/benchmark_summarizers.py --models qwen3:8b qwen3:4b
"""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
import statistics
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from intelligence.summarization.digest import (
    MAX_INPUT_CHARS,
    SUMMARY_SCHEMA,
    SYSTEM_PROMPT,
)

BASE_URL = "http://127.0.0.1:11434"
_SPANISH = {" el ", " la ", " de ", " que ", " en ", " los ", " un ", " una ", " se "}
_ENGLISH = {" the ", " of ", " and ", " is ", " that ", " with ", " for "}


def pick_sample(db_path: str, research: int, releases: int) -> list[dict]:
    connection = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row
    rows: list[dict] = []
    for content_type, limit in (("research", research), ("release", releases)):
        rows += [
            dict(row)
            for row in connection.execute(
                "SELECT id, title, content_type, abstract FROM documents "
                "WHERE content_type = ? AND length(abstract) >= 300 "
                "ORDER BY id LIMIT ?",
                (content_type, limit),
            )
        ]
    return rows


def prompt_for(doc: dict) -> str:
    kind = {"research": "preprint de arXiv", "release": "release de software"}[
        doc["content_type"]
    ]
    return f"Tipo: {kind}\nTítulo: {doc['title']}\n\nTexto:\n{doc['abstract'][:MAX_INPUT_CHARS]}"


def chat(client: httpx.Client, model: str, doc: dict) -> dict:
    started = time.perf_counter()
    response = client.post(
        f"{BASE_URL}/api/chat",
        json={
            "model": model,
            "stream": False,
            "think": False,
            "format": SUMMARY_SCHEMA,
            "options": {"temperature": 0.2, "num_ctx": 4096},
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": prompt_for(doc)},
            ],
        },
        timeout=600,
    )
    response.raise_for_status()
    payload = response.json()
    wall = time.perf_counter() - started
    try:
        summary = json.loads(payload["message"]["content"])["summary"]
    except (KeyError, ValueError, TypeError):
        summary = None
    return {
        "wall_s": wall,
        "load_s": payload.get("load_duration", 0) / 1e9,
        "prompt_tokens": payload.get("prompt_eval_count", 0),
        "output_tokens": payload.get("eval_count", 0),
        "gen_tokens_per_s": payload.get("eval_count", 0)
        / max(payload.get("eval_duration", 1) / 1e9, 1e-9),
        "summary": summary,
    }


def checks(summary: str | None, source: str) -> dict:
    if not summary:
        return {"valid": False}
    padded = f" {summary.lower()} "
    spanish = sum(word in padded for word in _SPANISH)
    english = sum(word in padded for word in _ENGLISH)
    sentences = [s for s in re.split(r"(?<=[.!?])\s+", summary.strip()) if s]
    numbers = set(re.findall(r"\d+(?:[.,]\d+)?", summary))
    unknown = sorted(n for n in numbers if n not in source)
    return {
        "valid": True,
        "spanish": spanish > english,
        "sentences": len(sentences),
        "within_two_sentences": len(sentences) <= 2,
        "numbers_not_in_source": unknown,
        "chars": len(summary),
    }


def loaded_memory_gb(client: httpx.Client, model: str) -> float | None:
    for item in client.get(f"{BASE_URL}/api/ps").json().get("models", []):
        if item.get("name") == model:
            return item["size"] / 1e9
    return None


def unload(client: httpx.Client, model: str) -> None:
    client.post(
        f"{BASE_URL}/api/generate", json={"model": model, "keep_alive": 0}, timeout=60
    )
    time.sleep(2)


def benchmark(models: list[str], sample: list[dict]) -> dict:
    results: dict = {}
    with httpx.Client() as client:
        for model in models:
            unload(client, model)
            runs = []
            for index, doc in enumerate(sample):
                run = chat(client, model, doc)
                run["doc_id"] = doc["id"]
                run["cold"] = index == 0
                run["checks"] = checks(run["summary"], doc["abstract"])
                runs.append(run)
                print(
                    f"{model} {index + 1}/{len(sample)} {run['wall_s']:.1f}s",
                    flush=True,
                )
            warm = [r for r in runs if not r["cold"]]
            results[model] = {
                "memory_gb": loaded_memory_gb(client, model),
                "cold_first_call_s": runs[0]["wall_s"],
                "model_load_s": runs[0]["load_s"],
                "warm_mean_s": statistics.mean(r["wall_s"] for r in warm),
                "warm_median_s": statistics.median(r["wall_s"] for r in warm),
                "gen_tokens_per_s": statistics.mean(
                    r["gen_tokens_per_s"] for r in warm
                ),
                "valid_json": sum(r["checks"]["valid"] for r in runs),
                "spanish": sum(bool(r["checks"].get("spanish")) for r in runs),
                "within_two_sentences": sum(
                    bool(r["checks"].get("within_two_sentences")) for r in runs
                ),
                "numbers_not_in_source": sum(
                    len(r["checks"].get("numbers_not_in_source", [])) for r in runs
                ),
                "runs": runs,
            }
            unload(client, model)
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", default="storage/ai_data_radar.db")
    parser.add_argument("--models", nargs="+", required=True)
    parser.add_argument("--research", type=int, default=6)
    parser.add_argument("--releases", type=int, default=4)
    parser.add_argument("--out", default="storage/benchmarks")
    args = parser.parse_args()

    sample = pick_sample(args.db, args.research, args.releases)
    results = benchmark(args.models, sample)

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"summarizers-{datetime.now(UTC):%Y%m%d-%H%M%S}.json"
    path.write_text(
        json.dumps(
            {"sample": sample, "results": results}, ensure_ascii=False, indent=1
        ),
        encoding="utf-8",
    )
    print(path)


if __name__ == "__main__":
    main()
