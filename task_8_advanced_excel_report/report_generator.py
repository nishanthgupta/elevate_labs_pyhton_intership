import re
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from openpyxl import Workbook
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.drawing.image import Image as ExcelImage
from openpyxl.formatting.rule import ColorScaleRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo


@dataclass
class CleaningConfig:
    remove_duplicates: bool = True
    fill_missing: bool = True
    infer_dates: bool = True


@dataclass
class AnalysisSchema:
    date_column: str | None = None
    revenue_column: str | None = None
    quantity_column: str | None = None
    product_column: str | None = None
    customer_column: str | None = None


@dataclass
class AnalysisResult:
    kpis: dict[str, Any]
    monthly: pd.Series
    yearly: pd.Series
    top_products: pd.Series
    top_customers: pd.Series
    numeric_summary: pd.DataFrame


@dataclass
class PivotRange:
    header_row: int
    end_row: int
    end_column: int


@dataclass
class PivotRanges:
    monthly: PivotRange | None = None
    customer: PivotRange | None = None


def load_input(path: str | Path) -> pd.DataFrame:
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"Input file not found: {path}")

    if path.suffix.lower() == ".csv":
        frame = pd.read_csv(path)
    elif path.suffix.lower() in {".xlsx", ".xls"}:
        frame = pd.read_excel(path)
    else:
        raise ValueError("Only CSV, XLSX, and XLS files are supported.")

    if frame.empty:
        raise ValueError("The input file contains no data rows.")
    frame.columns = [str(column).strip() for column in frame.columns]
    return frame


