"""FastAPI application for Voice Notes to Action Items."""
import mimetypes
import subprocess
from pathlib import Path
from tempfile import NamedTemporaryFile
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from app.services.voice_pipeline import create_note, transcribe_audio

BASE_DIR = Path(__file__).resolve().parent
MAX_AUDIO_BYTES = 25 * 1024 * 1024
ALLOWED_AUDIO_TYPES = {"audio/webm", "audio/wav", "audio/mpeg", "audio/mp4", "audio/ogg", "audio/x-wav"}
app = FastAPI(title="Voice Notes to Action Items", version="1.0.0")
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")
class TextRequest(BaseModel): text: str
@app.get("/")
def home(): return FileResponse(BASE_DIR / "static" / "index.html")
@app.get("/health")
def health(): return {"status": "ok"}
@app.post("/api/notes/text")
def note_from_text(request: TextRequest):
    transcript = request.text.strip()
    if len(transcript) < 3: raise HTTPException(400, "Enter a voice-note transcript of at least 3 characters.")
    if len(transcript) > 50_000: raise HTTPException(400, "The transcript is too long. Please split it into smaller notes.")
    return _build_note(transcript)
@app.post("/api/notes/audio")
async def note_from_audio(audio: UploadFile = File(...)):
    if not audio.filename: raise HTTPException(400, "Choose an audio recording first.")
    mime_type = (audio.content_type or mimetypes.guess_type(audio.filename)[0] or "").split(";", 1)[0]
    if mime_type not in ALLOWED_AUDIO_TYPES: raise HTTPException(400, "Use a WebM, WAV, MP3, M4A/MP4, or OGG audio file.")
    contents = await audio.read(MAX_AUDIO_BYTES + 1)
    if not contents: raise HTTPException(400, "The audio file is empty.")
    if len(contents) > MAX_AUDIO_BYTES: raise HTTPException(413, "Audio must be 25 MB or smaller.")
    temp_path = None
    converted_path = None
    try:
        with NamedTemporaryFile(suffix=Path(audio.filename).suffix or ".webm", delete=False) as temporary:
            temporary.write(contents); temp_path = Path(temporary.name)
        # Browser microphone recordings often use a WebM container. Convert it
        # to broadly supported WAV before Gemini reads it.
        audio_path = temp_path
        if mime_type == "audio/webm":
            converted_path = _convert_webm_to_wav(temp_path)
            audio_path = converted_path
        return _build_note(transcribe_audio(audio_path))
    except ValueError as error: raise HTTPException(422, str(error)) from error
    except Exception as error: raise HTTPException(502, "Gemini could not process this recording. Check your API key and try again.") from error
    finally:
        if temp_path: temp_path.unlink(missing_ok=True)
        if converted_path: converted_path.unlink(missing_ok=True)

def _convert_webm_to_wav(input_path: Path) -> Path:
    with NamedTemporaryFile(suffix=".wav", delete=False) as temporary:
        output_path = Path(temporary.name)
    try:
        result = subprocess.run(["ffmpeg", "-y", "-i", str(input_path), "-ar", "16000", "-ac", "1", str(output_path)], capture_output=True, text=True, timeout=30, check=False)
    except FileNotFoundError as error:
        output_path.unlink(missing_ok=True)
        raise ValueError("FFmpeg is required to process browser recordings but was not found.") from error
    except subprocess.TimeoutExpired as error:
        output_path.unlink(missing_ok=True)
        raise ValueError("The browser recording took too long to convert. Please try again.") from error
    if result.returncode != 0 or output_path.stat().st_size < 1000:
        output_path.unlink(missing_ok=True)
        raise ValueError("The recording contains no usable audio. Check your microphone and record for at least 2 seconds.")
    return output_path
def _build_note(transcript: str):
    try: return {"transcript": transcript, **create_note(transcript)}
    except ValueError as error: raise HTTPException(502, str(error)) from error
    except Exception as error: raise HTTPException(502, "Gemini could not create action items. Please try again.") from error
