"""Analyze debit amount distributions and $400-$600 buckets for the 7 >=$5 labeled merchants."""

import pandas as pd

from eda import DATA_DIR, load_transactions, normalize_merchant


QUANTILES = (0.25, 0.50, 0.75, 0.90)
BUCKET_EDGES = list(range(400, 601, 20))


def main() -> None:
    df, _, _ = load_transactions(DATA_DIR / "transactions.csv")
    df["amount_num"] = pd.to_numeric(df["amount"], errors="coerce")
    df["merchant_norm"] = normalize_merchant(df["merchant_name"])

    debits = df[df["amount_num"].gt(0)].copy()

    fraud_df = pd.read_csv(
        DATA_DIR / "confirmed_fraud.csv", dtype=str, keep_default_na=False
    ).drop_duplicates()
    fraud_ids = set(fraud_df["txn_id"])
    debits["is_labeled"] = debits["txn_id"].isin(fraud_ids)

    target_merchants = sorted(
        debits.loc[
            debits["is_labeled"] & (debits["amount_num"] >= 5.0), "merchant_norm"
        ].unique()
    )
    sub = debits[debits["merchant_norm"].isin(target_merchants)].copy()

    print(f"=== {len(target_merchants)} Merchants in >=$5 Confirmed Fraud Labels (Debits Only) ===")
    summary_rows = []
    for merchant in target_merchants:
        m_df = sub[sub["merchant_norm"] == merchant]
        q = m_df["amount_num"].quantile(QUANTILES)
        summary_rows.append(
            {
                "merchant": merchant,
                "txns": len(m_df),
                "users": m_df["user_id"].nunique(),
                "labeled_hits": int(m_df["is_labeled"].sum()),
                "p25": q[0.25],
                "p50": q[0.50],
                "p75": q[0.75],
                "p90": q[0.90],
            }
        )

    summary_df = pd.DataFrame(summary_rows).sort_values(
        ["labeled_hits", "txns", "merchant"], ascending=[False, False, True]
    )
    print(
        f"{'merchant':<24} | {'txns':>6} | {'users':>5} | {'hits':>4} | "
        f"{'p25':>8} | {'p50':>8} | {'p75':>8} | {'p90':>8}"
    )
    print("-" * 86)
    for row in summary_df.itertuples(index=False):
        print(
            f"{row.merchant:<24} | {row.txns:>6} | {row.users:>5} | {row.labeled_hits:>4} | "
            f"${row.p25:>7.2f} | ${row.p50:>7.2f} | ${row.p75:>7.2f} | ${row.p90:>7.2f}"
        )
    print()

    print("=== Debit Counts in $20 Buckets ($400 to $600) per Merchant ===")
    bucket_labels = [
        f"[{lo},{hi})" if hi < 600 else f"[{lo},{hi}]"
        for lo, hi in zip(BUCKET_EDGES[:-1], BUCKET_EDGES[1:])
    ]
    in_range = sub[(sub["amount_num"] >= 400.0) & (sub["amount_num"] <= 600.0)].copy()
    in_range["bucket"] = pd.cut(
        in_range["amount_num"],
        bins=BUCKET_EDGES,
        labels=bucket_labels,
        right=False,
        include_lowest=True,
    )
    # Include exact 600.00 in the final [580,600] bucket
    in_range.loc[in_range["amount_num"] == 600.0, "bucket"] = bucket_labels[-1]

    ct = (
        pd.crosstab(in_range["merchant_norm"], in_range["bucket"])
        .reindex(index=summary_df["merchant"].tolist(), columns=bucket_labels, fill_value=0)
    )
    header = f"{'merchant':<24} | " + " | ".join(f"{lbl:>9}" for lbl in bucket_labels)
    print(header)
    print("-" * len(header))
    for merchant, row in ct.iterrows():
        vals = " | ".join(f"{int(row[lbl]):>9}" for lbl in bucket_labels)
        print(f"{merchant:<24} | {vals}")


if __name__ == "__main__":
    main()
