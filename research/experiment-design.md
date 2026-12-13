# Research Experiment Design

## Research Questions
1. **RQ1 (Real-World Effectiveness)**: How well do changed-file heuristics, deterministic AST dependency graphs, historical failure baselines, and supervised ML models predict which tests fail on real open-source source diffs?
2. **RQ2 (Cross-Repository Generalization)**: Do supervised ML models trained on two open-source Python repositories generalize to an unseen third repository (`Leave-One-Repo-Out`)?
3. **RQ3 (Ablations & Signal Value)**: Which pre-execution feature groups (AST graph distance vs. causal test history vs. diff size) contribute to ranking performance on real vs. synthetic commits?
4. **RQ4 (Synthetic-to-Real Gap)**: How do controlled synthetic mutations compare against real commit streams in failure base rate, calibration, and feature importance?

## Experimental Protocol
- **Real Corpus (`data/real_dataset/real_benchmark.jsonl`)**:
  - `77` source-modifying non-merge commits across `real-pluggy` (35), `real-itsdangerous` (30), and `real-click` (12), yielding `12,588` confirmed `(change, test)` pairs (`24` confirmed failures).
- **Splitting Strategies (`backend/swiggy_trace/real_experiments.py`)**:
  1. **Temporal Holdout**: Per-repo chronological split (earliest 65% of commits train, latest 35% test), verifying `max(train.committed_at) <= min(test.committed_at)`.
  2. **Leave-One-Repo-Out (LORO)**: 3 folds where 2 repositories train and the unseen 3rd repository tests.
  3. **5-Fold GroupKFold**: Grouped by `repo_id:commit_sha` so pairs from the same commit never straddle train and validation folds.
- **Evaluation Metrics**: Precision, Recall, F1, PR-AUC (`average_precision_score`), Brier Score, 5-bin calibration table, Confusion Matrix (`tp`, `fp`, `fn`, `tn`), `Precision@K` and `Recall@K` (`K ∈ {3, 5, 10}`).
- **Decision Gate**: Evaluates whether confirmed real failures (`>= 30`) and cross-repo ML PR-AUC justify enabling ML scoring over deterministic AST analysis.
