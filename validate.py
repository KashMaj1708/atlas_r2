"""Validate R2 (unlabeled, non-shared-device) and R4 flags in flags.csv."""

import pandas as pd

from eda import DATA_DIR, load_transactions, normalize_merchant


def has_rule(rules_series: pd.Series, rule_name: str) -> pd.Series:
    """Return boolean mask where pipe-joined rules column contains rule_name."""
    return rules_series.str.split("|").apply(lambda items: rule_name in items)


def main() -> None:
    flags_df = pd.read_csv(
        DATA_DIR / "flags.csv", dtype=str, keep_default_na=False
    )
    fraud_df = pd.read_csv(
        DATA_DIR / "confirmed_fraud.csv", dtype=str, keep_default_na=False
    ).drop_duplicates()
    fraud_ids = set(fraud_df["txn_id"])

    raw_df, _, _ = load_transactions(DATA_DIR / "transactions.csv")
    raw_df["amount_num"] = pd.to_numeric(raw_df["amount"], errors="coerce")
    raw_df["ts_dt"] = pd.to_datetime(
        raw_df["timestamp"], format="ISO8601", errors="coerce", utc=True
    )
    raw_df["merchant_norm"] = normalize_merchant(raw_df["merchant_name"])
    debits = raw_df[raw_df["ts_dt"].notna() & raw_df["amount_num"].gt(0)].copy()
    debits["dev_user_count"] = debits.groupby("device_id")["user_id"].transform(
        "nunique"
    )

    txn_meta = debits[["txn_id", "device_id", "merchant_norm", "dev_user_count"]]
    enriched = flags_df.merge(txn_meta, on="txn_id", how="left")
    enriched["is_labeled"] = enriched["txn_id"].isin(fraud_ids)

    r2 = enriched[has_rule(enriched["rules"], "R2")]
    r2_rest = r2[~r2["is_labeled"] & (r2["dev_user_count"] < 8)]

    print("=== R2 Flags Not in confirmed_fraud.csv and Not on 8+ User Devices ===")
    print(f"Total R2 flags:  {len(r2)}")
    print(f"Filtered count:  {len(r2_rest)}")
    print(f"Distinct users:  {r2_rest['user_id'].nunique()}")
    print(f"Distinct devices:{r2_rest['device_id'].nunique()}")
    print("Top merchants:")
    print(r2_rest["merchant_norm"].value_counts().head(15).to_string())
    print()

    r4 = enriched[has_rule(enriched["rules"], "R4")]
    print("=== R4 Flags Summary ===")
    print(f"Total R4 flags:  {len(r4)}")
    print(f"Distinct users:  {r4['user_id'].nunique()}")
    print("Histogram of R4 flags per user:")
    per_user_hist = (
        r4.groupby("user_id")["txn_id"].count().value_counts().sort_index()
    )
    for k, user_cnt in per_user_hist.items():
        print(f"  {int(k):>2} flags: {int(user_cnt):>4} users")
    print("R4 merchant counts:")
    print(r4["merchant_norm"].value_counts().to_string())


if __name__ == "__main__":
    main()
