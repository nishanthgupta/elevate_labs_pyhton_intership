from pathlib import Path

import fitz
import pyttsx3
from gtts import gTTS


SAMPLE_TEXT = (
    "Welcome to the PDF to Audiobook Converter sample. "
    "This text was extracted from a PDF and converted to spoken audio."
)


def create_sample_pdf(path: Path) -> None:
    document = fitz.open()
    first_page = document.new_page()
    first_page.insert_textbox(
        fitz.Rect(72, 72, 540, 240),
        SAMPLE_TEXT,
        fontsize=14,
        fontname="helv",
    )
    document.new_page()
    document.save(path)
    document.close()


def create_sample_audio(path: Path) -> None:
    engine = pyttsx3.init()
    engine.setProperty("volume", 0.85)
    engine.setProperty("rate", 180)
    engine.save_to_file(SAMPLE_TEXT, str(path))
    engine.runAndWait()


def create_sample_mp3(path: Path) -> None:
    gTTS(text=SAMPLE_TEXT, lang="en", slow=False).save(str(path))


def main() -> None:
    samples = Path(__file__).with_name("samples")
    samples.mkdir(exist_ok=True)
    create_sample_pdf(samples / "sample.pdf")
    create_sample_audio(samples / "sample.wav")
    create_sample_mp3(samples / "sample.mp3")


if __name__ == "__main__":
    main()
