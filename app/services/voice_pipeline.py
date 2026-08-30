"""Audio transcription and structured voice-note analysis."""
import json
import time
from pathlib import Path
from typing import Any

from google.genai import types
from app.services.gemini_client import LLM_MODEL, TRANSCRIPTION_MODEL, client

NOTE_SCHEMA = {"type": "object", "properties": {"answer": {"type": "string"}, "summary": {"type": "string"}, "key_points": {"type": "array", "items": {"type": "string"}}, "action_items": {"type": "array", "items": {"type": "object", "properties": {"task": {"type": "string"}, "owner": {"type": "string"}, "due_date": {"type": "string"}, "priority": {"type": "string", "enum": ["high", "medium", "low"]}}, "required": ["task", "owner", "due_date", "priority"]}}}, "required": ["answer", "summary", "key_points", "action_items"]}
SYSTEM_PROMPT = """You turn voice notes into reliable work notes. If the transcript asks a question, give a concise, accurate and helpful answer in the answer field. Otherwise, give a short helpful response based on the note. Use only information in the transcript for owners and deadlines: use \"Unassigned\" or \"Not specified\" when absent. Extract every explicit commitment as a concise action. If there are no actions, return an empty list. Be careful with corrections and negations."""

def transcribe_audio(audio_path: Path) -> str:
    uploaded_file = None
    try:
        uploaded_file = client.files.upload(file=str(audio_path))
        uploaded_file = _wait_for_active_file(uploaded_file)
        response = client.models.generate_content(model=TRANSCRIPTION_MODEL, contents=[uploaded_file])
        transcript = (response.text or "").strip()
        # Some browser WebM recordings are better handled by Flash's general
        # audio-understanding path than the dedicated transcription endpoint.
        if not transcript:
            fallback = client.models.generate_content(
                model=LLM_MODEL,
                contents=[uploaded_file, "Transcribe this audio accurately. Return only the spoken words, with no commentary."],
            )
            transcript = (fallback.text or "").strip()
        if not transcript: raise ValueError("No speech could be detected. Try a clearer or longer recording.")
        return transcript
    finally:
        if uploaded_file:
            try: client.files.delete(name=uploaded_file.name)
            except Exception: pass

def _wait_for_active_file(uploaded_file: Any) -> Any:
    """Wait briefly until Gemini has made a microphone upload ready for inference."""
    deadline = time.monotonic() + 45
    while time.monotonic() < deadline:
        state = getattr(getattr(uploaded_file, "state", None), "name", None)
        if state == "ACTIVE" or state is None:
            return uploaded_file
        if state == "FAILED":
            raise ValueError("Gemini could not read this audio file. Try exporting it as WAV or MP3.")
        time.sleep(1)
        uploaded_file = client.files.get(name=uploaded_file.name)
    raise ValueError("Gemini is taking too long to prepare this recording. Please try again.")

def create_note(transcript: str) -> dict[str, Any]:
    response = client.models.generate_content(model=LLM_MODEL, contents=transcript, config=types.GenerateContentConfig(system_instruction=SYSTEM_PROMPT, response_mime_type="application/json", response_json_schema=NOTE_SCHEMA, temperature=0.15))
    try: note = json.loads(response.text)
    except (TypeError, json.JSONDecodeError) as error: raise ValueError("Gemini returned an unreadable note. Please try again.") from error
    actions = []
    for item in note.get("action_items", []):
        if isinstance(item, dict) and str(item.get("task", "")).strip():
            actions.append({"task": str(item["task"]).strip(), "owner": str(item.get("owner") or "Unassigned").strip(), "due_date": str(item.get("due_date") or "Not specified").strip(), "priority": str(item.get("priority") or "medium").lower()})
    summary = str(note.get("summary") or "No summary was generated.").strip()
    answer = str(note.get("answer") or summary).strip()
    return {"answer": answer, "summary": summary, "key_points": [str(point).strip() for point in note.get("key_points", []) if str(point).strip()], "action_items": actions}
