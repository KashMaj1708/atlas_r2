"""Analyze confirmed fraud labels overall and split by amount (<$5 vs >=$5)."""

import pandas as pd

from eda import DATA_DIR, load_transactions, normalize_merchant


QUANTILES = [0.0, 0.05, 0.1, 0.25, 0.5, 0.75, 0.9, 0.95, 0.99, 1.0]


def mark_first_user_device_txn(df: pd.DataFrame) -> pd.Series:
    """Return boolean Series indicating each user's first txn on a device."""
    valid_ts = df[df["ts_dt"].notna()].sort_values(
        ["user_id", "device_id", "ts_dt", "txn_id"]
    )
    first_txn_ids = set(
        valid_ts.drop_duplicates(subset=["user_id", "device_id"], keep="first")["txn_id"]
    )
    return df["txn_id"].isin(first_txn_ids)


def summarize_group(group_df: pd.DataFrame, title: str) -> None:
    """Print amount quantiles, top 15 normalized merchants, and first-on-device info."""
    print(f"=== {title} ===")
    print(f"Transactions:   {len(group_df)}")
    print(f"Distinct users: {group_df['user_id'].nunique()}")
    print()

    print("Amount quantiles:")
    q_series = group_df["amount_num"].quantile(QUANTILES)
    for q, val in q_series.items():
        print(f"  q={q:>4.2f}: ${val:,.2f}")
    print(f"  mean:   ${group_df['amount_num'].mean():,.2f}")
    print()

    print("Top 15 normalized merchants:")
    top_merchants = group_df["merchant_norm"].value_counts().head(15)
    print(top_merchants.to_string())
    print()

    first_counts = group_df["is_first_on_device"].value_counts()
    true_cnt = int(first_counts.get(True, 0))
    false_cnt = int(first_counts.get(False, 0))
    pct_true = (true_cnt / len(group_df) * 100.0) if len(group_df) else 0.0
    print(
        f"First txn for user on device: True={true_cnt} ({pct_true:.1f}%), "
        f"False={false_cnt}"
    )
    ordered = group_df.sort_values(["user_id", "ts_dt", "txn_id"])
    for row in ordered.itertuples(index=False):
        print(
            f"  txn={row.txn_id} | user={row.user_id} | device={row.device_id} | "
            f"ts={row.timestamp} | amount=${row.amount_num:.2f} | "
            f"merchant={row.merchant_norm} | first_on_device={row.is_first_on_device}"
        )
    print()


def main() -> None:
    df, _, _ = load_transactions(DATA_DIR / "transactions.csv")
    df["merchant_norm"] = normalize_merchant(df["merchant_name"])
    df["amount_num"] = pd.to_numeric(df["amount"], errors="coerce")
    df["ts_dt"] = pd.to_datetime(
        df["timestamp"], format="ISO8601", errors="coerce", utc=True
    )
    df["is_first_on_device"] = mark_first_user_device_txn(df)

    fraud_df = pd.read_csv(
        DATA_DIR / "confirmed_fraud.csv", dtype=str, keep_default_na=False
    ).drop_duplicates()
    labeled = df.merge(fraud_df, on="txn_id", how="inner")

    summarize_group(labeled, f"All Labeled Transactions (n={len(labeled)})")

    lt_5 = labeled[labeled["amount_num"] < 5.0]
    ge_5 = labeled[labeled["amount_num"] >= 5.0]
    summarize_group(lt_5, f"Labeled Transactions: amount < $5 (n={len(lt_5)})")
    summarize_group(ge_5, f"Labeled Transactions: amount >= $5 (n={len(ge_5)})")


if __name__ == "__main__":
    main()
