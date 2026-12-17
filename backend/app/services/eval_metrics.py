"""Evaluation metrics: accuracy, macro-F1, retrieval Recall@K/MRR, citation validity, abstention, latency."""

from collections import Counter
from typing import Any

from sklearn.metrics import accuracy_score, f1_score


def compute_benchmark_metrics(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute verification, retrieval, citation, abstention, multilingual, and latency metrics."""
    if not records:
        return {}

    y_true = [r["gold_label"] for r in records]
    y_pred = [r["pred_label"] for r in records]

    acc = float(accuracy_score(y_true, y_pred))
    macro_f1 = float(f1_score(y_true, y_pred, average="macro", zero_division=0))

    # Retrieval Recall@K & MRR over examples that have expected_source_ids
    with_expected = [r for r in records if r.get("expected_source_ids")]
    recall_hits = 0
    mrr_sum = 0.0
    for r in with_expected:
        expected = set(r["expected_source_ids"])
        retrieved = list(r.get("retrieved_source_ids", []))
        if expected & set(retrieved):
            recall_hits += 1
            for rank, sid in enumerate(retrieved, start=1):
                if sid in expected:
                    mrr_sum += 1.0 / rank
                    break

    retrieval_recall = (recall_hits / len(with_expected)) if with_expected else 0.0
    mrr = (mrr_sum / len(with_expected)) if with_expected else 0.0

    # Citation validity: fraction of cited chunk IDs that actually exist in corpus
    total_cited = sum(len(r.get("cited_ids", [])) for r in records)
    valid_cited = sum(int(r.get("valid_cited_count", 0)) for r in records)
    citation_validity = (valid_cited / total_cited) if total_cited > 0 else 1.0

    # Abstention quality on INSUFFICIENT_EVIDENCE gold items
    gold_insufficient = [r for r in records if r["gold_label"] == "INSUFFICIENT_EVIDENCE"]
    correct_abstention = (
        sum(1 for r in gold_insufficient if r["pred_label"] == "INSUFFICIENT_EVIDENCE")
        / len(gold_insufficient)
        if gold_insufficient
        else 0.0
    )
    non_insuff = [r for r in records if r["gold_label"] != "INSUFFICIENT_EVIDENCE"]
    false_abstention = (
        sum(1 for r in non_insuff if r["pred_label"] == "INSUFFICIENT_EVIDENCE") / len(non_insuff)
        if non_insuff
        else 0.0
    )

    # Unsupported answer rate: factual verdict without any valid citation
    factual_verdicts = {"SUPPORTED", "REFUTED_MISLEADING", "MIXED_CONTEXT_DEPENDENT"}
    factual_preds = [r for r in records if r["pred_label"] in factual_verdicts]
    unsupported_rate = (
        sum(1 for r in factual_preds if int(r.get("valid_cited_count", 0)) == 0)
        / len(factual_preds)
        if factual_preds
        else 0.0
    )

    # Per-language accuracy
    by_lang: dict[str, dict[str, float | int]] = {}
    for lang in sorted({r["language"] for r in records}):
        sub = [r for r in records if r["language"] == lang]
        by_lang[lang] = {
            "count": len(sub),
            "accuracy": round(
                float(
                    accuracy_score([x["gold_label"] for x in sub], [x["pred_label"] for x in sub])
                ),
                4,
            ),
            "macro_f1": round(
                float(
                    f1_score(
                        [x["gold_label"] for x in sub],
                        [x["pred_label"] for x in sub],
                        average="macro",
                        zero_division=0,
                    )
                ),
                4,
            ),
        }

    latencies = sorted(float(r.get("latency_ms", 0.0)) for r in records)
    p50 = latencies[len(latencies) // 2]
    p95 = latencies[min(len(latencies) - 1, int(len(latencies) * 0.95))]
    avg_rounds = sum(int(r.get("retrieval_rounds", 0)) for r in records) / len(records)

    failures = Counter(
        f"{r['gold_label']}->{r['pred_label']}"
        for r in records
        if r["gold_label"] != r["pred_label"]
    )

    return {
        "sample_size": len(records),
        "accuracy": round(acc, 4),
        "macro_f1": round(macro_f1, 4),
        "retrieval_recall_at_k": round(retrieval_recall, 4),
        "mrr": round(mrr, 4),
        "citation_validity": round(citation_validity, 4),
        "appropriate_abstention_rate": round(correct_abstention, 4),
        "false_abstention_rate": round(false_abstention, 4),
        "unsupported_answer_rate": round(unsupported_rate, 4),
        "avg_retrieval_rounds": round(avg_rounds, 2),
        "latency_p50_ms": round(p50, 2),
        "latency_p95_ms": round(p95, 2),
        "per_language": by_lang,
        "failure_categories": dict(failures),
    }
