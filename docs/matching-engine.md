# Explainable Matching Engine

The deterministic matching engine (`backend/app/matching/engine.py`) operates without mandatory external LLMs or biometric capture across three modes:
1. **Mode (a)**: Staff description-to-registration identification (`POST /api/v1/staff/registrations/search`).
2. **Mode (b)**: Bidirectional `MissingReport <-> FoundReport` candidate generation (`sync_candidates_for_*`, `POST /api/v1/family/missing/preview-matches`).
3. **Mode (c)**: Public description search (`POST /api/v1/public/missing/search`) restricted strictly to active `public_disclosures`.

## Feature Weights & Explainability
- **Clothing & Physical Description**: `35%` (RapidFuzz `token_set_ratio` + `partial_ratio` blend)
- **Name**: `20%` (RapidFuzz `WRatio` after Unicode `NFKC` + Devanagari/Telugu-to-Latin phonetic normalization)
- **Approximate Age**: `15%` (banded proximity; `>10` years difference triggers `age_mismatch`)
- **Location / Zone**: `15%` (`token_set_ratio` on zone strings)
- **Time Plausibility**: `10%` (chronological plausibility; `found_at < last_seen_at - 24h` triggers `time_order_conflict`)
- **Language**: `5%`

Sparse evidence is penalized via `evidence_coverage` (`0.45 + 0.55 * coverage`). Gender mismatches or severe age/time conflicts cap heuristic scores at `40.0` and set `requires_manual_review = true`. Direct QR tag association boosts candidate rank (`>= 98.0`) while still requiring officer identity verification before handover.

## Synthetic Evaluation Results (Observed in `tests/test_security_and_eval.py`)
Evaluated on 6 multilingual (English/Hindi/Telugu) synthetic missing subjects matched against an 8-subject found pool (6 ground-truth pairs + 2 distractors):
- **Recall@1**: `6/6` (`100%` on synthetic benchmark)
- **Recall@3**: `6/6` (`100%` on synthetic benchmark)
- **High-score False Positives (>= 60.0 on distractors)**: `0`
*(Note: Measured on a controlled synthetic test set; not a clinical/field accuracy claim.)*
