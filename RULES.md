# Monitoring Rules

I ran all rules on the 999,955 valid debits (`amount > 0`, valid timestamp) left after dropping 1,000 exact duplicates and 45 bad or non-debit rows (15 bad amounts, 10 refunds, 20 bad timestamps; the 15 empty merchant rows were kept) from 1,001,000 rows in `transactions.csv`. Together, Rules 1-4 produce 528 flagged rows (528 flags per 1M debits) and cover 190/190 confirmed fraud labels in `confirmed_fraud.csv`.

## Rule 1: Card-Testing Micro-Debit Burst (12+ <$5 debits in +-30 min)

- **Pattern**: Rapid bursts of tiny debits across digital and micro-charge merchants. I flag once per burst on its first transaction and attach all burst transaction IDs in `related_txn_ids`.
- **Why it matters for Atlas**: Atlas earns no interest on balances, so small-charge dispute and processing costs eat straight into margin, and a burst of unauthorized probes before a big hit disrupts Smart Pay autopay and a member's credit-building ledger.
- **Evidence**: In `labels.py`, 158/190 confirmed fraud rows are <$5 ($0.51-$4.96, median $2.67, 53 users) across 12 merchants, and 157/158 (99.4%) are not on a new device. In `burst.py`, across 48,956 <$5 debits, 0 labeled and 47,903 unlabeled rows sit at +-30 min counts of 1-6, 0 sit at 7-11, and all 158/158 labeled <$5 rows sit at 12-25 alongside 895 unlabeled debits (1,053 total burst rows). I set the cutoff at 12+ in the clean 7-11 gap.
- **Flag count**: 55 flags (covering 1,053 transactions and 158/158 <$5 confirmed fraud labels).
- **False positive tradeoff**: A legitimate user making 12+ tiny app or game purchases inside 30 minutes gets flagged, though the 7-11 gap shows normal users stay at <= 6. Flagging once per burst avoids burning 1,053 analyst reviews.
- **What fraud it lets through**: Slow card testing (< 12 charges in +-30 min), single-probe <$5 checks, or card testing at $5+.

## Rule 2: High-Value Debit on a New Device ($300+ within 24h of user's first use, ignoring pairs first seen in days 1-3)

- **Pattern**: Account takeover or stolen-credential cash-out where a user's first activity on a device is quickly followed by $300+ charges.
- **Why it matters for Atlas**: Limits are underwritten from bank data, so a $300-$1,753 burst on a new device can exhaust a user's limit before Smart Pay autopay settles, hitting either the linked bank account or Atlas's principal with zero interest buffer.
- **Evidence**: In `labels.py`, the 32 >=$5 labels run $330.63-$1,753.17 (median $975.90, 26 users) across 7 resale, electronics, and giftcard merchants; 10/32 (31.2%) are first transactions on a device, and `newdev.py` shows all 32/32 land within 24h of first seeing `(user_id, device_id)`. After I drop pairs first seen in days 1-3 (2026-05-03 to 2026-05-06, leaving 178/3,082 pairs), >=$200 gives 396 flags (32 labels), >=$300 gives 323 flags (32 labels), and >=$500 drops to 200 flags (28 labels). I picked $300+ as the highest cutoff that keeps every label. In `validate.py`, all 184 unlabeled non-shared-device R2 flags (45 users, 45 devices) land at those exact 7 resale merchants (APPLE 32, LUXE ELECTRONICS OUTLET 32, RESELL MARKET 28, GIFTCARDS EXPRESS 26, PREPAID DEPOT 23, JEWELRY WHOLESALE CO 22, BEST BUY 21).
- **Flag count**: 323 flags (covering 32/32 >=$5 confirmed fraud labels).
- **False positive tradeoff**: Legitimate users buying a $300+ item right after switching to a new phone or laptop (APPLE, BEST BUY) get flagged.
- **What fraud it lets through**: New-device fraud in the first 3 days (dropped for cold start), new-device buys under $300 or after 24h, and fraud from an already-used device.

## Rule 3: Multi-Account Shared Device (8+ distinct users on one device, flagged once per user+device on first txn)

