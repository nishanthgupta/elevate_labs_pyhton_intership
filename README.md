# PDF to Audiobook Converter

A Tkinter desktop app that extracts text from PDFs and converts it to spoken
audio.

## Features

- Browse and load PDF files with PyMuPDF
- Skip empty pages and clean extracted whitespace
- Preview the extracted text
- Adjust playback volume and speech speed
- Play text with pyttsx3
- Export WAV with pyttsx3 or MP3 with gTTS

## Run

```powershell
python -m pip install -r requirements.txt
python app.py
```

The MP3 exporter uses Google's gTTS service and requires internet access.
The WAV exporter and playback work locally with the installed system voice.

## Samples

The `samples` folder contains a two-page PDF and generated WAV/MP3 audio.
The PDF includes one empty page so the empty-page handling can be tested.
