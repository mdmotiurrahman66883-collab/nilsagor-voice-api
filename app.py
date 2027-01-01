import os
import tempfile
import subprocess
import shutil
from pathlib import Path
from urllib.parse import quote

import httpx
import edge_tts
import imageio_ffmpeg

from PIL import Image
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field
from starlette.background import BackgroundTask


app = FastAPI(title="Nilsagor AI Labs - Voice & Video API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

API_KEY = os.getenv("MAGIC_HOUR_API_KEY")
MAGIC_HOUR_URL = "https://api.magichour.ai"

BASE_DIR = Path(__file__).resolve().parent
LOGO_PATH = BASE_DIR / "nilsagor-logo.png"


class VoiceRequest(BaseModel):
    text: str
    voice: str = "bn-BD-NabanitaNeural"


class VideoRequest(BaseModel):
    prompt: str
    style: str = "2d"
    duration: int = Field(default=5, ge=1, le=10)
    aspect_ratio: str = "16:9"


class VideoVoiceRequest(BaseModel):
    project_id: str
    narration: str
    voice: str = "bn-BD-NabanitaNeural"


def validate_voice(voice):
    if voice not in [
        "bn-BD-NabanitaNeural",
        "bn-BD-PradeepNeural"
    ]:
        raise HTTPException(
            status_code=400,
            detail="Unsupported voice"
        )


@app.get("/")
async def home():
    return {
        "status": "online",
        "app": "Nilsagor AI Labs",
        "message": "AI Voice and Video API is running"
    }


@app.post("/tts")
async def generate_voice(request: VoiceRequest):
    if not request.text.strip():
        raise HTTPException(status_code=400, detail="Text is required")

    validate_voice(request.voice)

    temp_path = tempfile.mktemp(suffix=".mp3")

    try:
        communicate = edge_tts.Communicate(
            request.text,
            request.voice
        )
        await communicate.save(temp_path)

        return FileResponse(
            temp_path,
            media_type="audio/mpeg",
            filename="nilsagor-ai-voice.mp3",
            background=BackgroundTask(
                lambda: os.path.exists(temp_path) and os.remove(temp_path)
            )
        )

    except Exception as e:
        if os.path.exists(temp_path):
            os.remove(temp_path)
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/video/account")
async def video_account():
    if not API_KEY:
        return JSONResponse(
            status_code=500,
            content={"error": "MAGIC_HOUR_API_KEY is missing in Render"}
        )

    try:
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.get(
                f"{MAGIC_HOUR_URL}/v1/account",
                headers={
                    "Authorization": f"Bearer {API_KEY}",
                    "Accept": "application/json"
                }
            )

        return JSONResponse(
            status_code=response.status_code,
            content=response.json()
        )

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/video/generate")
async def generate_video(request: VideoRequest):
    if not API_KEY:
        raise HTTPException(
            status_code=500,
            detail="MAGIC_HOUR_API_KEY is missing in Render"
        )

    if not request.prompt.strip():
        raise HTTPException(status_code=400, detail="Prompt is required")

    if request.style.lower() not in ["2d", "3d"]:
        raise HTTPException(
            status_code=400,
            detail="Style must be 2d or 3d"
        )

    payload = {
        "end_seconds": request.duration,
        "aspect_ratio": request.aspect_ratio,
        "model": "ltx-2.5",
        "resolution": "480p",
        "style": {
            "prompt": f"{request.style} cartoon animation. {request.prompt}"
        }
    }

    try:
        async with httpx.AsyncClient(timeout=120) as client:
            response = await client.post(
                f"{MAGIC_HOUR_URL}/v1/text-to-video",
                headers={
                    "Authorization": f"Bearer {API_KEY}",
                    "Content-Type": "application/json",
                    "Accept": "application/json"
                },
                json=payload
            )

        if response.status_code not in [200, 201, 202]:
            return JSONResponse(
                status_code=response.status_code,
                content={
                    "error": "Video generation failed",
                    "details": response.text
                }
            )

        return response.json()

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/video/status/{project_id}")
async def video_status(project_id: str):
    if not API_KEY:
        raise HTTPException(status_code=500, detail="API key missing")

    try:
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.get(
                f"{MAGIC_HOUR_URL}/v1/video-projects/{quote(project_id, safe='')}",
                headers={
                    "Authorization": f"Bearer {API_KEY}",
                    "Accept": "application/json"
                }
            )

        if response.status_code != 200:
            return JSONResponse(
                status_code=response.status_code,
                content={
                    "error": "Could not check video",
                    "details": response.text
                }
            )

        return response.json()

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


def prepare_logo(output_path):
    if not LOGO_PATH.is_file():
        raise FileNotFoundError(
            "nilsagor-logo.png is missing. Upload it beside app.py in GitHub."
        )

    with Image.open(LOGO_PATH) as image:
        image = image.convert("RGBA")

        alpha = image.getchannel("A")
        bbox = alpha.getbbox()

        if bbox:
            image = image.crop(bbox)

        image.thumbnail((700, 260), Image.Resampling.LANCZOS)
        image.save(output_path, "PNG")


def add_logo_to_video(video_path, logo_path, output_path):
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()

    command = [
        ffmpeg,
        "-y",
        "-loglevel", "error",
        "-i", video_path,
        "-i", logo_path,
        "-filter_complex",
        "[1:v]scale=130:-1,format=rgba,"
        "colorchannelmixer=aa=0.92[wm];"
        "[0:v][wm]overlay=W-w-18:18:format=auto[v]",
        "-map", "[v]",
        "-map", "0:a?",
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-crf", "23",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "128k",
        "-movflags", "+faststart",
        output_path
    ]

    result = subprocess.run(
        command,
        capture_output=True,
        text=True
    )

    if result.returncode != 0:
        raise RuntimeError(result.stderr or "FFmpeg failed")


def add_logo_and_voice(video_path, logo_path, voice_path, output_path):
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()

    command = [
        ffmpeg,
        "-y",
        "-loglevel", "error",
        "-stream_loop", "-1",
        "-i", video_path,
        "-i", logo_path,
        "-i", voice_path,
        "-filter_complex",
        "[1:v]scale=130:-1,format=rgba,"
        "colorchannelmixer=aa=0.92[wm];"
        "[0:v][wm]overlay=W-w-18:18:format=auto[v]",
        "-map", "[v]",
        "-map", "2:a:0",
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-crf", "23",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "128k",
        "-shortest",
        "-movflags", "+faststart",
        output_path
    ]

    result = subprocess.run(
        command,
        capture_output=True,
        text=True
    )

    if result.returncode != 0:
        raise RuntimeError(
            result.stderr or "FFmpeg voice merge failed"
        )


async def get_original_video(project_id, video_path):
    async with httpx.AsyncClient(timeout=120) as client:
        response = await client.get(
            f"{MAGIC_HOUR_URL}/v1/video-projects/{quote(project_id, safe='')}",
            headers={
                "Authorization": f"Bearer {API_KEY}",
                "Accept": "application/json"
            }
        )

        if response.status_code != 200:
            raise HTTPException(
                status_code=response.status_code,
                detail=f"Could not retrieve project: {response.text}"
            )

        data = response.json()

        download_info = data.get("download") or {}
        download_url = download_info.get("url")

        if not download_url:
            downloads = data.get("downloads") or []
            if downloads:
                download_url = downloads[0].get("url")

        if not download_url:
            raise HTTPException(
                status_code=409,
                detail="Video is not ready for download yet"
            )

        video_response = await client.get(download_url)

        if video_response.status_code != 200:
            raise HTTPException(
                status_code=502,
                detail="Could not download original video"
            )

        with open(video_path, "wb") as f:
            f.write(video_response.content)


@app.get("/video/download/{project_id}")
async def download_video(project_id: str):
    if not API_KEY:
        raise HTTPException(status_code=500, detail="API key missing")

    temp_dir = tempfile.mkdtemp(prefix="nilsagor_")

    video_path = os.path.join(temp_dir, "original.mp4")
    logo_path = os.path.join(temp_dir, "logo.png")
    output_path = os.path.join(temp_dir, "nilsagor-ai-video.mp4")

    try:
        await get_original_video(project_id, video_path)

        prepare_logo(logo_path)

        add_logo_to_video(
            video_path,
            logo_path,
            output_path
        )

        return FileResponse(
            output_path,
            media_type="video/mp4",
            filename="Nilsagor-AI-Labs.mp4",
            background=BackgroundTask(
                shutil.rmtree,
                temp_dir,
                ignore_errors=True
            )
        )

    except HTTPException:
        shutil.rmtree(temp_dir, ignore_errors=True)
        raise

    except Exception as e:
        shutil.rmtree(temp_dir, ignore_errors=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/video/download-with-voice")
async def download_video_with_voice(request: VideoVoiceRequest):
    if not API_KEY:
        raise HTTPException(status_code=500, detail="API key missing")

    if not request.narration.strip():
        raise HTTPException(
            status_code=400,
            detail="Please write your story first"
        )

    validate_voice(request.voice)

    temp_dir = tempfile.mkdtemp(prefix="nilsagor_voice_video_")

    video_path = os.path.join(temp_dir, "original.mp4")
    logo_path = os.path.join(temp_dir, "logo.png")
    voice_path = os.path.join(temp_dir, "voice.mp3")
    output_path = os.path.join(temp_dir, "nilsagor-voice-video.mp4")

    try:
        # Download generated cartoon video
        await get_original_video(
            request.project_id,
            video_path
        )

        # Generate Bengali AI voice from user's story
        communicate = edge_tts.Communicate(
            request.narration,
            request.voice
        )
        await communicate.save(voice_path)

        # Prepare Nilsagor logo
        prepare_logo(logo_path)

        # Combine cartoon, logo and narration
        add_logo_and_voice(
            video_path,
            logo_path,
            voice_path,
            output_path
        )

        return FileResponse(
            output_path,
            media_type="video/mp4",
            filename="Nilsagor-AI-Voice-Video.mp4",
            background=BackgroundTask(
                shutil.rmtree,
                temp_dir,
                ignore_errors=True
            )
        )

    except HTTPException:
        shutil.rmtree(temp_dir, ignore_errors=True)
        raise

    except Exception as e:
        shutil.rmtree(temp_dir, ignore_errors=True)
        raise HTTPException(
            status_code=500,
            detail=str(e)
        )
