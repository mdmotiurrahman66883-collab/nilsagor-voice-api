from fastapi.responses import Response
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel
from starlette.background import BackgroundTask
import edge_tts
import httpx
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
            background=BackgroundTask(os.remove, path)
        )
    except Exception as e:
        if os.path.exists(path):
            os.remove(path)
        return {"error": str(e)}

@app.get("/video/account")
async def video_account():
    api_key = os.getenv("MAGIC_HOUR_API_KEY")

    if not api_key:
        return {"error": "Magic Hour API key is missing"}

    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.get(
            "https://api.magichour.ai/v1/account",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Accept": "application/json"
            }
        )

    if response.status_code != 200:
        return {
            "error": "Magic Hour connection failed",
            "status": response.status_code
        }

    return response.json()
class VideoRequest(BaseModel):
    prompt: str
    style: str = "2d"
    duration: int = 5
    aspect_ratio: str = "16:9"


@app.post("/video/generate")
async def generate_video(data: VideoRequest):
    api_key = os.getenv("MAGIC_HOUR_API_KEY")

    if not api_key:
        return {"error": "API key missing"}

    if not data.prompt.strip():
        return {"error": "Please enter a prompt"}

    if data.duration < 1 or data.duration > 10:
        return {"error": "Free plan supports up to 10 seconds"}

    if data.style not in ["2d", "3d"]:
        return {"error": "Style must be 2d or 3d"}

    prompt = (
        f"{data.style} animated cartoon video. "
        f"{data.prompt}. "
        "High quality animation, consistent characters."
    )

    payload = {
        "end_seconds": data.duration,
        "aspect_ratio": data.aspect_ratio,
        "model": "ltx-2.5",
        "resolution": "480p",
        "style": {"prompt": prompt}
    }

    async with httpx.AsyncClient(timeout=60) as client:
        response = await client.post(
            "https://api.magichour.ai/v1/text-to-video",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json"
            },
            json=payload
        )

    if response.status_code not in [200, 201, 202]:
        return {
            "error": "Video generation failed",
            "details": response.text
        }

    return response.json()


@app.get("/video/status/{project_id}")
async def video_status(project_id: str):
    api_key = os.getenv("MAGIC_HOUR_API_KEY")

    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.get(
            f"https://api.magichour.ai/v1/video-projects/{project_id}",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Accept": "application/json"
            }
        )

    if response.status_code != 200:
        return {
            "error": "Could not check video",
            "status": response.status_code
        }

    return response.json()
@app.get("/video/download/{project_id}")
async def download_video(project_id: str):
    api_key = os.getenv("MAGIC_HOUR_API_KEY")

    if not api_key:
        return {"error": "API key missing"}

    async with httpx.AsyncClient(timeout=60) as client:
        status_response = await client.get(
            f"https://api.magichour.ai/v1/video-projects/{project_id}",
            headers={"Authorization": f"Bearer {api_key}"}
        )

        if status_response.status_code != 200:
            return {"error": "Could not get video"}

        video_data = status_response.json()

        if video_data.get("status") != "complete":
            return {"error": "Video is not ready"}

        download_url = video_data.get("download", {}).get("url")

        if not download_url:
            return {"error": "Download URL not found"}

        video_response = await client.get(download_url)

        if video_response.status_code != 200:
            return {"error": "Video download failed"}

        return Response(
            content=video_response.content,
            media_type="video/mp4",
            headers={
                "Content-Disposition": 'attachment; filename="nilsagor-video.mp4"'
            }
        )
