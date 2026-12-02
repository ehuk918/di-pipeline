"""공식 정의(input/context.md)대로 지표 하나를 한 달 기준으로 계산한다.

사용: python metric.py <지표> <YYYY-MM>
지표: orders(유효 주문 수) | net_sales(순매출) | new_customers(신규 고객 수) | repurchase_30d(30일 재구매율)
"""
import csv
import sys
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parents[3]
DATA = ROOT / "input" / "data"
METRICS = ("orders", "net_sales", "new_customers", "repurchase_30d")


def read(name):
    with open(DATA / name, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def month_of(ts):
    return ts.strftime("%Y-%m")


def load():
    orders = read("orders.csv")
    for o in orders:
        o["ts"] = datetime.fromisoformat(o["order_ts"])
    # ③ 상쇄 대상은 전체 기간의 취소 전표에서 만든다.
    offset = {o["ref_order_id"] for o in orders if o["order_id"].startswith("C") and o["ref_order_id"]}

    def reason(o):
        if o["order_id"].startswith("C"):
            return "취소 전표(C로 시작)"
        if o["status"] == "canceled":
            return "status == canceled"
        if o["order_id"] in offset:
            return "취소 전표가 상쇄한 원 주문"
        return None

    for o in orders:
        o["excluded"] = reason(o)
    member = {c["customer_id"]: c["member_id"] for c in read("customers.csv")}
    for o in orders:
        o["member_id"] = member.get(o["customer_id"])
    return orders


def first_orders(valid):
    first = {}
    for o in sorted(valid, key=lambda o: o["ts"]):
        first.setdefault(o["member_id"], o)
    return first


def next_month_start(month):
    y, m = map(int, month.split("-"))
    return datetime(y + (m == 12), m % 12 + 1, 1)


def main():
    if len(sys.argv) != 3 or sys.argv[1] not in METRICS:
        sys.exit(__doc__)
    metric, month = sys.argv[1], sys.argv[2]
    try:
        datetime.strptime(month, "%Y-%m")
    except ValueError:
        sys.exit(f"달은 YYYY-MM 형식이어야 한다: {month!r}\n{__doc__}")

    orders = load()
    months = sorted({month_of(o["ts"]) for o in orders})
    if month not in months:
        sys.exit(f"{month}은 데이터 기간({months[0]} ~ {months[-1]}) 밖이다.")
    valid = [o for o in orders if o["excluded"] is None]
    unmapped = [o for o in valid if o["member_id"] is None]
    data_end = datetime.combine(max(o["ts"] for o in orders).date() + timedelta(days=1), datetime.min.time())
    in_month = [o for o in orders if month_of(o["ts"]) == month]

    print(f"지표: {metric} | 기간: {month} | 데이터 끝: {(data_end - timedelta(days=1)).date()}")
    if unmapped:
        print(f"주의: customers.csv에 없는 customer_id의 유효 주문 {len(unmapped)}건 (회원 단위 지표에서 빠짐)")
    print()

    if metric in ("orders", "net_sales"):
        counts = defaultdict(int)
        for o in in_month:
            counts[o["excluded"]] += 1
        print("| 구분 | 건수 |\n|---|---|")
        print(f"| {month} 원본 행 | {len(in_month):,} |")
        for r in ("status == canceled", "취소 전표(C로 시작)", "취소 전표가 상쇄한 원 주문"):
            print(f"| − {r} | {counts[r]:,} |")
        print(f"| **유효 주문** | **{counts[None]:,}** |")
        if metric == "net_sales":
            ids = {o["order_id"] for o in in_month if o["excluded"] is None}
            total = sum(int(i["qty"]) * int(i["unit_price"]) for i in read("order_items.csv") if i["order_id"] in ids)
            print(f"\n순매출(유효 주문의 qty × unit_price 합): **{total:,}원**")
        return

    first = first_orders([o for o in valid if o["member_id"]])
    cohort = [m for m, o in first.items() if month_of(o["ts"]) == month]
    print(f"{month} 신규 고객 코호트(첫 유효 주문 달 기준 회원 수): **{len(cohort):,}명**")
    if metric == "new_customers":
        return

    if next_month_start(month) + timedelta(days=30) > data_end:
        print(f"\n경고: {month} 코호트는 데이터 끝까지 30일 관찰이 끝나지 않아 비교 대상이 아니다. 재구매율을 내지 않는다.")
        return
    by_member = defaultdict(list)
    for o in valid:
        if o["member_id"]:
            by_member[o["member_id"]].append(o["ts"])
    repeat = sum(
        any(first[m]["ts"] < t <= first[m]["ts"] + timedelta(days=30) for t in by_member[m]) for m in cohort
    )
    rate = repeat / len(cohort) if cohort else 0
    print(f"30일 안에 유효 주문이 1건 이상인 회원: {repeat:,}명")
    print(f"30일 재구매율: **{rate:.1%}**")


if __name__ == "__main__":
    main()
