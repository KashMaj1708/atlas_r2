"""Analyze new-device 24h high-amount debits and devices shared by 5+ users."""

import pandas as pd

from eda import DATA_DIR, load_transactions, normalize_merchant


AMOUNT_THRESHOLDS = (200.0, 300.0, 500.0)


def format_top_merchants(series: pd.Series, top_n: int = 3) -> str:
    """Format the top N merchants and their counts as a compact string."""
    counts = series.value_counts().head(top_n)
    return ", ".join(f"{name} ({int(cnt)})" for name, cnt in counts.items())


def main() -> None:
    df, _, _ = load_transactions(DATA_DIR / "transactions.csv")
    df["amount_num"] = pd.to_numeric(df["amount"], errors="coerce")
    df["ts_dt"] = pd.to_datetime(
        df["timestamp"], format="ISO8601", errors="coerce", utc=True
    )
    df["merchant_norm"] = normalize_merchant(df["merchant_name"])

    debits = df[df["amount_num"].gt(0) & df["ts_dt"].notna()].copy()

    fraud_df = pd.read_csv(
        DATA_DIR / "confirmed_fraud.csv", dtype=str, keep_default_na=False
    ).drop_duplicates()
    fraud_ids = set(fraud_df["txn_id"])
    debits["is_labeled"] = debits["txn_id"].isin(fraud_ids)

    data_start = debits["ts_dt"].min()
    day3_cutoff = data_start + pd.Timedelta(days=3)

    debits["first_seen_ts"] = debits.groupby(["user_id", "device_id"])[
        "ts_dt"
    ].transform("min")
    after_day3_mask = debits["first_seen_ts"] > day3_cutoff
    within_24h_mask = (debits["ts_dt"] - debits["first_seen_ts"]) <= pd.Timedelta(
        hours=24
    )
    new_dev_24h = debits[after_day3_mask & within_24h_mask]

    total_pairs = debits[["user_id", "device_id"]].drop_duplicates().shape[0]
    kept_pairs = (
        debits.loc[after_day3_mask, ["user_id", "device_id"]].drop_duplicates().shape[0]
    )

    print("=== New User+Device Cold-Start & 24h Window ===")
    print(f"Valid debits:                {len(debits)}")
    print(f"Data start (UTC):            {data_start.isoformat()}")
    print(f"Day 3 cutoff (+72h UTC):     {day3_cutoff.isoformat()}")
    print(f"Total (user, device) pairs:  {total_pairs}")
    print(f"Pairs first seen > day 3:    {kept_pairs}")
    print(f"Debits within 24h (all amt): {len(new_dev_24h)}")
    print()

    print("=== New Device <= 24h Flag Counts by Amount Threshold ===")
    print(f"{'threshold':>10} | {'flagged_txns':>12} | {'users':>6} | {'labeled_hits':>12}")
    print("-" * 49)
    for thresh in AMOUNT_THRESHOLDS:
        flagged = new_dev_24h[new_dev_24h["amount_num"] >= thresh]
        print(
            f">=${thresh:>7.0f} | {len(flagged):>12} | "
            f"{flagged['user_id'].nunique():>6} | {int(flagged['is_labeled'].sum()):>12}"
        )
    print()

    device_summary = (
        debits.groupby("device_id", as_index=False)
        .agg(
            users=("user_id", "nunique"),
            txn_count=("txn_id", "count"),
            median_amount=("amount_num", "median"),
        )
    )
    shared_devices = device_summary[device_summary["users"] >= 5].sort_values(
        ["users", "txn_count", "device_id"], ascending=[False, False, True]
    )

    shared_ids = set(shared_devices["device_id"])
    top_merchants_map = (
        debits[debits["device_id"].isin(shared_ids)]
        .groupby("device_id")["merchant_norm"]
        .apply(format_top_merchants)
        .to_dict()
    )
    shared_devices["top_3_merchants"] = shared_devices["device_id"].map(
        top_merchants_map
    )

    print("=== Devices Used by 5+ Users (Debits Only) ===")
    print(f"Count: {len(shared_devices)}")
    for row in shared_devices.itertuples(index=False):
        print(
            f"{row.device_id} | users={row.users:>2} | txns={row.txn_count:>4} | "
            f"median=${row.median_amount:>6.2f} | top3: {row.top_3_merchants}"
        )


if __name__ == "__main__":
    main()