def _normalise(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", name.lower()).strip()


def _find_column(columns: list[str], keywords: tuple[str, ...]) -> str | None:
    normalized = {column: _normalise(column) for column in columns}
    for column, name in normalized.items():
        if any(keyword in name for keyword in keywords):
            return column
    return None


def infer_schema(frame: pd.DataFrame) -> AnalysisSchema:
    columns = list(frame.columns)
    return AnalysisSchema(
        date_column=_find_column(columns, ("date", "timestamp", "month", "year")),
        revenue_column=_find_column(
            columns,
            ("revenue", "sales", "amount", "total", "net value"),
        ),
        quantity_column=_find_column(columns, ("quantity", "qty", "units", "volume")),
        product_column=_find_column(columns, ("product", "item", "sku")),
        customer_column=_find_column(columns, ("customer", "client", "buyer")),
    )


def _is_date_column(name: str) -> bool:
    normalized = _normalise(name)
    return any(word in normalized for word in ("date", "timestamp", "month", "year"))


def clean_dataframe(
    frame: pd.DataFrame,
    config: CleaningConfig | None = None,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    config = config or CleaningConfig()
    raw = frame.copy()
    cleaned = frame.copy()
    quality: dict[str, Any] = {
        "Rows before cleaning": len(raw),
        "Rows after cleaning": len(cleaned),
        "Duplicate rows removed": 0,
        "Missing values before": int(raw.isna().sum().sum()),
        "Missing values after": 0,
        "Invalid date values": 0,
        "Negative numeric values": 0,
    }

    if config.remove_duplicates:
        quality["Duplicate rows removed"] = int(cleaned.duplicated().sum())
        cleaned = cleaned.drop_duplicates()

    if config.infer_dates:
        for column in cleaned.columns:
            if _is_date_column(column):
                original = cleaned[column]
                converted = pd.to_datetime(original, errors="coerce")
                quality["Invalid date values"] += int(
                    (original.notna() & converted.isna()).sum()
                )
                cleaned[column] = converted

    for column in cleaned.select_dtypes(include=[np.number]).columns:
        quality["Negative numeric values"] += int((cleaned[column] < 0).sum())

    if config.fill_missing:
        for column in cleaned.columns:
            missing = cleaned[column].isna()
            if not missing.any():
                continue
            if pd.api.types.is_numeric_dtype(cleaned[column]):
                cleaned[column] = cleaned[column].fillna(cleaned[column].median())
            elif pd.api.types.is_datetime64_any_dtype(cleaned[column]):
                mode = cleaned[column].mode(dropna=True)
                if not mode.empty:
                    cleaned[column] = cleaned[column].fillna(mode.iloc[0])
            else:
                cleaned[column] = cleaned[column].fillna("Unknown")

    quality["Rows after cleaning"] = len(cleaned)
    quality["Missing values after"] = int(cleaned.isna().sum().sum())
    quality["Missing values by column"] = {
        column: int(raw[column].isna().sum()) for column in raw.columns
    }
    return cleaned.reset_index(drop=True), quality


def prepare_analysis(frame: pd.DataFrame) -> tuple[pd.DataFrame, AnalysisSchema]:
    data = frame.copy()
    schema = infer_schema(data)

    if schema.revenue_column is None:
        price_column = _find_column(
            list(data.columns), ("unit price", "price", "cost")
        )
        if schema.quantity_column and price_column:
            data["Revenue"] = (
                pd.to_numeric(data[schema.quantity_column], errors="coerce")
                * pd.to_numeric(data[price_column], errors="coerce")
            )
            schema.revenue_column = "Revenue"

    if schema.date_column is not None:
        data[schema.date_column] = pd.to_datetime(
            data[schema.date_column], errors="coerce"
        )

    if schema.revenue_column is not None:
        data[schema.revenue_column] = pd.to_numeric(
            data[schema.revenue_column], errors="coerce"
        )
    if schema.quantity_column is not None:
        data[schema.quantity_column] = pd.to_numeric(
            data[schema.quantity_column], errors="coerce"
        )

    return data, schema


def analyze(frame: pd.DataFrame, schema: AnalysisSchema) -> AnalysisResult:
    kpis: dict[str, Any] = {
        "Total revenue": 0.0,
        "Total quantity": 0.0,
        "Average revenue": 0.0,
        "Unique products": 0,
        "Unique customers": 0,
    }

    if schema.revenue_column:
        revenue = frame[schema.revenue_column].dropna()
        kpis["Total revenue"] = float(revenue.sum())
        kpis["Average revenue"] = float(revenue.mean()) if not revenue.empty else 0.0
    if schema.quantity_column:
        kpis["Total quantity"] = float(
            frame[schema.quantity_column].dropna().sum()
        )
    if schema.product_column:
        kpis["Unique products"] = int(frame[schema.product_column].nunique())
    if schema.customer_column:
        kpis["Unique customers"] = int(frame[schema.customer_column].nunique())

    monthly = pd.Series(dtype=float)
    yearly = pd.Series(dtype=float)
    top_products = pd.Series(dtype=float)
    top_customers = pd.Series(dtype=float)

    if (
        schema.date_column
        and schema.revenue_column
        and schema.product_column
    ):
        dates = frame[schema.date_column].dropna()
        valid = frame.loc[dates.index]
        monthly = valid.groupby(valid[schema.date_column].dt.to_period("M"))[
            schema.revenue_column
        ].sum()
        monthly.index = monthly.index.astype(str)
        yearly = valid.groupby(valid[schema.date_column].dt.to_period("Y"))[
            schema.revenue_column
        ].sum()
        yearly.index = yearly.index.astype(str)

    if schema.product_column and schema.revenue_column:
        top_products = (
            frame.groupby(schema.product_column)[schema.revenue_column]
            .sum()
            .sort_values(ascending=False)
            .head(10)
        )
    if schema.customer_column and schema.revenue_column:
        top_customers = (
            frame.groupby(schema.customer_column)[schema.revenue_column]
            .sum()
            .sort_values(ascending=False)
            .head(10)
        )

    return AnalysisResult(
        kpis=kpis,
        monthly=monthly,
        yearly=yearly,
        top_products=top_products,
        top_customers=top_customers,
        numeric_summary=frame.select_dtypes(include=[np.number]).describe(),
    )


def _style_header(ws, row: int, column_count: int) -> None:
    fill = PatternFill("solid", fgColor="1F4E78")
    font = Font(color="FFFFFF", bold=True)
    border = Border(bottom=Side(style="thin", color="D9E2F3"))
    for cell in ws[row][:column_count]:
        cell.fill = fill
        cell.font = font
        cell.alignment = Alignment(horizontal="center")
        cell.border = border


def _set_widths(ws) -> None:
    for column_cells in ws.columns:
        letter = get_column_letter(column_cells[0].column)
        width = max(
            len(str(cell.value)) if cell.value is not None else 0
            for cell in column_cells
        )
        ws.column_dimensions[letter].width = min(max(width + 2, 10), 32)


def _write_dataframe(
    ws,
    frame: pd.DataFrame,
    *,
    start_row: int = 1,
    title: str | None = None,
) -> tuple[int, int]:
    if title:
        ws.cell(start_row, 1, title)
        ws.cell(start_row, 1).font = Font(size=14, bold=True)
        start_row += 2

    header_row = start_row
    for column, name in enumerate(frame.columns, 1):
        ws.cell(header_row, column, str(name))
    _style_header(ws, header_row, len(frame.columns))

    for row_offset, values in enumerate(frame.itertuples(index=False, name=None), 1):
        row = header_row + row_offset
        for column, value in enumerate(values, 1):
            if pd.isna(value):
                value = None
            elif isinstance(value, pd.Timestamp):
                value = value.to_pydatetime()
            ws.cell(row, column, value)

    end_row = header_row + len(frame)
    end_column = len(frame.columns)
    ws.freeze_panes = f"A{header_row + 1}"
    ws.auto_filter.ref = f"A{header_row}:{get_column_letter(end_column)}{end_row}"
    _set_widths(ws)
    return end_row, end_column


def _add_table(
    ws,
    name: str,
    end_row: int,
    end_column: int,
    start_row: int = 1,
) -> None:
    if end_row <= 1:
        return
    ref = f"A{start_row}:{get_column_letter(end_column)}{end_row}"
    table = Table(displayName=name, ref=ref)
    table.tableStyleInfo = TableStyleInfo(
        name="TableStyleMedium2",
        showRowStripes=True,
        showFirstColumn=False,
        showLastColumn=False,
    )
    ws.add_table(table)


def _write_quality_sheet(ws, quality: dict[str, Any]) -> None:
    ws.append(["Data Quality Check", "Value"])
    _style_header(ws, 1, 2)
    for key, value in quality.items():
        if key == "Missing values by column":
            continue
        ws.append([key, value])

    row = ws.max_row + 2
    ws.cell(row, 1, "Missing Values by Column")
    ws.cell(row, 1).font = Font(bold=True)
    ws.cell(row + 1, 1, "Column")
    ws.cell(row + 1, 2, "Missing Count")
    _style_header(ws, row + 1, 2)
    for column, count in quality["Missing values by column"].items():
        ws.append([column, count])

    ws.freeze_panes = "A2"
    _set_widths(ws)
    ws.conditional_formatting.add(
        f"B2:B{ws.max_row}",
        ColorScaleRule(
            start_type="min",
            start_color="DCFCE7",
            end_type="max",
            end_color="FEE2E2",
        ),
    )


def _write_summary_sheet(
    ws,
    result: AnalysisResult,
    quality: dict[str, Any],
    schema: AnalysisSchema,
    cleaned: pd.DataFrame,
) -> None:
    ws.append(["Report Summary", "Value"])
    _style_header(ws, 1, 2)
    for label, value in result.kpis.items():
        ws.append([label, value])

    if schema.revenue_column:
        column = cleaned.columns.get_loc(schema.revenue_column) + 1
        letter = get_column_letter(column)
        ws["B2"] = f"=SUM('Cleaned Data'!{letter}2:{letter}{len(cleaned) + 1})"
        ws["B4"] = f"=AVERAGE('Cleaned Data'!{letter}2:{letter}{len(cleaned) + 1})"

    row = ws.max_row + 2
    ws.cell(row, 1, "Data Quality")
    ws.cell(row, 1).font = Font(bold=True)
    for key, value in quality.items():
        if key != "Missing values by column":
            row += 1
            ws.cell(row, 1, key)
            ws.cell(row, 2, value)

    row += 2
    ws.cell(row, 1, "Numeric Summary")
    ws.cell(row, 1).font = Font(bold=True)
    start = row + 1
    ws.cell(start, 1, "Statistic")
    for column_offset, column in enumerate(result.numeric_summary.columns, 2):
        ws.cell(start, column_offset, column)
    _style_header(ws, start, len(result.numeric_summary.columns) + 1)
    for row_offset, statistic in enumerate(result.numeric_summary.index, 1):
        ws.cell(start + row_offset, 1, statistic)
        for column_offset, column in enumerate(
            result.numeric_summary.columns, 2
        ):
            ws.cell(
                start + row_offset,
                column_offset,
                result.numeric_summary.loc[statistic, column],
            )

    ws.freeze_panes = "A2"
    _set_widths(ws)


def _write_pivot_sheet(
    ws,
    frame: pd.DataFrame,
    schema: AnalysisSchema,
) -> PivotRanges:
    ws.append(["Pivot Tables"])
    ws["A1"].font = Font(size=14, bold=True)
    row = 3
    ranges = PivotRanges()

    if (
        schema.date_column
        and schema.revenue_column
        and schema.product_column
    ):
        pivot = pd.pivot_table(
            frame,
            index=frame[schema.date_column].dt.to_period("M").astype(str),
            columns=schema.product_column,
            values=schema.revenue_column,
            aggfunc="sum",
            fill_value=0,
        )
        ws.cell(row, 1, "Monthly Revenue by Product")
        ws.cell(row, 1).font = Font(bold=True)
        monthly_header_row = row + 1
        end_row, end_column = _write_dataframe(
            ws, pivot.reset_index(), start_row=monthly_header_row
        )
        _add_table(
            ws,
            "MonthlyPivot",
            end_row,
            end_column,
            start_row=monthly_header_row,
        )
        row = end_row + 3
        ranges.monthly = PivotRange(
            monthly_header_row,
            end_row,
            end_column,
        )

    if schema.customer_column and schema.revenue_column:
        pivot = frame.pivot_table(
            index=schema.customer_column,
            values=schema.revenue_column,
            aggfunc="sum",
        ).sort_values(schema.revenue_column, ascending=False)
        ws.cell(row, 1, "Revenue by Customer")
        ws.cell(row, 1).font = Font(bold=True)
        customer_header_row = row + 1
        end_row, end_column = _write_dataframe(
            ws, pivot.reset_index(), start_row=customer_header_row
        )
        _add_table(
            ws,
            "CustomerPivot",
            end_row,
            end_column,
            start_row=customer_header_row,
        )
        ranges.customer = PivotRange(
            customer_header_row,
            end_row,
            end_column,
        )

    return ranges


def _create_chart_images(
    result: AnalysisResult,
    folder: Path,
) -> list[tuple[Path, str]]:
    images: list[tuple[Path, str]] = []
    sns.set_theme(style="whitegrid")

    folder_path = Path(folder)
    if not result.top_products.empty:
        figure, axis = plt.subplots(figsize=(7, 4))
        sns.barplot(
            x=result.top_products.values,
            y=result.top_products.index,
            ax=axis,
            palette="Blues_r",
        )
        axis.set_title("Top 10 Products by Revenue")
        axis.set_xlabel("Revenue")
        axis.set_ylabel("Product")
        figure.tight_layout()
        path = folder_path / "top_products.png"
        figure.savefig(path, dpi=160)
        plt.close(figure)
        images.append((path, "top_products"))

    if not result.monthly.empty:
        figure, axis = plt.subplots(figsize=(7, 4))
        sns.lineplot(
            x=result.monthly.index,
            y=result.monthly.values,
            marker="o",
            ax=axis,
        )
        axis.set_title("Monthly Revenue Trend")
        axis.tick_params(axis="x", rotation=45)
        figure.tight_layout()
        path = folder_path / "monthly.png"
        figure.savefig(path, dpi=160)
        plt.close(figure)
        images.append((path, "monthly"))

    if not result.top_customers.empty:
        figure, axis = plt.subplots(figsize=(7, 4))
        result.top_customers.head(8).plot(kind="pie", ax=axis, autopct="%1.0f%%")
        axis.set_title("Top Customer Revenue")
        axis.set_ylabel("")
        figure.tight_layout()
        path = folder_path / "customers.png"
        figure.savefig(path, dpi=160)
        plt.close(figure)
        images.append((path, "customers"))

    return images


def _write_dashboard(
    ws,
    result: AnalysisResult,
    schema: AnalysisSchema,
    chart_folder: Path,
    pivot_sheet,
    pivot_ranges: PivotRanges,
) -> None:
    ws["A1"] = "Executive Dashboard"
    ws["A1"].font = Font(size=18, bold=True, color="FFFFFF")
    ws["A1"].fill = PatternFill("solid", fgColor="1F4E78")
    ws.merge_cells("A1:H1")

    kpi_row = 3
    for offset, (label, value) in enumerate(result.kpis.items()):
        column = 1 + offset * 2
        ws.cell(kpi_row, column, label)
        ws.cell(kpi_row, column).font = Font(bold=True, color="1F4E78")
        ws.cell(kpi_row + 1, column, value)
        ws.cell(kpi_row + 1, column).font = Font(size=14, bold=True)
        ws.merge_cells(
            start_row=kpi_row + 1,
            start_column=column,
            end_row=kpi_row + 1,
            end_column=column + 1,
        )

    chart_paths = _create_chart_images(result, chart_folder)
    for path, label in chart_paths:
        image = ExcelImage(path)
        image.width = 480
        image.height = 270
        anchor = "A7" if label == "top_products" else (
            "I7" if label == "monthly" else "A22"
        )
        ws.add_image(image, anchor)

    if pivot_ranges.monthly:
        chart = LineChart()
        chart.title = "Monthly Revenue by Product"
        chart.style = 13
        chart.y_axis.title = "Revenue"
        chart.x_axis.title = "Month"
        chart.height = 9
        chart.width = 16
        monthly = pivot_ranges.monthly
        chart.add_data(
            Reference(
                pivot_sheet,
                min_col=2,
                max_col=monthly.end_column,
                min_row=monthly.header_row,
                max_row=monthly.end_row,
            ),
            titles_from_data=True,
        )
        chart.set_categories(
            Reference(
                pivot_sheet,
                min_col=1,
                min_row=monthly.header_row + 1,
                max_row=monthly.end_row,
            )
        )
        ws.add_chart(chart, "A22")

    if pivot_ranges.customer:
        chart = BarChart()
        chart.type = "bar"
        chart.title = "Revenue by Customer"
        chart.style = 10
        chart.x_axis.title = "Revenue"
        chart.y_axis.title = "Customer"
        chart.height = 9
        chart.width = 16
        customer = pivot_ranges.customer
        chart.add_data(
            Reference(
                pivot_sheet,
                min_col=2,
                min_row=customer.header_row,
                max_row=customer.end_row,
            ),
            titles_from_data=True,
        )
        chart.set_categories(
            Reference(
                pivot_sheet,
                min_col=1,
                min_row=customer.header_row + 1,
                max_row=customer.end_row,
            )
        )
        ws.add_chart(chart, "I22")

    ws.column_dimensions["A"].width = 18
    ws.column_dimensions["I"].width = 18


def build_excel_report(
    input_path: str | Path,
    output_path: str | Path,
    config: CleaningConfig | None = None,
) -> dict[str, Any]:
    input_path = Path(input_path)
    output_path = Path(output_path)
    if output_path.suffix.lower() != ".xlsx":
        output_path = output_path.with_suffix(".xlsx")

    raw = load_input(input_path)
    cleaned, quality = clean_dataframe(raw, config)
    cleaned, schema = prepare_analysis(cleaned)
    result = analyze(cleaned, schema)

    workbook = Workbook()
    workbook.remove(workbook.active)

    raw_sheet = workbook.create_sheet("Raw Data")
    raw_end_row, raw_end_column = _write_dataframe(raw_sheet, raw)
    _add_table(raw_sheet, "RawData", raw_end_row, raw_end_column)

    cleaned_sheet = workbook.create_sheet("Cleaned Data")
    cleaned_end_row, cleaned_end_column = _write_dataframe(cleaned_sheet, cleaned)
    _add_table(cleaned_sheet, "CleanedData", cleaned_end_row, cleaned_end_column)

    quality_sheet = workbook.create_sheet("Data Quality")
    _write_quality_sheet(quality_sheet, quality)

    summary_sheet = workbook.create_sheet("Summary")
    _write_summary_sheet(summary_sheet, result, quality, schema, cleaned)

    pivot_sheet = workbook.create_sheet("Pivot Tables")
    pivot_ranges = _write_pivot_sheet(pivot_sheet, cleaned, schema)

    with tempfile.TemporaryDirectory() as chart_folder:
        dashboard_sheet = workbook.create_sheet("Dashboard")
        _write_dashboard(
            dashboard_sheet,
            result,
            schema,
            Path(chart_folder),
            pivot_sheet,
            pivot_ranges,
        )

        for sheet in workbook.worksheets:
            sheet.sheet_view.showGridLines = False
            sheet.sheet_properties.pageSetUpPr.fitToPage = True

        if schema.revenue_column:
            revenue_column = cleaned.columns.get_loc(schema.revenue_column) + 1
            letter = get_column_letter(revenue_column)
            cleaned_sheet.conditional_formatting.add(
                f"{letter}2:{letter}{cleaned_end_row}",
                ColorScaleRule(
                    start_type="min",
                    start_color="FEE2E2",
                    mid_type="percentile",
                    mid_value=50,
                    mid_color="FEF3C7",
                    end_type="max",
                    end_color="DCFCE7",
                ),
            )

        output_path.parent.mkdir(parents=True, exist_ok=True)
        workbook.save(output_path)
    return {
        "output_path": str(output_path),
        "raw_rows": len(raw),
        "cleaned_rows": len(cleaned),
        "quality": quality,
        "kpis": result.kpis,
    }
