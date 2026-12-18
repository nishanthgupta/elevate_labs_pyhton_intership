import os
import re
import threading
import tkinter as tk
from dataclasses import dataclass
from tkinter import filedialog, messagebox, ttk

import fitz
import pyttsx3

try:
    from gtts import gTTS
except ImportError:
    gTTS = None


@dataclass(frozen=True)
class PdfContent:
    text: str
    page_count: int
    empty_page_count: int


def clean_text(text: str) -> str:
    """Normalize PDF text while preserving paragraph breaks."""
    text = text.replace("\u00a0", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"[ \t]*\n[ \t]*", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def extract_pdf(path: str) -> PdfContent:
    if not os.path.isfile(path):
        raise FileNotFoundError(f"PDF not found: {path}")

    with fitz.open(path) as document:
        page_count = document.page_count
        page_texts = []
        empty_page_count = 0

        for page in document:
            page_text = clean_text(page.get_text("text"))
            if page_text:
                page_texts.append(page_text)
            else:
                empty_page_count += 1

    return PdfContent(
        text="\n\n".join(page_texts),
        page_count=page_count,
        empty_page_count=empty_page_count,
    )


class PdfAudiobookApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("PDF to Audiobook Converter")
        self.root.geometry("760x620")
        self.root.minsize(650, 540)

        self.pdf_path = tk.StringVar()
        self.volume = tk.IntVar(value=85)
        self.speed = tk.IntVar(value=180)
        self.export_format = tk.StringVar(value="MP3")
        self.status = tk.StringVar(value="Choose a PDF to begin.")
        self.busy = False

        self._build_ui()

    def _build_ui(self) -> None:
        main = ttk.Frame(self.root, padding=16)
        main.pack(fill=tk.BOTH, expand=True)

        ttk.Label(main, text="PDF to Audiobook Converter", font=("TkDefaultFont", 16, "bold")).pack(
            anchor=tk.W
        )

        file_frame = ttk.Frame(main)
        file_frame.pack(fill=tk.X, pady=(12, 8))
        ttk.Label(file_frame, text="PDF file").pack(side=tk.LEFT)
        ttk.Entry(file_frame, textvariable=self.pdf_path).pack(
            side=tk.LEFT, fill=tk.X, expand=True, padx=8
        )
        ttk.Button(file_frame, text="Browse", command=self.browse_pdf).pack(side=tk.LEFT)

        controls = ttk.LabelFrame(main, text="Audio controls", padding=10)
        controls.pack(fill=tk.X, pady=8)

        volume_row = ttk.Frame(controls)
        volume_row.pack(fill=tk.X)
        ttk.Label(volume_row, text="Volume").pack(side=tk.LEFT)
        ttk.Scale(
            volume_row,
            from_=0,
            to=100,
            orient=tk.HORIZONTAL,
            variable=self.volume,
        ).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=8)
        ttk.Label(volume_row, textvariable=self.volume, width=4).pack(side=tk.LEFT)

        speed_row = ttk.Frame(controls)
        speed_row.pack(fill=tk.X, pady=(8, 0))
        ttk.Label(speed_row, text="Speed").pack(side=tk.LEFT)
        ttk.Scale(
            speed_row,
            from_=100,
            to=250,
            orient=tk.HORIZONTAL,
            variable=self.speed,
        ).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=8)
        ttk.Label(speed_row, textvariable=self.speed, width=4).pack(side=tk.LEFT)
        ttk.Label(speed_row, text="words/min").pack(side=tk.LEFT)

        preview_frame = ttk.LabelFrame(main, text="Extracted text", padding=8)
        preview_frame.pack(fill=tk.BOTH, expand=True, pady=8)
        self.preview = tk.Text(preview_frame, wrap=tk.WORD, height=12)
        self.preview.pack(fill=tk.BOTH, expand=True)

        button_frame = ttk.Frame(main)
        button_frame.pack(fill=tk.X, pady=(8, 4))
        self.load_button = ttk.Button(button_frame, text="Load PDF", command=self.load_pdf)
        self.load_button.pack(side=tk.LEFT)
        self.play_button = ttk.Button(button_frame, text="Play", command=self.play_audio)
        self.play_button.pack(side=tk.LEFT, padx=8)

        ttk.Label(button_frame, text="Export").pack(side=tk.LEFT, padx=(16, 4))
        ttk.Radiobutton(
            button_frame,
            text="MP3",
            value="MP3",
            variable=self.export_format,
        ).pack(side=tk.LEFT)
        ttk.Radiobutton(
            button_frame,
            text="WAV",
            value="WAV",
            variable=self.export_format,
        ).pack(side=tk.LEFT)
        self.export_button = ttk.Button(
            button_frame, text="Export audio", command=self.export_audio
        )
        self.export_button.pack(side=tk.RIGHT)

        ttk.Label(main, textvariable=self.status).pack(anchor=tk.W, pady=(8, 0))

    def browse_pdf(self) -> None:
        path = filedialog.askopenfilename(
            title="Select a PDF",
            filetypes=(("PDF files", "*.pdf"), ("All files", "*.*")),
        )
        if path:
            self.pdf_path.set(path)
            self.load_pdf()

    def load_pdf(self) -> None:
        path = self.pdf_path.get().strip()
        if not path:
            messagebox.showwarning("No PDF selected", "Choose a PDF file first.")
            return

        try:
            content = extract_pdf(path)
        except Exception as exc:
            messagebox.showerror("Unable to read PDF", str(exc))
            return

        self.preview.delete("1.0", tk.END)
        self.preview.insert("1.0", content.text)
        self._content = content

        if content.text:
            empty_note = (
                f", {content.empty_page_count} empty page(s) skipped"
                if content.empty_page_count
                else ""
            )
            self.status.set(
                f"Loaded {content.page_count} page(s){empty_note}. "
                f"{len(content.text)} characters ready."
            )
        else:
            self.status.set("The PDF contains no readable text.")

    def _get_text(self) -> str:
        text = getattr(self, "_content", None)
        if text is None or not text.text:
            messagebox.showwarning("No text", "Load a PDF containing readable text first.")
            return ""
        return text.text

    def _set_busy(self, busy: bool) -> None:
        self.busy = busy
        state = tk.DISABLED if busy else tk.NORMAL
        self.load_button.configure(state=state)
        self.play_button.configure(state=state)
        self.export_button.configure(state=state)

    def _run_thread(self, worker, success_message: str) -> None:
        text = self._get_text()
        if not text:
            return

        self._set_busy(True)
        self.status.set("Processing...")

        def run() -> None:
            try:
                worker(text)
            except Exception as exc:
                self.root.after(0, lambda: self._finish_error(str(exc)))
            else:
                self.root.after(0, lambda: self._finish_success(success_message))

        threading.Thread(target=run, daemon=True).start()

    def _finish_success(self, message: str) -> None:
        self._set_busy(False)
        self.status.set(message)

    def _finish_error(self, message: str) -> None:
        self._set_busy(False)
        self.status.set("Failed.")
        messagebox.showerror("Audio error", message)

    def play_audio(self) -> None:
        def speak(text: str) -> None:
            engine = pyttsx3.init()
            engine.setProperty("volume", self.volume.get() / 100)
            engine.setProperty("rate", self.speed.get())
            engine.say(text)
            engine.runAndWait()

        self._run_thread(speak, "Playback finished.")

    def export_audio(self) -> None:
        output_format = self.export_format.get()
        extension = ".mp3" if output_format == "MP3" else ".wav"
        destination = filedialog.asksaveasfilename(
            title=f"Save {output_format}",
            defaultextension=extension,
            filetypes=((f"{output_format} audio", f"*{extension}"),),
        )
        if not destination:
            return

        def export(text: str) -> None:
            if output_format == "MP3":
                if gTTS is None:
                    raise RuntimeError(
                        "gTTS is unavailable. Install dependencies from requirements.txt."
                    )
                speech = gTTS(
                    text=text,
                    lang="en",
                    slow=self.speed.get() <= 120,
                )
                speech.save(destination)
            else:
                engine = pyttsx3.init()
                engine.setProperty("volume", self.volume.get() / 100)
                engine.setProperty("rate", self.speed.get())
                engine.save_to_file(text, destination)
                engine.runAndWait()

        self._run_thread(export, f"Exported audio to {destination}")


def main() -> None:
    root = tk.Tk()
    PdfAudiobookApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
