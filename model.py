"""Data loading and the 2026 forecast for Gull & Grind.

Sales = customers x spend per customer. Each part has its own regression.
Run `python model.py` to rebuild forecast_2026.csv.
"""
import numpy as np
import pandas as pd
import statsmodels.formula.api as smf

PRICE_DATE = pd.Timestamp("2026-04-01")
PRICE_RISE = 1.03
# A lasting drop in Downtown customers, found by testing every possible date
DOWNTOWN_DROP = pd.Timestamp("2024-09-16")


def load_data():
    """Read the three data files."""
    sales = pd.read_csv("data/gull_grind_daily_sales.csv", parse_dates=["date"])
    calendar = pd.read_csv("data/gull_grind_calendar_2026.csv", parse_dates=["date"])
    stores = pd.read_csv("data/gull_grind_stores.csv", parse_dates=["opened"])
    return sales, calendar, stores


def typical_weather(sales):
    """Average temperature and share of rainy days for each day of the year."""
    days = sales.drop_duplicates("date").set_index("date")
    key = days.index.strftime("%m-%d")
    table = pd.DataFrame({
        "temp": days["temp_high_c"].groupby(key).mean(),
        "rain": (days["weather"] == "rain").astype(float).groupby(key).mean(),
        "snow": (days["weather"] == "snow").astype(float).groupby(key).mean(),
    })
    # Smooth over 15 days (wrapping around New Year): four years is a small sample
    wrapped = pd.concat([table.tail(7), table, table.head(7)])
    return wrapped.rolling(15, center=True).mean().iloc[7:-7]


def add_features(frame, normal):
    """Add the columns that the regressions use."""
    f = frame.copy()
    md = f["date"].dt.strftime("%m-%d")
    f["typical_temp"] = md.map(normal["temp"])
    f["dow"] = f["date"].dt.dayofweek
    f["month"] = f["date"].dt.month
    f["years"] = (f["date"] - pd.Timestamp("2022-01-01")).dt.days / 365.25
    f["holiday_flag"] = f["holiday"].notna().astype(int)
    f["event"] = f["event"].fillna("none")
    f["after_drop"] = (f["date"] >= DOWNTOWN_DROP).astype(int)
    # First two weeks of fall classes are busier on campus
    labour_day = f["date"].apply(
        lambda d: pd.Timestamp(d.year, 9, 1) + pd.Timedelta(days=(7 - pd.Timestamp(d.year, 9, 1).dayofweek) % 7))
    f["welcome"] = (f["date"] - labour_day).dt.days.between(1, 15).astype(int)
    if "temp_high_c" in f:
        f["temp"] = f["temp_high_c"].fillna(f["typical_temp"])
        f["temp_diff"] = f["temp"] - f["typical_temp"]
        f["rain"] = (f["weather"] == "rain").astype(float)
        f["snow"] = (f["weather"] == "snow").astype(float)
    return f


def training_rows(sales, normal):
    """Open days with sales, leaving out periods unlike 2026."""
    f = add_features(sales, normal)
    f = f[(f["open"] == 1) & f["total_sales"].notna()].copy()
    f = f[f["date"] >= "2022-04-01"]  # early 2022 was unusually quiet
    new_store = (f["store_id"] == "S05") & (f["date"] < "2024-09-01")
    f = f[~new_store]  # Niagara Falls was still building its customer base
    f["customers"] = f["customers"].astype(float)
    f["spend"] = f["total_sales"] / f["customers"]
    f["quarter"] = f["date"].dt.to_period("Q").astype(str)
    return f


def customer_formula(store_id):
    """Each store gets the terms that make sense for its business."""
    terms = ["C(dow)", "temp_diff", "rain", "promo", "holiday_flag", "years"]
    if store_id == "S04":
        terms = ["C(dow)", "C(brock_session)", "welcome", "temp_diff", "rain", "snow", "promo", "years"]
    else:
        terms += ["C(month)", "C(event)", "snow"]
    if store_id == "S01":
        terms += ["after_drop"]
    if store_id == "S02":
        terms.remove("snow")
    if store_id == "S05":
        terms.remove("years")  # too little history to estimate growth
    return "np.log(customers) ~ " + " + ".join(terms)


def fit_models(sales):
    """Fit one customer regression and one spend regression per store."""
    normal = typical_weather(sales)
    rows = training_rows(sales, normal)
    models = {}
    for store_id, data in rows.groupby("store_id"):
        spend_formula = ("np.log(spend) ~ temp + I(temp**2) + I(temp**3) + rain + promo"
                         " + C(quarter)")
        if store_id == "S04":
            spend_formula += " + C(brock_session)"
        models[store_id] = {
            "customers": smf.ols(customer_formula(store_id), data).fit(),
            "spend": smf.ols(spend_formula, data).fit(),
            "recent": sorted(data["quarter"].unique())[-2:],  # current menu prices
        }
    return models, normal


def predict(models, normal, calendar, temp_change=0.0, rain_days=None, summer_only=True):
    """Forecast customers and sales for every row of the calendar.

    temp_change: degrees warmer (+) or cooler (-) than typical.
    rain_days: share of days with rain (0 to 1). None means typical.
    summer_only: apply the what-if to June, July and August only.
    """
    f = add_features(calendar, normal)
    changed = f["month"].isin([6, 7, 8]) if summer_only else pd.Series(True, index=f.index)
    f["temp_diff"] = np.where(changed, temp_change, 0.0)
    f["temp"] = f["typical_temp"] + f["temp_diff"]
    md = f["date"].dt.strftime("%m-%d")
    typical_rain = md.map(normal["rain"])
    f["rain"] = typical_rain if rain_days is None else np.where(changed, rain_days, typical_rain)
    f["snow"] = md.map(normal["snow"])
    f["customers"] = 0.0
    f["sales"] = 0.0

    for store_id, m in models.items():
        rows = (f["store_id"] == store_id) & (f["open"] == 1)
        data = f[rows]
        customers = np.exp(m["customers"].predict(data))
        spend = 0
        for quarter in m["recent"]:
            spend = spend + np.exp(m["spend"].predict(data.assign(quarter=quarter))) / len(m["recent"])
        # Spend is at current menu prices, so the 2026 rise is added exactly once
        spend = spend * np.where(data["date"] >= PRICE_DATE, PRICE_RISE, 1.0)
        f.loc[rows, "customers"] = customers
        f.loc[rows, "sales"] = customers * spend
    return f


def weekly_error(actual, forecast):
    """Average absolute % error over store-weeks (the project's score)."""
    t = pd.DataFrame({"store": actual["store_id"].values,
                      "week": actual["date"].dt.to_period("W").values,
                      "a": actual["total_sales"].values, "f": forecast})
    t = t.dropna().groupby(["store", "week"])[["a", "f"]].sum()
    t = t[t["a"] > 0]
    return float((abs(t["a"] - t["f"]) / t["a"]).mean() * 100)


if __name__ == "__main__":
    sales, calendar, _ = load_data()
    models, normal = fit_models(sales)
    result = predict(models, normal, calendar)
    out = result[["date", "store_id"]].assign(forecast_total_sales=result["sales"].round(2))
    out.to_csv("forecast_2026.csv", index=False, date_format="%Y-%m-%d", float_format="%.2f")
    print("Saved forecast_2026.csv with", len(out), "rows")
