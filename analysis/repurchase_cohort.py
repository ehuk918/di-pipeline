"""9월 신규 고객이 8월보다 재구매를 덜 하는가? 왜 그런가?

input/context.md 공식 정의:
- 고객 = member_id
- 유효 주문 = canceled 아님, C 전표 아님, C 전표가 상쇄한 원 주문 아님
- 신규 고객 코호트 = 첫 유효 주문 달
- 30일 재구매 = 첫 주문 시각 < t <= 첫 주문 시각 + 30일 에 유효 주문 1건 이상
- 비교 대상 = 데이터 마지막 날(2026-10-31)까지 30일 관찰이 끝난 코호트

사용: python3 analysis/repurchase_cohort.py
"""
from pathlib import Path

import pandas as pd

DATA = Path(__file__).resolve().parents[1] / "input" / "data"
DATA_END = pd.Timestamp("2026-10-31 23:59:59")


def load():
    orders = pd.read_csv(DATA / "orders.csv", parse_dates=["order_ts"])
    items = pd.read_csv(DATA / "order_items.csv")
    customers = pd.read_csv(DATA / "customers.csv")
    members = pd.read_csv(DATA / "members.csv", parse_dates=["signup_ts"])

    is_slip = orders["order_id"].str.startswith("C")
    offset = set(orders.loc[is_slip, "ref_order_id"].dropna())
    valid = orders[
        (orders["status"] != "canceled") & ~is_slip & ~orders["order_id"].isin(offset)
    ].merge(customers, on="customer_id", how="left")

    amount = (items["qty"] * items["unit_price"]).groupby(items["order_id"]).sum()
    valid["amount"] = valid["order_id"].map(amount).fillna(0)
    return valid, members


def build_cohort(valid, members):
    valid = valid.sort_values("order_ts")
    first = valid.groupby("member_id", as_index=False).first()
    first = first.rename(columns={"order_ts": "first_ts", "amount": "first_amount",
                                  "campaign_code": "first_campaign"})
    first["cohort"] = first["first_ts"].dt.strftime("%Y-%m")

    m = valid.merge(first[["member_id", "first_ts"]], on="member_id")
    within = m[(m["order_ts"] > m["first_ts"]) &
               (m["order_ts"] <= m["first_ts"] + pd.Timedelta(days=30))]
    first["repurchase_30d"] = first["member_id"].isin(within["member_id"])
    first["observed"] = first["first_ts"] + pd.Timedelta(days=30) <= DATA_END
    first["is_fall_first"] = first["first_campaign"].eq("FALL_FIRST")
    return first.merge(members[["member_id", "signup_channel"]], on="member_id", how="left")


def rate_table(df, by):
    t = df.groupby(by).agg(고객수=("member_id", "size"), 재구매고객=("repurchase_30d", "sum"))
    t["재구매율(%)"] = (t["재구매고객"] / t["고객수"] * 100).round(1)
    return t


def main():
    valid, members = load()
    c = build_cohort(valid, members)
    # 코호트 전원이 30일 관찰을 마친 달만 비교한다
    done = c.groupby("cohort")["observed"].all()
    complete = sorted(done[done].index)
    comp = c[c["cohort"].isin(complete)]
    aug_sep = comp[comp["cohort"].isin(["2026-08", "2026-09"])]

    out = [
        "## 1. 코호트별 30일 재구매율",
        rate_table(comp, "cohort").to_markdown(),
        f"\n제외(30일 관찰 미완료): {sorted(set(c['cohort']) - set(complete))}",
        "\n## 2. 8월·9월 코호트, 첫 주문이 FALL_FIRST인지 여부별",
        rate_table(aug_sep, ["cohort", "is_fall_first"]).to_markdown(),
        "\n## 3. 8월·9월 코호트, 가입 유입 경로별",
        rate_table(aug_sep, ["cohort", "signup_channel"]).to_markdown(),
        "\n## 4. 9월 코호트, 유입 경로 × FALL_FIRST",
        rate_table(aug_sep[aug_sep["cohort"] == "2026-09"],
                   ["signup_channel", "is_fall_first"]).to_markdown(),
        "\n## 5. FALL_FIRST 첫 주문 고객을 뺀 8월·9월 비교",
        rate_table(aug_sep[~aug_sep["is_fall_first"]], "cohort").to_markdown(),
        "\n## 6. 첫 주문 금액 중앙값(원)",
        aug_sep.groupby(["cohort", "is_fall_first"])["first_amount"]
        .median().to_frame("첫 주문 금액 중앙값").to_markdown(),
    ]

    comp = comp.assign(is_social=comp["signup_channel"].eq("social_ad"))
    sep = aug_sep[aug_sep["cohort"] == "2026-09"].assign(
        amount_band=lambda d: pd.cut(d["first_amount"], [0, 30000, 50000, 80000, float("inf")],
                                     labels=["~3만", "3~5만", "5~8만", "8만~"]))
    out += [
        "\n## 7. 코호트별 소셜 광고 고객 vs 그 외 (캠페인 전에도 낮았나?)",
        rate_table(comp, ["cohort", "is_social"]).to_markdown(),
        "\n## 8. 9월 코호트, 첫 주문 금액 구간 × FALL_FIRST",
        rate_table(sep, ["is_fall_first", "amount_band"]).to_markdown(),
    ]
    out += funnel_and_exclusions(valid, members, aug_sep)
    print("\n".join(out))


