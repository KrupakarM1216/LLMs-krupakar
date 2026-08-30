# Voice Notes → Action Items

A FastAPI web app that turns a recorded or uploaded voice memo into a transcript, concise summary, key points, and structured action items. It uses the Gemini API for both audio transcription and LLM analysis.

## Features

- Record in the browser, upload an audio file, or paste an existing transcript.
- Gemini audio transcription with automatic language handling.
- Schema-constrained output: summary, key points, action task, owner, deadline, and priority.
- Thoughtful edge-case handling: empty/oversized/unsupported audio, no detected speech, malformed model output, and provider failures.
- Batch process up to five uploads and download the combined result as a shareable Markdown note.
- Uploaded audio is held only in a temporary local file and its Gemini Files API copy is deleted after transcription.

## Setup

Requires Python 3.10+ and a Gemini API key from [Google AI Studio](https://aistudio.google.com/app/apikey).

```bash
python -m venv .venv
# Windows PowerShell
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Set `GEMINI_API_KEY` in `.env`, then run:

```bash
uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000.

## Architecture

`Browser → FastAPI → Gemini transcription → Gemini structured JSON → Browser`

The browser never receives the API key. The app validates file type and size before making an API request. The prompt expressly prevents invented owners/deadlines, while a JSON schema and defensive normalization keep results predictable.

## Models

Defaults are `gemini-3.5-flash-lite` for audio and note analysis. Override `GEMINI_TRANSCRIPTION_MODEL` or `GEMINI_LLM_MODEL` in `.env` if your account uses different available models.

## Limitations

- Accuracy depends on recording quality, language, and the selected Gemini models.
- Action extraction is assistive; verify deadlines and assignments before acting on them.
- The shareable export is Markdown (easy to copy into Notion, GitHub, Slack, or a document). Browser print can be used to save the displayed note as PDF.
