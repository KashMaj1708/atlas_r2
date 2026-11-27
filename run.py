"""Rule-based transaction monitoring pipeline (rules 1-4) outputting flags.csv."""

import time
import pandas as pd

from burst import WINDOW_SECONDS, count_within_window
from eda import DATA_DIR, load_transactions, normalize_merchant


def main() -> None:
    t0 = time.perf_counter()

    raw_df, raw_count, dupes_dropped = load_transactions(DATA_DIR / "transactions.csv")
    raw_df["amount_num"] = pd.to_numeric(raw_df["amount"], errors="coerce")
    raw_df["ts_dt"] = pd.to_datetime(
        raw_df["timestamp"], format="ISO8601", errors="coerce", utc=True
    )
    raw_df["merchant_norm"] = normalize_merchant(raw_df["merchant_name"])

    # Drop bad timestamp/amount rows and keep debits only (amount > 0)
    d = raw_df[raw_df["ts_dt"].notna() & raw_df["amount_num"].gt(0)].copy()

    # --- Rule 1: 12+ <$5 debits in +-30 min, one flag per burst on its first txn ---
    small = d[d["amount_num"] < 5.0].sort_values(["user_id", "ts_dt", "txn_id"]).copy()
    small["burst_count_30m"] = count_within_window(small, WINDOW_SECONDS)
    r1_rows = small[small["burst_count_30m"] >= 12].copy()
    b = r1_rows.sort_values(["user_id", "ts_dt", "txn_id"]).copy()
    # TODO: r1 burst start (b = r1 rows sorted by user,ts)
    b["is_burst_start"] = (b["user_id"] != b["user_id"].shift()) | (b["ts_dt"] - b["ts_dt"].shift() > pd.Timedelta(minutes=30))

    r1_flagged = b[b["is_burst_start"]].copy()
    r1_flagged_ids = set(r1_flagged["txn_id"])
    r1_covered_ids = set(b["txn_id"])

    b["burst_id"] = b["is_burst_start"].cumsum()
    r1_burst_stats = (
        b.groupby("burst_id")
        .agg(
            burst_start_txn=("txn_id", "first"),
            burst_size=("txn_id", "count"),
            burst_start_ts=("ts_dt", "min"),
            burst_end_ts=("ts_dt", "max"),
            distinct_merchants=("merchant_norm", "nunique"),
            related_txn_ids=("txn_id", "|".join),
        )
        .set_index("burst_start_txn")
        .to_dict("index")
    )

    # --- Rule 2: $300+ debit within 24h of user+device first seen (after day 3) ---
    d["first_seen"] = d.groupby(["user_id", "device_id"])["ts_dt"].transform("min")
    day3 = d["ts_dt"].min() + pd.Timedelta(days=3)
    # TODO: r2 mask (d has first_seen per user+device,day3 = data start + 3 days)
    r2_mask = (d["first_seen"] > day3) & (d["ts_dt"] - d["first_seen"] <= pd.Timedelta(hours=24)) & (d["amount_num"] >= 300)
    r2_flagged_ids = set(d.loc[r2_mask, "txn_id"])

    # --- Rule 3: one flag per user+device (on first txn) for devices used by 8+ users ---
    # TODO: r3 device user count
    dev_user_counts = d.groupby("device_id")["user_id"].transform("nunique")
    first_user_dev_txns = set(
        d.sort_values(["user_id", "device_id", "ts_dt", "txn_id"])
        .drop_duplicates(subset=["user_id", "device_id"], keep="first")["txn_id"]
    )
    r3_mask = (dev_user_counts >= 8) & d["txn_id"].isin(first_user_dev_txns)
    d["dev_user_count"] = dev_user_counts
    d["user_dev_txn_count"] = d.groupby(["user_id", "device_id"])["txn_id"].transform(
        "count"
    )
    d["user_dev_total_amt"] = d.groupby(["user_id", "device_id"])[
        "amount_num"
    ].transform("sum")
    r3_flagged_ids = set(d.loc[r3_mask, "txn_id"])

    # --- Rule 4: $460-$499 debits at PREPAID DEPOT and GIFTCARDS EXPRESS ---
    m4 = d["merchant_norm"].isin(["PREPAID DEPOT", "GIFTCARDS EXPRESS"])
    # TODO: r4 amount filter (m4)
    r4_mask = m4 & (d["amount_num"] >= 460) & (d["amount_num"] < 500)
    r4_flagged_ids = set(d.loc[r4_mask, "txn_id"])

    # Combine flagged transactions (one row per txn)
    any_flagged_mask = (
        d["txn_id"].isin(r1_flagged_ids) | r2_mask | r3_mask | r4_mask
    )
    flagged_df = d[any_flagged_mask].sort_values(["timestamp", "txn_id"]).copy()

    rows_out = []
    for row in flagged_df.itertuples(index=False):
        fired_rules = []
        reasons = []
        related_txn_ids = ""

        if row.txn_id in r1_flagged_ids:
            stats = r1_burst_stats[row.txn_id]
            span_min = (
                stats["burst_end_ts"] - stats["burst_start_ts"]
            ).total_seconds() / 60.0
            fired_rules.append("R1")
            reasons.append(
                f"R1: {int(stats['burst_size'])} <$5 debits over {span_min:.1f}m "
                f"across {int(stats['distinct_merchants'])} distinct merchants "
                f"(burst start ${row.amount_num:.2f} at {row.merchant_norm})"
            )
            related_txn_ids = stats["related_txn_ids"]

        if row.txn_id in r2_flagged_ids:
            hrs = (row.ts_dt - row.first_seen).total_seconds() / 3600.0
            fired_rules.append("R2")
            if row.ts_dt == row.first_seen:
                reasons.append(
                    f"R2: ${row.amount_num:.2f} debit at {row.merchant_norm} "
                    f"on user's first use of device {row.device_id}"
                )
            else:
                reasons.append(
                    f"R2: ${row.amount_num:.2f} debit at {row.merchant_norm} "
                    f"{hrs:.1f}h after user's first use of device {row.device_id} "
                    f"({row.first_seen.strftime('%Y-%m-%dT%H:%M:%SZ')})"
                )

        if row.txn_id in r3_flagged_ids:
            fired_rules.append("R3")
            reasons.append(
                f"R3: device {row.device_id} used by {int(row.dev_user_count)} users; "
                f"user's first txn on device ({int(row.user_dev_txn_count)} txns, "
                f"${row.user_dev_total_amt:,.2f} total on device; "
                f"first txn ${row.amount_num:.2f} at {row.merchant_norm})"
            )

        if row.txn_id in r4_flagged_ids:
            fired_rules.append("R4")
            reasons.append(
                f"R4: ${row.amount_num:.2f} debit in $460-$499 range at {row.merchant_norm}"
            )

        rows_out.append(
            {
                "txn_id": row.txn_id,
                "user_id": row.user_id,
                "timestamp": row.timestamp,
                "amount": row.amount,
                "rules": "|".join(fired_rules),
                "reason": "; ".join(reasons),
                "related_txn_ids": related_txn_ids,
            }
        )

    flags_cols = [
        "txn_id",
        "user_id",
        "timestamp",
        "amount",
        "rules",
        "reason",
        "related_txn_ids",
    ]
    flags_df = pd.DataFrame(rows_out, columns=flags_cols)
    flags_path = DATA_DIR / "flags.csv"
    flags_df.to_csv(flags_path, index=False)

    total_flagged = len(flags_df)
    # TODO: flag rate
    flag_rate = total_flagged / len(d) * 1_000_000

    fraud_df = pd.read_csv(
        DATA_DIR / "confirmed_fraud.csv", dtype=str, keep_default_na=False
    ).drop_duplicates()
    fraud_ids = set(fraud_df["txn_id"])

    r1_labeled = len(fraud_ids & r1_covered_ids)
    r2_labeled = len(fraud_ids & r2_flagged_ids)
    r3_labeled = len(fraud_ids & r3_flagged_ids)
    r4_labeled = len(fraud_ids & r4_flagged_ids)
    all_covered_ids = r1_covered_ids | r2_flagged_ids | r3_flagged_ids | r4_flagged_ids
    total_labeled_covered = len(fraud_ids & all_covered_ids)

    elapsed = time.perf_counter() - t0

    print("=== Pipeline Summary ===")
    print(f"Raw rows:              {raw_count} (dupes dropped: {dupes_dropped})")
    print(f"Valid debits (d):      {len(d)}")
    print(f"R1 flagged rows:       {len(r1_flagged_ids)} (burst txns covered: {len(r1_covered_ids)})")
    print(f"R2 flagged rows:       {len(r2_flagged_ids)}")
    print(f"R3 flagged rows:       {len(r3_flagged_ids)}")
    print(f"R4 flagged rows:       {len(r4_flagged_ids)}")
    print(f"Total flagged rows:    {total_flagged}")
    #print(f"Flag rate:             {flag_rate:.6f} ({flag_rate * 100:.4f}%)")
    #it had assumed a frac
    print(f"Flags per 1M:          {flag_rate:.0f}")
    print()
    print("=== Labeled Txns Covered per Rule (out of {0}) ===".format(len(fraud_ids)))
    print(f"R1 (txns in burst):    {r1_labeled}")
    print(f"R2:                    {r2_labeled}")
    print(f"R3:                    {r3_labeled}")
    print(f"R4:                    {r4_labeled}")
    print(f"Total unique covered:  {total_labeled_covered}")
    print(f"Runtime:               {elapsed:.2f}s")


if __name__ == "__main__":
    main()
