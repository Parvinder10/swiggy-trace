"""Historical change analytics, EDA, class imbalance, and failure-pattern analysis."""

import json
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List

import numpy as np

from swiggy_trace.real_repo_registry import REAL_DATASET_DIR


def compute_historical_eda(
    dataset_path: Path = REAL_DATASET_DIR / "real_benchmark.jsonl",
    provenance_path: Path = REAL_DATASET_DIR / "dataset_provenance.json",
) -> Dict[str, Any]:
    """Compute real-data EDA: churn, commit frequency, AST complexity, dep depth, and failure trends."""
    if not dataset_path.exists():
        return {"available": False, "reason": "real_benchmark.jsonl not found"}

    rows = [json.loads(line) for line in dataset_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    provenance = json.loads(provenance_path.read_text(encoding="utf-8")) if provenance_path.exists() else {}

    # Aggregate unique commits per repo
    commits_by_key: Dict[str, Dict[str, Any]] = {}
    by_repo_rows: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    by_distance: Dict[str, Dict[str, int]] = {
        "distance_1_2": {"total": 0, "failures": 0},
        "distance_3_4": {"total": 0, "failures": 0},
        "distance_5_plus": {"total": 0, "failures": 0},
        "disconnected_99": {"total": 0, "failures": 0},
    }
    const_stats = {"touches_const_1": {"total": 0, "failures": 0}, "touches_const_0": {"total": 0, "failures": 0}}
    durations: List[float] = []

    for r in rows:
        repo_id = r["repo_id"]
        by_repo_rows[repo_id].append(r)
        feats = r["features"]
        lbl = int(r["label_fail"])
        durations.append(float(r.get("duration_ms", 0.0)))

        ckey = f"{repo_id}:{r['commit_sha']}"
        if ckey not in commits_by_key:
            commits_by_key[ckey] = {
                "repo_id": repo_id,
                "commit_index": int(r["commit_index"]),
                "commit_sha": r["commit_sha"][:8],
                "committed_at": r["committed_at"],
                "subject": r["commit_subject"],
                "churn": int(feats["change_lines_added"]) + int(feats["change_lines_deleted"]),
                "files_changed": int(feats["change_files_count"]),
                "symbols_changed": int(feats["change_symbols_count"]),
                "blast_radius": int(feats["cross_service_blast_radius"]),
                "failures": 0,
                "total_tests": 0,
            }
        commits_by_key[ckey]["total_tests"] += 1
        commits_by_key[ckey]["failures"] += lbl

        dist = int(feats["min_dep_distance"])
        if dist <= 2:
            bucket = "distance_1_2"
        elif dist <= 4:
            bucket = "distance_3_4"
        elif dist < 99:
            bucket = "distance_5_plus"
        else:
            bucket = "disconnected_99"
        by_distance[bucket]["total"] += 1
        by_distance[bucket]["failures"] += lbl

        ck = "touches_const_1" if int(feats["diff_touches_constants"]) == 1 else "touches_const_0"
        const_stats[ck]["total"] += 1
        const_stats[ck]["failures"] += lbl

    commit_list = sorted(commits_by_key.values(), key=lambda c: c["committed_at"])
    churns = [c["churn"] for c in commit_list]
    sym_counts = [c["symbols_changed"] for c in commit_list]
    total_pos = sum(int(r["label_fail"]) for r in rows)
    total_neg = len(rows) - total_pos

    repo_summaries: List[Dict[str, Any]] = []
    for rid, rrows in sorted(by_repo_rows.items()):
        rcommits = [c for c in commit_list if c["repo_id"] == rid]
        rpos = sum(int(x["label_fail"]) for x in rrows)
        dates = sorted(c["committed_at"] for c in rcommits)
        repo_summaries.append(
            {
                "repo_id": rid,
                "commits": len(rcommits),
                "pairs": len(rrows),
                "confirmed_failures": rpos,
                "failure_rate_pct": round((rpos / len(rrows)) * 100.0, 3) if rrows else 0.0,
                "mean_churn": round(float(np.mean([c["churn"] for c in rcommits])), 1) if rcommits else 0.0,
                "mean_symbols_changed": round(float(np.mean([c["symbols_changed"] for c in rcommits])), 2) if rcommits else 0.0,
                "commits_with_failures": sum(1 for c in rcommits if c["failures"] > 0),
                "date_span": f"{dates[0][:10]} to {dates[-1][:10]}" if dates else "",
            }
        )

    # Temporal trend in 5 chronological buckets across all 77 commits
    temporal_buckets: List[Dict[str, Any]] = []
    if commit_list:
        chunk_size = max(1, (len(commit_list) + 4) // 5)
        for i in range(0, len(commit_list), chunk_size):
            chunk = commit_list[i : i + chunk_size]
            tot_t = sum(c["total_tests"] for c in chunk)
            tot_f = sum(c["failures"] for c in chunk)
            temporal_buckets.append(
                {
                    "window": f"{chunk[0]['committed_at'][:10]}..{chunk[-1]['committed_at'][:10]}",
                    "commits": len(chunk),
                    "mean_churn": round(float(np.mean([c["churn"] for c in chunk])), 1),
                    "failures": tot_f,
                    "failure_rate_pct": round((tot_f / max(1, tot_t)) * 100.0, 3),
                }
            )

    dep_depth_analysis = {
        k: {
            "total": v["total"],
            "failures": v["failures"],
            "failure_rate_pct": round((v["failures"] / max(1, v["total"])) * 100.0, 3),
        }
        for k, v in by_distance.items()
    }

    return {
        "available": True,
        "dataset_source": "real_oss",
        "total_commits": len(commit_list),
        "total_pairs": len(rows),
        "class_imbalance": {
            "positives": total_pos,
            "negatives": total_neg,
            "positive_rate_pct": round((total_pos / max(1, len(rows))) * 100.0, 3),
            "imbalance_ratio": round(total_neg / max(1, total_pos), 1),
        },
        "churn_summary": {
            "mean": round(float(np.mean(churns)), 1) if churns else 0.0,
            "median": round(float(np.median(churns)), 1) if churns else 0.0,
            "p90": round(float(np.percentile(churns, 90)), 1) if churns else 0.0,
            "max": int(max(churns)) if churns else 0,
            "mean_symbols_per_commit": round(float(np.mean(sym_counts)), 2) if sym_counts else 0.0,
        },
        "duration_summary_ms": {
            "p50": round(float(np.percentile(durations, 50)), 2) if durations else 0.0,
            "p90": round(float(np.percentile(durations, 90)), 2) if durations else 0.0,
            "max": round(float(max(durations)), 2) if durations else 0.0,
        },
        "dependency_depth_failure_rates": dep_depth_analysis,
        "constant_edit_failure_rates": {
            k: {
                "total": v["total"],
                "failures": v["failures"],
                "failure_rate_pct": round((v["failures"] / max(1, v["total"])) * 100.0, 3),
            }
            for k, v in const_stats.items()
        },
        "repository_reliability": repo_summaries,
        "temporal_trend_buckets": temporal_buckets,
        "provenance_excluded_counts": {
            "infra_commits_skipped": sum(
                rr.get("infra_commits_skipped", 0) for rr in provenance.get("repositories", [])
            ),
        },
    }
