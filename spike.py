"""Analyze daily user spend spikes (>3x, >5x, >10x user median daily spend and >$500)."""

import pandas as pd

from eda import DATA_DIR, load_transactions


MULTIPLIERS = (3, 5, 10)
MIN_DAILY_SPEND = 500.0


def main() -> None:
    df, _, _ = load_transactions(DATA_DIR / "transactions.csv")
    df["amount_num"] = pd.to_numeric(df["amount"], errors="coerce")
    df["ts_dt"] = pd.to_datetime(
        df["timestamp"], format="ISO8601", errors="coerce", utc=True
    )

    debits = df[df["amount_num"].gt(0) & df["ts_dt"].notna()].copy()
    debits["date"] = debits["ts_dt"].dt.floor("D")

    fraud_df = pd.read_csv(
        DATA_DIR / "confirmed_fraud.csv", dtype=str, keep_default_na=False
    ).drop_duplicates()
    fraud_ids = set(fraud_df["txn_id"])
    debits["is_labeled"] = debits["txn_id"].isin(fraud_ids)
    debits["is_labeled_ge5"] = debits["is_labeled"] & (debits["amount_num"] >= 5.0)

    daily = (
        debits.groupby(["user_id", "date"], as_index=False)
        .agg(
            daily_spend=("amount_num", "sum"),
            day_txns=("txn_id", "count"),
            day_labeled_hits=("is_labeled", "sum"),
            day_labeled_ge5_hits=("is_labeled_ge5", "sum"),
        )
    )
    daily["median_daily_spend"] = daily.groupby("user_id")["daily_spend"].transform(
        "median"
    )

    print("=== Daily Spend Baseline (Debits Only) ===")
    print(f"Valid debits:      {len(debits)}")
    print(f"Total user-days:   {len(daily)}")
    print(f"Distinct users:    {daily['user_id'].nunique()}")
    print(f"Total labeled:     {int(debits['is_labeled'].sum())}")
    print()

    print(f"=== Daily Spend Spikes (> K * user_median_daily_spend and > ${MIN_DAILY_SPEND:.0f}) ===")
    print(
        f"{'rule':>16} | {'user_days':>9} | {'txns':>7} | {'users':>5} | "
        f"{'labeled_hits':>12} | {'hits_ge5':>8}"
    )
    print("-" * 72)
    for mult in MULTIPLIERS:
        flagged = daily[
            (daily["daily_spend"] > mult * daily["median_daily_spend"])
            & (daily["daily_spend"] > MIN_DAILY_SPEND)
        ]
        print(
            f">{mult:>2}x & >${MIN_DAILY_SPEND:<5.0f} | "
            f"{len(flagged):>9} | "
            f"{int(flagged['day_txns'].sum()):>7} | "
            f"{flagged['user_id'].nunique():>5} | "
            f"{int(flagged['day_labeled_hits'].sum()):>12} | "
            f"{int(flagged['day_labeled_ge5_hits'].sum()):>8}"
        )


if __name__ == "__main__":
    main()
