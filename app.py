
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel
import edge_tts
import tempfile
import os

app = FastAPI(title="Nilsagor AI Voice API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

class VoiceRequest(BaseModel):
    text: str
    voice: str = "bn-BD-NabanitaNeural"

@app.get("/")
def home():
    return {"message": "Nilsagor AI Voice API is running"}

@app.post("/tts")
async def generate_voice(data: VoiceRequest):
    if not data.text.strip():
        return {"error": "Please enter text"}

    voices = [
        "bn-BD-NabanitaNeural",
        "bn-BD-PradeepNeural"
    ]

    if data.voice not in voices:
        return {"error": "Invalid voice"}

    temp = tempfile.NamedTemporaryFile(
        suffix=".mp3", delete=False
    )
    path = temp.name
    temp.close()

    try:
        speech = edge_tts.Communicate(
            data.text, data.voice
        )
        await speech.save(path)

        return FileResponse(
            path,
            media_type="audio/mpeg",
            filename="nilsagor-voice.mp3",
            background=None
        )
    except Exception as e:
        if os.path.exists(path):
            os.remove(path)
        return {"error": str(e)}