- **Pattern**: Coordinated fraud rings or device farms cycling multiple accounts through the same device. I flag once per `(user_id, device_id)` on their first transaction there and include that user's transaction count and total spend on the device.
- **Why it matters for Atlas**: One attacker device tapping multiple bank-backed limits multiplies principal losses quickly on a no-interest card and triggers clustered Smart Pay autopay failures and disputes.
- **Evidence**: In `newdev.py`, 13 devices have 5+ users with a clean split between 6 and 9 users: 6 devices have 5-6 users (409-1,773 txns each, median $15.38-$38.93 at WALMART, GRUBHUB, NETFLIX, AMAZON, WHOLE FOODS), while 7 devices (`d_832817`, `d_847598`, `d_772146`, `d_931250`, `d_985129`, `d_904876`, `d_899055`) have 9-14 users (50-91 txns each, 466 total, median $252.52-$294.08 at LUXE ELECTRONICS OUTLET, JEWELRY WHOLESALE CO, GIFTCARDS EXPRESS, RESELL MARKET, PREPAID DEPOT). I counted distinct users per device instead of transaction count so busy household devices would not fire, and I deduplicated to one flag per `user+device` so analysts review 79 accounts instead of 466 raw transactions.
- **Flag count**: 79 flags (0 confirmed fraud labels; covers 466 total debits on the 7 devices).
- **False positive tradeoff**: A legitimate shared kiosk or large household/office device reaching 8+ Atlas users generates one flag per user.
- **What fraud it lets through**: Smaller rings using 2-7 accounts per device, or rings rotating fresh device IDs per victim.

## Rule 4: Sub-$500 Structuring at Prepaid/Giftcard Merchants ($460 <= amount < $500 at PREPAID DEPOT or GIFTCARDS EXPRESS)

- **Pattern**: Repeated charges clustered just below a $500 limit at prepaid and giftcard cash-out merchants.
- **Why it matters for Atlas**: Prepaid and giftcard liquidity lets a bust-out or compromised user extract near-cash up to their bank-data limit before Smart Pay autopay pulls funds, leaving Atlas with uncollected principal and no interest cushion.
- **Evidence**: In `amounts.py`, PREPAID DEPOT spikes right under $500 with 38 debits in [460, 480) and 64 in [480, 500) (102/215 total debits at that merchant), versus 2 in [440, 460) and 1 in [500, 520). GIFTCARDS EXPRESS has 0 in [460, 480) and 1 in [480, 500). In `validate.py`, 36 users account for the 103 flags, and 30/36 repeat 2-7 times (6 at 1, 13 at 2, 5 at 3, 7 at 4, 3 at 5, 1 at 6, 1 at 7). I have to note this rests almost entirely on one merchant (PREPAID DEPOT, 102/103) and has 0 confirmed fraud labels.
- **Flag count**: 103 flags (0 confirmed fraud labels).
- **False positive tradeoff**: A legitimate user repeatedly buying $460-$499 prepaid or gift cards (for example, staying under a $500 card cap) gets flagged on every charge.
- **What fraud it lets through**: Structuring below $460, charges at $500+, or the same sub-$500 structuring at merchants outside PREPAID DEPOT and GIFTCARDS EXPRESS.

## Rule 5: Daily Spend Spike vs User Median (tested at > 3x, > 5x, and > 10x user median daily spend and > $500, deferred)

- **Pattern**: Sudden single-day spend jumps far above a user's typical daily spend.
- **Why it matters for Atlas**: A sharp daily jump against a bank-data-derived limit can trigger Smart Pay autopay NSF failures or bust-out losses that a no-interest card cannot absorb.
- **Evidence**: I tested this in `spike.py` across 165,387 user-days (999,955 valid debits):
  - > 3x & > $500: 1,755 user-days, 10,047 txns, 668 users, 29 labeled hits (29 >=$5)
  - > 5x & > $500: 786 user-days, 3,773 txns, 399 users, 29 labeled hits (29 >=$5)
  - > 10x & > $500: 273 user-days, 1,229 txns, 166 users, 28 labeled hits (28 >=$5)
- **Flag count**: 0 in `flags.csv` (I deferred it; even > 10x would emit 1,229 txns, and > 5x would emit 3,773).
- **False positive tradeoff**: Legitimate big shopping or travel days blow past the entire ~1,000 analyst budget while catching fewer >=$5 labels (28-29) than Rule 2 (32/32).
- **What fraud it lets through**: Big spend on an already-used device that isn't card testing or prepaid structuring slips through.

## Prioritization

I built rules 1 to 4 and deferred 5. Rules 1 and 2 cover every confirmed fraud case, so they are prioritized. Rule 3 has no labels, but the shared devices split cleanly and buy at the same merchants as the takeovers, and its only one flag per account so its cheap. Rule 4 is weakest, one merchant and no labels, but it's around 100 flags and the pattern is good and sharp. Rule 5 flags <1,200 txns even at tightest and only re-finds rule 2's fraud, so it would spend the analysts' time without giving anything new. Total is 528 flags per 1M, about half the budget. I kept it there instead of relaxing thresholds to fill it, because every extra flag would come from below the natural cutoffs, and I didn't want to do that just to use the entire budget forcibly.