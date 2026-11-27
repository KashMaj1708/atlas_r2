# Transaction Monitoring Subsystem — Report

## 1. Files

| File | Purpose |
| :--- | :--- |
| `eda.py` | Loads `transactions.csv` as `str`, drops exact duplicates (`1,000`), counts bad `amount`/`timestamp`/`merchant_name` rows, normalizes merchants (`normalize_merchant`), joins `confirmed_fraud.csv`, and lists devices used by `5+` users. |
| `labels.py` | Reuses `eda.py` loading/normalization to profile all `190` confirmed fraud transactions and compare `< $5` (`n=158`) vs `>= $5` (`n=32`) by amount quantiles, top normalized merchants, and first-time user+device status. |
| `burst.py` | Reuses `eda.py` loading and exposes `count_within_window`; computes `±30 min` `< $5` debit counts per user across any merchant and prints the `1–25` histogram split labeled vs unlabeled. |
| `newdev.py` | Evaluates Rule 2 (`user+device` first seen after day 3, debits within `24h` at `>= $200`, `>= $300`, `>= $500`) and profiles devices with `5+` users (`users`, `txn_count`, `median_amount`, top 3 merchants). |
| `amounts.py` | Profiles the `7` merchants in `>= $5` confirmed fraud labels and prints debit counts in `$20` buckets from `$400` to `$600`. |
| `spike.py` | Tests Rule 5 candidate (`> 3x`, `> 5x`, `> 10x` user median daily spend and `> $500`). |
| `run.py` | Production batch pipeline implementing Rules 1–4 from `rules.txt`, writing `flags.csv` (one row per flagged transaction with pipe-joined `rules` and analyst-readable `reason` strings) and printing per-rule counts, total flags, flags per 1M debits, label coverage, and runtime. |
| `validate.py` | Reads `flags.csv`, `transactions.csv`, and `confirmed_fraud.csv` to audit unlabeled non-shared-device `R2` flags and `R4` per-user repetition and merchant concentration. |
| `flags.csv` | Output file (`txn_id,user_id,timestamp,amount,rules,reason`), `528` flagged rows (`529` lines including header). |
| `rules.txt`, `notes.txt` | Rule definitions and working analysis notes. |
| `ai_transcript.md` | Conversation transcript log. |

## 2. How to Run

**Environment**: Python 3.10+ with `pandas` (`2.1.3` verified) and `numpy`.

Run the main pipeline and validation from the repository root:

```bash
python run.py
python validate.py
```

Run any exploratory script individually if needed:

```bash
python eda.py
python labels.py
python burst.py
python newdev.py
python amounts.py
python spike.py
```

## 3. Results

### Data Quality & Cleaning (`eda.py`, `run.py`)
- **Raw rows**: `1,001,000` (`1,000` exact duplicates dropped → `1,000,000` unique rows).
- **Bad / non-debit rows dropped**: `60` total (`15` empty/unparseable amounts, `10` negative/credit amounts `<= 0`, `20` invalid timestamps, `15` empty merchants; some overlap), leaving **`999,955` valid debits** across `2,000` users.
- **Merchant normalization**: Reduces `134,586` unique raw merchant strings to `474` normalized names.

### Exploratory Rule Grounding
- **Confirmed Fraud Labels (`labels.py`, `n=190`, `79` users)**:
  - `< $5` (`n=158`, `53` users): `$0.51–$4.96` (median `$2.67`), concentrated in `12` digital/micro-charge merchants; only `1/158` (`0.6%`) is the user's first transaction on that device.
  - `>= $5` (`n=32`, `26` users): `$330.63–$1,753.17` (median `$975.90`), concentrated in `7` resale/electronics/giftcard merchants (`BEST BUY`, `LUXE ELECTRONICS OUTLET`, `JEWELRY WHOLESALE CO`, `APPLE`, `RESELL MARKET`, `PREPAID DEPOT`, `GIFTCARDS EXPRESS`); `10/32` (`31.2%`) are first transactions on a device.
