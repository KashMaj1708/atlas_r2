"""Analyze +-30 minute burst counts of <$5 debits split by labeled vs unlabeled."""

import numpy as np
import pandas as pd

from eda import DATA_DIR, load_transactions


WINDOW_SECONDS = 30 * 60


def count_within_window(df_sorted: pd.DataFrame, window_sec: int) -> np.ndarray:
    """Count each row's same-user transactions within +-window_sec (inclusive)."""
    if df_sorted.empty:
        return np.empty(0, dtype=np.int64)

    users = df_sorted["user_id"].to_numpy()
    ts_sec = df_sorted["ts_dt"].astype("int64").to_numpy() // 1_000_000_000
    counts = np.empty(len(df_sorted), dtype=np.int64)

    boundaries = np.flatnonzero(users[1:] != users[:-1]) + 1
    starts = np.concatenate(([0], boundaries))
    ends = np.concatenate((boundaries, [len(df_sorted)]))

    for start, end in zip(starts, ends):
        t = ts_sec[start:end]
        left = np.searchsorted(t, t - window_sec, side="left")
        right = np.searchsorted(t, t + window_sec, side="right")
        counts[start:end] = right - left

    return counts


def main() -> None:
    df, _, _ = load_transactions(DATA_DIR / "transactions.csv")
    df["amount_num"] = pd.to_numeric(df["amount"], errors="coerce")
    df["ts_dt"] = pd.to_datetime(
        df["timestamp"], format="ISO8601", errors="coerce", utc=True
    )

    debits = df[df["amount_num"].gt(0) & df["ts_dt"].notna()].sort_values(
        ["user_id", "ts_dt", "txn_id"]
    )
    small = debits[debits["amount_num"] < 5.0].copy()
    small["burst_count_30m"] = count_within_window(small, WINDOW_SECONDS)

    fraud_df = pd.read_csv(
        DATA_DIR / "confirmed_fraud.csv", dtype=str, keep_default_na=False
    ).drop_duplicates()
    fraud_ids = set(fraud_df["txn_id"])
    small["is_labeled"] = small["txn_id"].isin(fraud_ids)

    labeled_total = int(small["is_labeled"].sum())
    unlabeled_total = int((~small["is_labeled"]).sum())

    print("=== <$5 Debits Burst Summary (+-30 min, any merchant) ===")
    print(f"Total valid debits:    {len(debits)}")
    print(f"Total <$5 debits:      {len(small)}")
    print(f"Labeled <$5 debits:    {labeled_total}")
    print(f"Unlabeled <$5 debits:  {unlabeled_total}")
    print(f"Max burst count:       {int(small['burst_count_30m'].max())}")
    print()

    labeled_vc = small.loc[small["is_labeled"], "burst_count_30m"].value_counts()
    unlabeled_vc = small.loc[~small["is_labeled"], "burst_count_30m"].value_counts()

    print("=== Histogram of +-30m <$5 Debit Count (1-25): Labeled vs Unlabeled ===")
    print(
        f"{'count':>5} | {'labeled':>8} | {'labeled_%':>9} | "
        f"{'unlabeled':>9} | {'unlabeled_%':>11}"
    )
    print("-" * 54)
    for k in range(1, 26):
        l_cnt = int(labeled_vc.get(k, 0))
        u_cnt = int(unlabeled_vc.get(k, 0))
        l_pct = (l_cnt / labeled_total * 100.0) if labeled_total else 0.0
        u_pct = (u_cnt / unlabeled_total * 100.0) if unlabeled_total else 0.0
        print(f"{k:>5} | {l_cnt:>8} | {l_pct:>8.2f}% | {u_cnt:>9} | {u_pct:>10.2f}%")

    l_gt25 = int(labeled_vc[labeled_vc.index > 25].sum())
    u_gt25 = int(unlabeled_vc[unlabeled_vc.index > 25].sum())
    if l_gt25 or u_gt25:
        l_pct = (l_gt25 / labeled_total * 100.0) if labeled_total else 0.0
        u_pct = (u_gt25 / unlabeled_total * 100.0) if unlabeled_total else 0.0
        print(f"{'>25':>5} | {l_gt25:>8} | {l_pct:>8.2f}% | {u_gt25:>9} | {u_pct:>10.2f}%")


if __name__ == "__main__":
    main()
