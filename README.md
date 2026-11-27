# Transaction Monitoring Subsystem

## What I Built

I built a rule-based transaction monitoring pipeline (`run.py`) that ingests `transactions.csv`, cleans malformed and non-debit rows, evaluates Rules 1-4 from `RULES.md`, and writes one row per flagged transaction to `flags.csv` with pipe-joined rule IDs, analyst-readable reasons, and `related_txn_ids` for R1 card-testing bursts.

## How to Run

Requires Python 3.10+ with `pandas` and `numpy` installed. From the repo root:

```bash
python run.py
```

`run.py` takes ~15s (`16.07s` on the last run) to process 1,001,000 rows, writes `flags.csv` (`txn_id,user_id,timestamp,amount,rules,reason,related_txn_ids`, with pipe-joined burst transaction IDs on R1 rows and empty on others), and prints per-rule counts, total flags, flags per 1M debits, confirmed fraud coverage, and runtime.

To run the post-flag audit checks on R2 and R4:

```bash
python validate.py
```
(I included transactions.csv in the repo for ease of running, since its small.)
## Data Cleaning Choices

- **Load as strings**: I loaded `transactions.csv` with `dtype=str, keep_default_na=False` so IDs and raw amounts never silently coerce before validation.
- **Deduplicate**: Dropped 1,000 exact duplicate rows, leaving 1,000,000 unique rows.
- **Drop bad/non-debit rows**: Dropped 45 rows before rule scoring: 15 unparseable/empty amounts, 10 refunds/negative amounts (`<= 0`), and 20 invalid timestamps, leaving 999,955 valid debits.
- **Keep empty merchants**: Kept the 15 rows with blank `merchant_name` in the valid debit base so an empty merchant string would not hide a burst or new-device transaction.
- **Duplicate end-of-month timestamps**: 17 user bursts share one identical 2026-07-31 23:00 timestamp; I left them as-is and noted it.
- **Merchant normalization**: Uppercased `merchant_name` and stripped digits, `#`, and punctuation (`normalize_merchant` in `eda.py`), collapsing 134,586 raw strings to 474 normalized names.

## Results and Flag Rate vs ~1,000 per 1M Budget

- `R1` (12+ <$5 debits in +-30 min, one flag per burst): 55 flags (covering 1,053 burst transactions).
- `R2` ($300+ debit within 24h of first use on a device, after day 3): 323 flags.
- `R3` (8+ distinct users on a device, one flag per user+device on first txn): 79 flags (covering 466 transactions on 7 shared devices).
- `R4` ($460-$499.99 at PREPAID DEPOT or GIFTCARDS EXPRESS): 103 flags.
- **Total**: 528 flagged rows in `flags.csv`, or 528 flags per 1M valid debits. I stopped at about half the ~1,000 per 1M budget on purpose instead of loosening cutoffs just to fill it. Multi-rule hits are combined onto one row so analysts never review the same transaction twice.
- **Deduplicated R1 and R3**: Flagged once per burst for R1 (55 vs 1,053 rows, keeping full burst IDs in `related_txn_ids`) and once per user+device for R3 (79 vs 466 rows) so analysts work each case once.
- **What I knowingly let through**: Slow card testing under 12 charges in +-30 min, takeovers under $300 or after 24h or in days 1-3, rings under 8 accounts, and structuring at other merchants (details in `RULES.md`).

## How `confirmed_fraud.csv` Was Used (and Its Limits)

I used the 190 disputed transactions in `confirmed_fraud.csv` to profile fraud shapes (`labels.py`), check threshold gaps (`burst.py`, `newdev.py`, `spike.py`), and verify coverage (`run.py`).

- **What it tells us**: Checking `txn_id` and `related_txn_ids` together finds 190/190 confirmed fraud labels (158 in R1 bursts, 32 in R2). A join on `txn_id` alone only finds 42/190 (10/158 for R1, 32/32 for R2) because R1 emits one row per burst.
- **What it doesn't tell us**: Dispute labels are incomplete and biased toward fraud customers notice. R3 and R4 have 0 labels, so label recall cannot measure precision on R3, R4, the 895 unlabeled R1 burst transactions, or the 184 unlabeled non-shared-device R2 flags. In `validate.py`, all 184 unlabeled non-shared-device R2 flags land at the exact same 7 resale merchants as the labeled takeovers, and 30/36 R4 users repeat 2-7 times, which supports those rules without label proof. Thresholds were placed in natural gaps (`burst.py`, `newdev.py`) rather than tuned to individual rows, though 190 labels is still an in-sample check.

## What I Cut and Why

- **Deferred Rule 5 (daily spend spike vs user median)**: Even at >10x median & >$500 it flags 1,229 transactions (over the ~1,000 budget), and at >5x it flags 3,773, while finding fewer `>=$5` labels (28-29) than Rule 2 already gets in 323 flags.
- **Ignored days 1-3 for Rule 2**: Excluded `(user_id, device_id)` pairs first seen in the first 72 hours (`2026-05-03` to `2026-05-06`) because every device looks new at the start of a 90-day export.
- **Out-of-scope polish**: Skipped ML, streaming infra, and a full test suite to stay within the timebox, verifying behavior via `validate.py` and the explore scripts instead.

## What I'd Do With More Time

- Seed `(user_id, device_id)` first-seen history from before day 1 so Rule 2 does not have a 3-day cold-start blind spot.
- Collect analyst disposition and chargeback outcomes on R3, R4, and the 184 unlabeled R2 flags to measure true precision.
- Monitor whether sub-$500 structuring spreads beyond PREPAID DEPOT or shifts thresholds, and consider requiring repeat velocity on R4 (30/36 users hit it 2-7 times).
- Add unit tests for `normalize_merchant`, `count_within_window`, burst grouping, and malformed input rows.

## File Map

- Explore scripts: `eda.py`, `labels.py`, `burst.py`, `newdev.py`, `amounts.py`, `spike.py`
- Pipeline and validation: `run.py`, `validate.py`, `flags.csv`
- Docs and notes: `RULES.md`, `notes.txt`, `ai_transcript.md`
- Working files: `rules.txt` (first rough rule list), `REPORT.md` (Gemini's stage reports), `*_out.txt` (saved output of each explore script: eda, labels, burst, newdev, amounts, spike, validate)
## How I used AI

Gemini (Antigravity) wrote most of the code. I read the data and asked it to build and run scripts via detailed prompts, planned every step and reviewed every script and doc. I manually typed the lines where a bug might be present (esp for the rules) but still run- the burst split, the new-device window, distinct users per device, the $460-499 boundary and the flag rate. Things I caught- the flag rate print assumed a fraction, rule 3 spent half the budget on raw txns, a txn_id join showed 42/190 labels until I added related_txn_ids, and the rules doc miscounted dropped rows and had the $300 logic backwards. 
notes.txt documents my entire journey and ai_transcript.md has the entire conversation with gemini logged, please review them.