- **Rule 1 (`burst.py`)**: Out of `48,956` `< $5` debits, `0` labeled and `47,903` unlabeled have `±30 min` burst count `1–6`, `0` sit at `7–11`, and all `158/158` labeled `< $5` debits sit at `12–25` alongside `895` unlabeled transactions (`1,053` total burst debits). Flagging once per burst captures all `158` card-testing labels in `55` flags.
- **Rule 2 (`newdev.py`)**: Excluding `(user_id, device_id)` pairs first seen in the first `3` days (`2026-05-03T00:00:28Z` to `2026-05-06T00:00:28Z`), `178` of `3,082` pairs are new (`610` debits within `24h`). At `>= $300`, `323` debits across `107` users are flagged, covering `32/32` `>= $5` labels.
- **Rule 3 (`newdev.py`)**: `13` devices have `5+` users, splitting cleanly into `7` devices with `9–14` users (`466` debits, median `$252.52–$294.08`, resale/giftcard merchants) vs `6` household-like devices with `5–6` users (`409–1,773` debits, median `$15.38–$38.93`, everyday merchants). Flagging once per `(user_id, device_id)` on devices with `8+` users reduces `466` raw debits to `79` flags.
- **Rule 4 (`amounts.py`)**: `PREPAID DEPOT` spikes just under `$500` (`38` debits in `[460, 480)` and `64` in `[480, 500)`, vs `2` in `[440, 460)` and `1` in `[500, 520)`), while `GIFTCARDS EXPRESS` has `1` debit in `[480, 500)`.
- **Rule 5 (`spike.py`, deferred)**: `> 5x` median daily spend & `> $500` flags `3,773` txns (`786` user-days, `29` labeled hits); `> 10x` flags `1,229` txns (`273` user-days, `28` labeled hits) — deferred because it exceeds the `~1,000` flag budget while covering fewer `>= $5` labels than Rule 2.

### Final Pipeline Run (`run.py`)
- **Runtime**: `15.43s` for `1,001,000` raw rows (`999,955` valid debits).
- **Flag counts & budget**:
  - `R1`: `55` flagged rows (`1,053` burst txns covered)
  - `R2`: `323` flagged rows
  - `R3`: `79` flagged rows (first txn per user+device on `8+`-user devices)
  - `R4`: `103` flagged rows
  - **Total flagged rows**: **`528`** (`528` flags per 1M valid debits — within the `~1,000` analyst review budget).
- **Confirmed fraud coverage (`190` labels)**:
  - `R1` (txns inside burst): `158`
  - `R2`: `32`
  - `R3`: `0`
  - `R4`: `0`
  - **Total unique covered**: **`190 / 190` (`100%`)**.

### Validation (`validate.py`)
- **Unlabeled, non-shared-device `R2` flags** (excluding `confirmed_fraud.csv` and `8+`-user devices):
  - `184` flags across `45` users and `45` devices (out of `323` total `R2` flags).
  - Every one of those `184` flags lands at the `7` high-value resale/giftcard merchants (`APPLE`: `32`, `LUXE ELECTRONICS OUTLET`: `32`, `RESELL MARKET`: `28`, `GIFTCARDS EXPRESS`: `26`, `PREPAID DEPOT`: `23`, `JEWELRY WHOLESALE CO`: `22`, `BEST BUY`: `21`), indicating consistent un-disputed account-takeover/resale activity rather than benign noise.
- **`R4` flags (`103` flags across `36` users)**:
  - Per-user histogram: `1` flag (`6` users), `2` flags (`13` users), `3` flags (`5` users), `4` flags (`7` users), `5` flags (`3` users), `6` flags (`1` user), `7` flags (`1` user) — `30/36` users repeat `2–7` times.
  - Merchants: `PREPAID DEPOT` (`102`), `GIFTCARDS EXPRESS` (`1`).

## 4. Open Issues

1. **Incomplete & biased ground-truth labels**: `confirmed_fraud.csv` contains only `190` disputed transactions and has `0` labels on `R3` (shared `8+`-user devices) and `0` labels on `R4` (`$460–$499` structuring). Validation relies on merchant/behavioral coherence (`validate.py`) rather than label recall alone.
2. **Rule 2 cold-start blind spot**: Ignoring `(user_id, device_id)` pairs first seen during the first `3` days prevents dataset-start false positives, but misses any genuine new-device fraud during days `1–3`.
3. **Rule 4 single-merchant concentration**: `102` of `103` `R4` flags occur at `PREPAID DEPOT` (`1` at `GIFTCARDS EXPRESS`). While total volume (`528` flags per 1M) now fits comfortably inside the `~1,000` budget even with `R4` enabled, `R4` remains narrow and threshold-sensitive if structuring shifts above/below `$460–$499.99`.
4. **Excluded malformed/non-debit records**: `60` bad rows (`15` unparseable amounts, `10` negative/credit amounts, `20` invalid timestamps, `15` empty merchants) and `1,000` exact duplicates are dropped prior to rule scoring.
