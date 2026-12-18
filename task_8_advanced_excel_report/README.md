# Advanced Excel Report Generator

A Tkinter desktop app that converts CSV/XLSX/XLS data into a professionally
formatted Excel report with cleaning, data quality checks, pivots, summaries,
charts, KPIs, and dashboards.

## Run

```powershell
python -m pip install -r requirements.txt
python app.py
```

## Report sheets

- Raw Data
- Cleaned Data
- Data Quality
- Summary
- Pivot Tables
- Dashboard

The report includes filters, Excel tables, conditional formatting, formulas,
automatic column widths, date/number formats, KPI cards, and embedded
Matplotlib/Seaborn charts.

## Sample

`samples/sales_data.csv` demonstrates the expected date, product, customer,
quantity, price, and revenue fields. Run `python generate_sample.py` to create
`samples/advanced_report.xlsx`.
