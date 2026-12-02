"""9월(2026-09) 유효 주문 건수 — input/context.md 공식 정의 적용."""
import pandas as pd

orders = pd.read_csv("input/data/orders.csv", dtype=str)
orders["order_ts"] = pd.to_datetime(orders["order_ts"])

is_canceled = orders["status"] == "canceled"
is_reversal = orders["order_id"].str.startswith("C")
reversed_ids = set(orders.loc[is_reversal, "ref_order_id"].dropna())
is_reversed = orders["order_id"].isin(reversed_ids)

orders["valid"] = ~(is_canceled | is_reversal | is_reversed)
sep = orders[orders["order_ts"].dt.strftime("%Y-%m") == "2026-09"]

print("전체 행", len(sep))
print("status=canceled", int(is_canceled[sep.index].sum()))
print("C 취소 전표", int(is_reversal[sep.index].sum()))
print("상쇄된 원 주문", int(is_reversed[sep.index].sum()))
print("겹침 포함 제외", int((~sep["valid"]).sum()))
print("유효 주문", int(sep["valid"].sum()))
