"""Exploratory data analysis for transactions.csv and confirmed_fraud.csv."""

from pathlib import Path
import pandas as pd


DATA_DIR = Path(__file__).resolve().parent


def normalize_merchant(series: pd.Series) -> pd.Series:
    """Uppercase merchant names and strip digits, '#', and punctuation."""
    cleaned = series.str.upper().str.replace(r"[^A-Z\s]+", " ", regex=True)
    return cleaned.str.replace(r"\s+", " ", regex=True).str.strip()


def load_transactions(path: Path) -> tuple[pd.DataFrame, int, int]:
    """Load transactions.csv strictly as str and drop exact duplicate rows."""
    raw_df = pd.read_csv(path, dtype=str, keep_default_na=False)
    raw_count = len(raw_df)
    dedup_df = raw_df.drop_duplicates().copy()
    dupes_dropped = raw_count - len(dedup_df)
    return dedup_df, raw_count, dupes_dropped


def count_bad_rows(df: pd.DataFrame) -> dict[str, pd.Series]:
    """Identify bad amount, timestamp, and merchant rows."""
    amounts = pd.to_numeric(df["amount"], errors="coerce")
    bad_amount_parse = amounts.isna()
    bad_amount_nonpos = amounts <= 0
    bad_amount = bad_amount_parse | bad_amount_nonpos

    timestamps = pd.to_datetime(
        df["timestamp"], format="ISO8601", errors="coerce", utc=True
    )
    bad_timestamp = timestamps.isna()

    bad_merchant_raw = df["merchant_name"].str.strip().eq("")
    bad_merchant_norm = df["merchant_norm"].eq("")
    bad_merchant = bad_merchant_raw | bad_merchant_norm

    return {
        "bad_amount_unparseable": bad_amount_parse,
        "bad_amount_nonpositive": bad_amount_nonpos,
        "bad_amount_total": bad_amount,
        "bad_timestamp": bad_timestamp,
        "bad_merchant_empty": bad_merchant_raw,
        "bad_merchant_after_norm": bad_merchant_norm,
        "bad_merchant_total": bad_merchant,
        "any_bad_field": bad_amount | bad_timestamp | bad_merchant,
    }


def main() -> None:
    txns_path = DATA_DIR / "transactions.csv"
    fraud_path = DATA_DIR / "confirmed_fraud.csv"

    df, raw_count, dupes_dropped = load_transactions(txns_path)
    df["merchant_norm"] = normalize_merchant(df["merchant_name"])

    print("=== Load & Deduplication ===")
    print(f"Raw rows:               {raw_count}")
    print(f"Exact dupes dropped:    {dupes_dropped}")
    print(f"Deduplicated rows:      {len(df)}")
    print()

    masks = count_bad_rows(df)
    print("=== Data Quality Counts ===")
    print(f"Bad amount (unparseable):   {int(masks['bad_amount_unparseable'].sum())}")
    print(f"Bad amount (<= 0):          {int(masks['bad_amount_nonpositive'].sum())}")
    print(f"Bad amount (total):         {int(masks['bad_amount_total'].sum())}")
    print(f"Bad timestamp:              {int(masks['bad_timestamp'].sum())}")
    print(f"Bad merchant (empty raw):   {int(masks['bad_merchant_empty'].sum())}")
    print(f"Bad merchant (after norm):  {int(masks['bad_merchant_after_norm'].sum())}")
    print(f"Any bad field (union):      {int(masks['any_bad_field'].sum())}")
    print()

    print("=== Merchant Normalization ===")
    print(f"Unique raw merchants:        {df['merchant_name'].nunique()}")
    print(f"Unique normalized merchants: {df['merchant_norm'].nunique()}")
    print("Top 15 normalized merchants:")
    print(df["merchant_norm"].value_counts().head(15).to_string())
    print()

    fraud_df = pd.read_csv(fraud_path, dtype=str, keep_default_na=False).drop_duplicates()
    labeled = df.merge(fraud_df, on="txn_id", how="inner")
    labeled_sorted = labeled.sort_values(["user_id", "timestamp", "txn_id"])

    print("=== Confirmed Fraud Join ===")
    print(f"Confirmed fraud IDs:   {len(fraud_df)}")
    print(f"Matched labeled rows:  {len(labeled_sorted)}")
    print(f"Distinct fraud users:  {labeled_sorted['user_id'].nunique()}")
    print()
    print("=== Labeled Rows by User (merchant, amount, device) ===")
    for user_id, group in labeled_sorted.groupby("user_id", sort=True):
        print(f"User {user_id} ({len(group)} txns):")
        for row in group.itertuples(index=False):
            print(
                f"  txn={row.txn_id} | ts={row.timestamp} | "
                f"merchant={row.merchant_name} ({row.merchant_norm}) | "
                f"amount={row.amount} | device={row.device_id}"
            )
    print()

    fraud_txn_ids = set(fraud_df["txn_id"])
    df["is_fraud"] = df["txn_id"].isin(fraud_txn_ids)
    device_stats = (
        df.groupby("device_id", as_index=False)
        .agg(
            user_count=("user_id", "nunique"),
            txn_count=("txn_id", "count"),
            fraud_txn_count=("is_fraud", "sum"),
        )
    )
    shared_devices = device_stats[device_stats["user_count"] >= 5].sort_values(
        ["user_count", "txn_count", "device_id"], ascending=[False, False, True]
    )

    print("=== Devices Used by 5+ Users ===")
    print(f"Count: {len(shared_devices)}")
    print(shared_devices.to_string(index=False))


if __name__ == "__main__":
    main()
