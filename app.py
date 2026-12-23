"""Gull & Grind sales dashboard (ECON 2P36 final project)."""
import pandas as pd
import plotly.express as px
import streamlit as st

import model

st.set_page_config(page_title="Gull & Grind Sales", layout="wide")

MEASURES = {
    "Total sales": "total_sales",
    "Customers": "customers",
    "Coffee sales": "coffee_sales",
    "Ice cream sales": "ice_cream_sales",
    "Food sales": "food_sales",
}
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


@st.cache_data
def get_data():
    sales, calendar, stores = model.load_data()
    sales["Store"] = sales["store_name"]
    return sales, calendar, stores


@st.cache_resource
def get_models():
    return model.fit_models(get_data()[0])


def unit(measure):
    return "customers" if measure == "Customers" else "CAD"


def show(figure, caption):
    """Draw a chart with its one-sentence reading guide."""
    st.plotly_chart(figure, width="stretch")
    st.caption(caption)


def money(value):
    return f"${value:,.0f}"


def totals(data):
    """Headline numbers. Ratios only use days where every part is recorded."""
    d = data[(data["open"] == 1) & data["total_sales"].notna()]
    customers = d["customers"].sum()
    hours = d["staff_hours"].sum()
    return {
        "Total sales": d["total_sales"].sum(),
        "Customers": customers,
        "Sales per customer": d["total_sales"].sum() / customers if customers else 0,
        "Customers per staff hour": customers / hours if hours else 0,
    }


def overview(data, all_sales, chosen, start, end, stores, measure):
    st.header("Overview: how are we doing?")
    now = totals(data)
    year = pd.DateOffset(years=1)
    before = totals(all_sales[all_sales["Store"].isin(chosen) & all_sales["date"].between(start - year, end - year)])
    has_before = start - year >= all_sales["date"].min()
    formats = [money, "{:,.0f}".format, "${:,.2f}".format, "{:,.1f}".format]
    for column, (name, value), fmt in zip(st.columns(4), now.items(), formats):
        change = None
        if has_before and before[name]:
            change = f"{value / before[name] - 1:+.1%} vs a year earlier"
        column.metric(name, fmt(value), change)
    st.caption("Totals for the chosen stores and dates, compared with the same dates one year earlier. "
               "A newly opened store raises the totals. No comparison is shown if the earlier year has no data.")

    by_year = data.assign(Year=data["date"].dt.year.astype(str)).groupby(["Store", "Year"], as_index=False)[MEASURES[measure]].sum()
    show(px.bar(by_year, x="Store", y=MEASURES[measure], color="Year", barmode="group",
                title=f"{measure} by store and year", labels={MEASURES[measure]: f"{measure} ({unit(measure)})"}),
         "Compare the bars within a store; a year only partly inside your date range will look smaller.")

    st.subheader("Where the stores are")
    st.map(stores[stores["store_name"].isin(chosen)], latitude="latitude", longitude="longitude", size=600)
    st.caption("Each dot is one of the chosen stores in the Niagara region.")


def trends(data, measure):
    st.header("Trends: how has it changed?")
    choice = st.radio("Add up by", ["Day", "Week", "Month"], index=2, horizontal=True)
    rule = {"Day": "D", "Week": "W", "Month": "MS"}[choice]
    totals_by_time = (data.set_index("date").groupby("Store")[MEASURES[measure]]
                      .resample(rule).sum(min_count=1).reset_index())
    show(px.line(totals_by_time, x="date", y=MEASURES[measure], color="Store",
                 title=f"{measure} per {choice.lower()}",
                 labels={"date": "Date", MEASURES[measure]: f"{measure} ({unit(measure)} per {choice.lower()})"}),
         "Each line is a store; higher means busier. The first and last week or month may be incomplete.")


def patterns(data, measure):
    st.header("Patterns: when are we busy or quiet?")
    d = data[data["open"] == 1].copy()
    d["Day of week"] = d["date"].dt.dayofweek.map(dict(enumerate(DAYS)))
    d["Month"] = d["date"].dt.month.map(dict(enumerate(MONTHS, 1)))
    d["Holiday"] = d["holiday"].fillna("Ordinary day")
    d["Festival"] = d["event"].fillna("No festival")
    d["Brock calendar"] = d["brock_session"].str.replace("_", " ").str.capitalize()
    group = st.selectbox("Compare by", ["Day of week", "Month", "Holiday", "Festival", "Brock calendar"])
    average = d.groupby([group, "Store"], as_index=False)[MEASURES[measure]].mean()
    order = {"Day of week": DAYS, "Month": MONTHS}
    show(px.bar(average, x=group, y=MEASURES[measure], color="Store", barmode="group",
                category_orders=order,
                title=f"Average {measure.lower()} per open day by {group.lower()}",
                labels={MEASURES[measure]: f"{measure} ({unit(measure)} per open day)"}),
         "Taller bars mean busier days. Closed days are left out. Groups with few days, such as holidays, are less reliable.")


