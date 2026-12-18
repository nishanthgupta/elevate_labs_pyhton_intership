from pathlib import Path

from report_generator import build_excel_report


def main() -> None:
    folder = Path(__file__).with_name("samples")
    folder.mkdir(exist_ok=True)
    build_excel_report(
        folder / "sales_data.csv",
        folder / "advanced_report.xlsx",
    )


if __name__ == "__main__":
    main()