def funnel_and_exclusions(valid, members, aug_sep):
    """첫 구매 후 30일 행동 깔때기와, 원인이 아닌 가설 확인."""
    c = aug_sep.copy()
    c["group"] = c["cohort"] + "_" + c["is_fall_first"].map({True: "FF", False: "nonFF"})

    # 깔때기: 첫 구매 30분 뒤 ~ 30일 이내 이벤트 (첫 구매 세션 자체는 제외)
    ev = pd.read_csv(DATA / "events.csv", parse_dates=["event_ts"]).dropna(subset=["member_id"])
    x = ev.merge(c[["member_id", "first_ts", "group"]], on="member_id")
    w = x[(x["event_ts"] > x["first_ts"] + pd.Timedelta(minutes=30)) &
          (x["event_ts"] <= x["first_ts"] + pd.Timedelta(days=30))]
    steps = ["visit", "view_item", "add_to_cart", "begin_checkout", "purchase"]
    for s in steps:
        c[s] = c["member_id"].isin(w.loc[w["event_type"] == s, "member_id"])
    funnel = (c.groupby("group")[steps].mean() * 100).round(1)
    revisit = w[w["event_type"] == "visit"]
    revisit_ch = (pd.crosstab(revisit["group"], revisit["channel"], normalize="index") * 100).round(1)

    # 가설 배제: 첫 주문 카테고리, 지역, 가입→첫 주문 시간
    items = pd.read_csv(DATA / "order_items.csv")
    cat = (items.merge(c[["order_id", "group", "repurchase_30d"]], on="order_id")
           .groupby("order_id")
           .agg(category=("category", lambda s: s.mode()[0]), group=("group", "first"),
                repurchase_30d=("repurchase_30d", "first")))
    c = c.merge(members[["member_id", "signup_ts", "region"]], on="member_id")
    c["signup_to_first_h"] = (c["first_ts"] - c["signup_ts"]).dt.total_seconds() / 3600
    c["same_day"] = c["signup_to_first_h"] < 24

    return [
        "\n## 9. 첫 구매 후 30일 행동 깔때기 (해당 행동을 한 고객 비율 %)",
        funnel.to_markdown(),
        "\n## 10. 첫 구매 후 재방문 유입 경로 (%)",
        revisit_ch.to_markdown(),
        "\n## 11. 가설 배제 — 첫 주문 카테고리 비중(%)",
        (pd.crosstab(cat["group"], cat["category"], normalize="index") * 100).round(1).to_markdown(),
        "\n## 12. 가설 배제 — 첫 주문 카테고리별 재구매율(%)",
        (cat.groupby(["group", "category"])["repurchase_30d"].mean() * 100).round(1)
        .unstack().to_markdown(),
        "\n## 13. 가설 배제 — 지역 비중(%)",
        (pd.crosstab(c["group"], c["region"], normalize="index") * 100).round(1).to_markdown(),
        "\n## 14. 가설 배제 — 가입→첫 주문 시간 중앙값(시간), 당일 구매 여부별 재구매율",
        c.groupby("group")["signup_to_first_h"].median().round(1).to_frame("중앙값(h)").to_markdown(),
        rate_table(c, ["group", "same_day"]).to_markdown(),
    ]


if __name__ == "__main__":
    main()
