import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from report_generator import CleaningConfig, build_excel_report


class ExcelReportApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Advanced Excel Report Generator")
        self.root.geometry("820x620")
        self.root.minsize(700, 520)

        self.input_path = tk.StringVar()
        self.output_path = tk.StringVar()
        self.remove_duplicates = tk.BooleanVar(value=True)
        self.fill_missing = tk.BooleanVar(value=True)
        self.infer_dates = tk.BooleanVar(value=True)
        self.status = tk.StringVar(value="Choose a CSV or Excel file.")

        self._build_ui()

    def _build_ui(self) -> None:
        main = ttk.Frame(self.root, padding=16)
        main.pack(fill=tk.BOTH, expand=True)
        ttk.Label(
            main,
            text="Advanced Excel Report Generator",
            font=("TkDefaultFont", 16, "bold"),
        ).pack(anchor=tk.W)

        input_row = ttk.Frame(main)
        input_row.pack(fill=tk.X, pady=(14, 6))
        ttk.Label(input_row, text="Input").pack(side=tk.LEFT)
        ttk.Entry(input_row, textvariable=self.input_path).pack(
            side=tk.LEFT, fill=tk.X, expand=True, padx=8
        )
        ttk.Button(input_row, text="Browse", command=self.browse_input).pack(
            side=tk.LEFT
        )

        output_row = ttk.Frame(main)
        output_row.pack(fill=tk.X, pady=6)
        ttk.Label(output_row, text="Output").pack(side=tk.LEFT)
        ttk.Entry(output_row, textvariable=self.output_path).pack(
            side=tk.LEFT, fill=tk.X, expand=True, padx=8
        )
        ttk.Button(output_row, text="Save As", command=self.browse_output).pack(
            side=tk.LEFT
        )

        options = ttk.LabelFrame(main, text="Cleaning options", padding=8)
        options.pack(fill=tk.X, pady=10)
        ttk.Checkbutton(
            options,
            text="Remove duplicate rows",
            variable=self.remove_duplicates,
        ).pack(side=tk.LEFT)
        ttk.Checkbutton(
            options,
            text="Fill missing values",
            variable=self.fill_missing,
        ).pack(side=tk.LEFT, padx=12)
        ttk.Checkbutton(
            options,
            text="Infer date columns",
            variable=self.infer_dates,
        ).pack(side=tk.LEFT)

        preview = ttk.LabelFrame(main, text="Data preview", padding=8)
        preview.pack(fill=tk.BOTH, expand=True)
        self.preview = tk.Text(preview, wrap=tk.NONE, height=18)
        self.preview.pack(fill=tk.BOTH, expand=True)

        actions = ttk.Frame(main)
        actions.pack(fill=tk.X, pady=(10, 4))
        self.generate_button = ttk.Button(
            actions, text="Generate Report", command=self.generate_report
        )
        self.generate_button.pack(side=tk.RIGHT)
        ttk.Label(main, textvariable=self.status).pack(anchor=tk.W, pady=(8, 0))

    def browse_input(self) -> None:
        path = filedialog.askopenfilename(
            title="Choose input data",
            filetypes=(
                ("Data files", "*.csv *.xlsx *.xls"),
                ("CSV", "*.csv"),
                ("Excel", "*.xlsx *.xls"),
            ),
        )
        if path:
            self.input_path.set(path)
            default = path.rsplit(".", 1)[0] + "_report.xlsx"
            self.output_path.set(default)
            self._load_preview(path)

    def browse_output(self) -> None:
        path = filedialog.asksaveasfilename(
            title="Save Excel report",
            defaultextension=".xlsx",
            filetypes=(("Excel workbook", "*.xlsx"),),
        )
        if path:
            self.output_path.set(path)

    def _load_preview(self, path: str) -> None:
        try:
            from report_generator import load_input

            frame = load_input(path)
        except Exception as exc:
            messagebox.showerror("Unable to load input", str(exc))
            return

        self.preview.delete("1.0", tk.END)
        self.preview.insert("1.0", frame.head(25).to_string(index=False))
        self.status.set(
            f"Loaded {len(frame)} rows and {len(frame.columns)} columns."
        )

    def _set_busy(self, busy: bool) -> None:
        state = tk.DISABLED if busy else tk.NORMAL
        self.generate_button.configure(state=state)

    def generate_report(self) -> None:
        input_path = self.input_path.get().strip()
        output_path = self.output_path.get().strip()
        if not input_path:
            messagebox.showwarning("Missing input", "Choose a CSV or Excel file.")
            return
        if not output_path:
            messagebox.showwarning("Missing output", "Choose a report output path.")
            return

        config = CleaningConfig(
            remove_duplicates=self.remove_duplicates.get(),
            fill_missing=self.fill_missing.get(),
            infer_dates=self.infer_dates.get(),
        )
        self._set_busy(True)
        self.status.set("Generating report...")

        def run() -> None:
            try:
                result = build_excel_report(input_path, output_path, config)
            except Exception as exc:
                self.root.after(0, lambda: self._failed(str(exc)))
            else:
                self.root.after(0, lambda: self._succeeded(result))

        threading.Thread(target=run, daemon=True).start()

    def _succeeded(self, result: dict) -> None:
        self._set_busy(False)
        self.status.set(
            f"Report created: {result['output_path']} "
            f"({result['cleaned_rows']} cleaned rows)"
        )
        messagebox.showinfo("Report generated", self.status.get())

    def _failed(self, message: str) -> None:
        self._set_busy(False)
        self.status.set("Report generation failed.")
        messagebox.showerror("Report error", message)


def main() -> None:
    root = tk.Tk()
    ExcelReportApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