def weather(data, measure):
    st.header("Weather: how much does it matter?")
    d = data[(data["open"] == 1)].dropna(subset=["temp_high_c", MEASURES[measure]]).copy()
    low, high = st.slider("Daily high temperature (°C)", -20, 40, (-20, 40))
    d = d[d["temp_high_c"].between(low, high)]
    if d.empty:
        st.info("No open days in this temperature range. Widen the slider.")
        return
    store = st.selectbox("Store for the temperature chart", sorted(d["Store"].unique()))
    one = d[d["Store"] == store]
    show(px.scatter(one, x="temp_high_c", y=MEASURES[measure], opacity=0.4, trendline="ols",
                    trendline_color_override="black", title=f"{measure} and temperature: {store}",
                    labels={"temp_high_c": "Daily high (°C)", MEASURES[measure]: f"{measure} ({unit(measure)} per day)"}),
         "Each dot is one open day; a steeper line means temperature goes with bigger changes (season is mixed in).")
    d["Weather"] = d["weather"].map(lambda w: {"rain": "Rainy", "snow": "Snowy"}.get(w, "Dry"))
    average = d.groupby(["Store", "Weather"], as_index=False)[MEASURES[measure]].mean()
    show(px.bar(average, x="Store", y=MEASURES[measure], color="Weather", barmode="group",
                title=f"Average {measure.lower()} on rainy, snowy and dry days",
                labels={MEASURES[measure]: f"{measure} ({unit(measure)} per open day)"}),
         "A rainy bar lower than the dry bar means rain goes with fewer sales at that store.")


def efficiency(data):
    st.header("Efficiency: are we running well?")
    d = data[(data["open"] == 1) & data["total_sales"].notna()].copy()
    d["month_start"] = d["date"].dt.to_period("M").dt.start_time
    monthly = d.groupby(["Store", "month_start"], as_index=False)[["total_sales", "customers", "staff_hours"]].sum()
    monthly["per_customer"] = monthly["total_sales"] / monthly["customers"]
    monthly["per_hour"] = monthly["customers"] / monthly["staff_hours"]
    for column, title, axis, note in [
        ("per_customer", "Sales per customer", "CAD per customer",
         "Higher means each visitor spends more; price increases push this up too."),
        ("per_hour", "Customers per staff hour", "Customers per staff hour",
         "Higher means staff are busier; very low values suggest too many hours were scheduled."),
    ]:
        show(px.line(monthly, x="month_start", y=column, color="Store", title=f"{title} by month",
                     labels={"month_start": "Month", column: axis}), note)

    st.subheader("Do promotion days pay off?")
    d["weekday"] = d["date"].dt.dayofweek
    groups = d.groupby(["Store", "weekday", "promo"])[["total_sales", "customers"]].mean().unstack("promo").dropna()
    counts = d[d["promo"] == 1].groupby(["Store", "weekday"]).size()
    rows = []
    for store, g in groups.groupby(level="Store"):
        weight = counts.reindex(g.index)
        row = {"Store": store, "Promotion days": int(weight.sum())}
        for column, label in [("total_sales", "Sales"), ("customers", "Customers")]:
            promo = (g[(column, 1)] * weight).sum() / weight.sum()
            normal = (g[(column, 0)] * weight).sum() / weight.sum()
            row[f"{label}: change on promotion days (%)"] = 100 * (promo / normal - 1)
        rows.append(row)
    if not rows:
        st.info("No promotion days in this selection. Widen the date range.")
        return
    table = pd.DataFrame(rows)
    show(px.bar(table, x="Store", y="Sales: change on promotion days (%)",
                title="Sales on promotion days compared with ordinary days on the same weekday",
                labels={"Sales: change on promotion days (%)": "Change in daily sales (%)"}),
         "Above zero means promotion days sold more. This compares averages and does not prove the promotion caused it.")
    st.dataframe(table.round(1), hide_index=True)


