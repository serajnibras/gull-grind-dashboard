# Gull & Grind Sales Dashboard

## What the app does
It lets an analyst explore 2022-2025 daily sales for five stores and see a 2026 sales forecast, without writing code.

## How to use each page
Choose stores, dates and a measure in the sidebar.

- **Overview:** headline totals compared with a year earlier, sales by year, and a store map.
- **Trends:** daily, weekly or monthly totals by store.
- **Patterns:** average open day by weekday, month, holiday, festival or Brock calendar.
- **Weather:** temperature against sales, and rainy, snowy and dry days.
- **Efficiency:** sales per customer, customers per staff hour, and promotion days against the same weekdays.
- **2026 forecast:** 2025 actual and 2026 forecast, weather what-if controls, and model fit. It uses the store choice, not the sidebar dates or measure.
- **About the data:** closed days and missing values.

## Forecast method and model fit
Forecast sales = forecast customers x forecast spend per customer. Each store has its own two regressions.

- **Customers:** day of week, month or Brock session, holidays, festivals, promotions, temperature, rain, snow and a growth trend where it applies. Downtown includes its drop since mid-September 2024. Niagara Falls has no growth trend because its history is short.
- **Spend per customer:** temperature, rain, promotions and price level (Brock session too for the campus store).
- **Weather:** typical 2022-2025 temperature, rain and snow for each date, smoothed over 15 days.
- **Price increase:** spend starts from late-2025 prices, has no price trend, and is raised 3% once from 2026-04-01.

The R-squared values are on the forecast page. They show how much of the past day-to-day variation (in percentage terms) each regression explains.

In a practice test, fitting on data before 2025 and predicting 2025 gave an average weekly error of about 6.4% for four stores (Niagara Falls had too little earlier history). Some modelling choices were made after seeing all the data, so 2026 accuracy may be worse.

## Closed days and missing values
Closed days are left out of averages and forecast as zero for 2026. Open days with missing sales are left out, not counted as zero. Missing temperatures are skipped in charts and replaced by the typical temperature in the model. The model also leaves out January-March 2022 and Niagara Falls before September 2024.

## Run it
    pip install -r requirements.txt
    streamlit run app.py

To rebuild the forecast file: `python model.py`

## AI-use statement
I used Claude (Anthropic) to write the app code, build the forecast model, test it and draft this README. The instructor's data-generation script was among the files I gave Claude. It was not used by the app or to make the forecast file from its settings; the model was fitted to the three data files. Claude had seen the script, so I am disclosing this.