def forecast(sales, calendar, chosen):
    st.header("2026 forecast")
    st.write("Uses the store and period choices below; the sidebar dates and measure do not apply here.")
    models, normal = get_models()
    left, right = st.columns(2)
    change = left.slider("Summer (June to August) temperature compared with typical (°C)", -5.0, 5.0, 0.0, 0.5)
    rain = None
    if right.checkbox("Set how often it rains in summer"):
        rain = right.slider("Share of summer days with rain (%)", 0, 100, 30) / 100
    result = model.predict(models, normal, calendar, change, rain)
    base = model.predict(models, normal, calendar)
    pick = result["store_name"].isin(chosen)

    a, b = st.columns(2)
    a.metric("Forecast 2026 sales", money(result.loc[pick, "sales"].sum()),
             f"{money(result.loc[pick, 'sales'].sum() - base.loc[pick, 'sales'].sum())} from weather what-if")
    b.metric("Actual 2025 sales", money(sales.loc[sales["Store"].isin(chosen) & (sales["date"].dt.year == 2025), "total_sales"].sum()))

    period = st.radio("Show by", ["Week", "Month"], index=1, horizontal=True)
    rule = {"Week": "W", "Month": "MS"}[period]
    old = sales[sales["Store"].isin(chosen) & (sales["date"].dt.year == 2025)]
    new = result[pick]
    series = {
        "2025 actual": old.set_index("date")["total_sales"],
        "2026 forecast": new.set_index("date")["sales"],
    }
    parts = []
    for name, values in series.items():
        grouped = values.resample(rule).sum()
        if period == "Week":
            position = range(1, len(grouped) + 1)
        else:
            position = MONTHS
        parts.append(pd.DataFrame({period: position, "Sales": grouped.values, "Series": name}))
    both = pd.concat(parts)
    show(px.line(both, x=period, y="Sales", color="Series", markers=True,
                 title=f"Sales by {period.lower()}: 2025 actual and 2026 forecast",
                 labels={"Sales": f"Sales (CAD per {period.lower()})", period: f"{period} of the year"}),
         "Where the 2026 line is above the 2025 line, we expect to sell more. The first and last weeks are partial.")
    table = both.pivot(index=period, columns="Series", values="Sales")
    if period == "Month":
        table = table.reindex(MONTHS)
    st.dataframe(table.round(0))

    st.subheader("By store (whole year)")
    by_store = new.groupby("store_name")[["sales", "customers"]].sum().round(0)
    by_store.index.name = "Store"
    st.dataframe(by_store.rename(columns={"sales": "Forecast sales (CAD)", "customers": "Forecast customers"}))

    st.subheader("How well does the model fit?")
    names = sales.drop_duplicates("store_id").set_index("store_id")["store_name"]
    st.dataframe(pd.DataFrame([
        {"Store": names[i], "Customers R-squared": m["customers"].rsquared, "Spend per customer R-squared": m["spend"].rsquared}
        for i, m in models.items()
    ]).round(2), hide_index=True)
    st.write("R-squared is the share of day-to-day ups and downs (in percentage terms) that the model explains "
             "in past data: 0.90 means about 90%. It does not guarantee the same accuracy for 2026.")
    st.info("Price increase: forecast sales are customers times spend per customer. Spend starts from late-2025 "
            "menu prices with no price trend, then is raised 3% once, from April 1, 2026.")


def about(sales):
    st.header("About the data")
    closed = int((sales["open"] == 0).sum())
    no_sales = sales[(sales["open"] == 1) & sales["total_sales"].isna()]
    no_temp = sales.loc[sales["temp_high_c"].isna(), "date"].nunique()
    st.markdown(f"""
- The sales data are simulated, covering 2022 to 2025.
- **{closed:,} store-days were closed.** They are left out of all averages.
- **{len(no_sales)} open store-days have no sales or customers recorded.** They are left out, not treated as zero.
- **{no_temp} dates have no temperature.** Charts using temperature skip them; the forecast model uses the typical temperature for that date.
- The forecast leaves out January to March 2022 (unusually quiet) and Niagara Falls before September 2024 (still building up).
- Downtown customers dropped and stayed lower from mid-September 2024, so the model allows for that.
""")
    st.subheader("Days with missing sales")
    st.dataframe(no_sales[["date", "Store"]].assign(date=no_sales["date"].dt.date).rename(columns={"date": "Date"}), hide_index=True)


def main():
    sales, calendar, stores = get_data()
    st.sidebar.title("Gull & Grind")
    page = st.sidebar.radio("Page", ["Overview", "Trends", "Patterns", "Weather", "Efficiency",
                                     "2026 forecast", "About the data"])
    names = list(stores["store_name"])
    chosen = st.sidebar.multiselect("Stores", names, default=names)
    first, last = sales["date"].min().date(), sales["date"].max().date()
    picked = st.sidebar.date_input("Date range (history)", (pd.Timestamp("2025-01-01").date(), last),
                                   min_value=first, max_value=last)
    measure = st.sidebar.selectbox("Measure", list(MEASURES))

    if page == "About the data":
        about(sales)
        return
    if not chosen:
        st.info("Choose at least one store in the sidebar.")
        return
    if page == "2026 forecast":
        forecast(sales, calendar, chosen)
        return
    if len(picked) != 2:
        st.info("Choose both a start and an end date.")
        return
    start, end = pd.Timestamp(picked[0]), pd.Timestamp(picked[1])
    data = sales[sales["Store"].isin(chosen) & sales["date"].between(start, end)]
    if data[data["open"] == 1].empty:
        st.info("The chosen stores were not open in these dates.")
        return

    if page == "Overview":
        overview(data, sales, chosen, start, end, stores, measure)
    elif page == "Trends":
        trends(data, measure)
    elif page == "Patterns":
        patterns(data, measure)
    elif page == "Weather":
        weather(data, measure)
    else:
        efficiency(data)


main()
