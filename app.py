
import os
import tempfile
import subprocess
import urllib.parse

import edge_tts
import httpx
import imageio_ffmpeg

from PIL import Image, ImageDraw, ImageFont
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel
from starlette.background import BackgroundTask


app = FastAPI(title="Nilsagor AI Labs API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# -------------------------
# VOICE GENERATOR
# -------------------------

class VoiceRequest(BaseModel):
    text: str
    voice: str = "bn-BD-NabanitaNeural"


@app.get("/")
def home():
    return {
        "message": "Nilsagor AI Labs API is running",
        "status": "online"
    }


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
        suffix=".mp3",
        delete=False
    )

    path = temp.name
    temp.close()

    try:
        speech = edge_tts.Communicate(
            data.text,
            data.voice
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


# -------------------------
# MAGIC HOUR ACCOUNT
# -------------------------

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


# -------------------------
# VIDEO GENERATOR
# -------------------------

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
        return {
            "error": "Free plan supports up to 10 seconds"
        }

    if data.style not in ["2d", "3d"]:
        return {"error": "Style must be 2d or 3d"}

    if data.aspect_ratio not in ["16:9", "9:16", "1:1"]:
        return {"error": "Invalid aspect ratio"}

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
        "style": {
            "prompt": prompt
        }
    }

    async with httpx.AsyncClient(timeout=90) as client:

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


# -------------------------
# VIDEO STATUS
# -------------------------

@app.get("/video/status/{project_id}")
async def video_status(project_id: str):

    api_key = os.getenv("MAGIC_HOUR_API_KEY")

    if not api_key:
        return {"error": "API key missing"}

    safe_id = urllib.parse.quote(project_id, safe="")

    async with httpx.AsyncClient(timeout=30) as client:

        response = await client.get(
            f"https://api.magichour.ai/v1/video-projects/{safe_id}",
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


# -------------------------
# CREATE NIL SAGOR LOGO
# -------------------------

def create_watermark(path):

    logo = Image.new(
        "RGBA",
        (440, 110),
        (0, 0, 0, 0)
    )

    draw = ImageDraw.Draw(logo)

    draw.rounded_rectangle(
        (2, 2, 438, 108),
        radius=25,
        fill=(10, 25, 75, 220)
    )

    draw.ellipse(
        (12, 14, 98, 96),
        fill=(255, 255, 255, 255)
    )

    try:
        font_big = ImageFont.truetype(
            "DejaVuSans-Bold.ttf", 30
        )

        font_small = ImageFont.truetype(
            "DejaVuSans-Bold.ttf", 22
        )

    except OSError:
        font_big = ImageFont.load_default()
        font_small = ImageFont.load_default()

    draw.text(
        (35, 28),
        "N",
        fill=(20, 70, 190, 255),
        font=font_big
    )

    draw.text(
        (112, 22),
        "Nilsagor",
        fill=(255, 255, 255, 255),
        font=font_big
    )

    draw.text(
        (115, 65),
        "AI Labs",
        fill=(255, 210, 40, 255),
        font=font_small
    )

    logo.save(path)


# -------------------------
# CLEANUP TEMP FILES
# -------------------------

def cleanup_files(paths):

    for path in paths:
        try:
            if os.path.exists(path):
                os.remove(path)
        except OSError:
            pass


# -------------------------
# VIDEO DOWNLOAD + WATERMARK
# -------------------------

@app.get("/video/download/{project_id}")
async def download_video(project_id: str):

    api_key = os.getenv("MAGIC_HOUR_API_KEY")

    if not api_key:
        return {"error": "API key missing"}

    files = []

    try:

        safe_id = urllib.parse.quote(project_id, safe="")

        async with httpx.AsyncClient(
            timeout=180,
            follow_redirects=True
        ) as client:

            # Get project status

            status_response = await client.get(
                f"https://api.magichour.ai/v1/video-projects/{safe_id}",
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Accept": "application/json"
                }
            )

            if status_response.status_code != 200:
                return {
                    "error": "Could not get video status"
                }

            video_data = status_response.json()

            if video_data.get("status") != "complete":
                return {
                    "error": "Video is not ready"
                }

            # Find signed download URL

            download_url = (
                video_data.get("download", {}).get("url")
            )

            if not download_url:
                downloads = video_data.get("downloads", [])

                if downloads:
                    download_url = downloads[0].get("url")

            if not download_url:
                return {
                    "error": "Download URL not found"
                }

            # Download original video directly.
            # Do not modify the signed URL.

            video_temp = tempfile.NamedTemporaryFile(
                suffix=".mp4",
                delete=False
            )

            video_path = video_temp.name
            video_temp.close()
            files.append(video_path)

            async with client.stream(
                "GET",
                download_url
            ) as video_response:

                if video_response.status_code != 200:
                    return {
                        "error": "Original video download failed",
                        "status": video_response.status_code
                    }

                with open(video_path, "wb") as f:
                    async for chunk in video_response.aiter_bytes():
                        f.write(chunk)

        # Create logo file

        logo_temp = tempfile.NamedTemporaryFile(
            suffix=".png",
            delete=False
        )

        logo_path = logo_temp.name
        logo_temp.close()
        files.append(logo_path)

        create_watermark(logo_path)

        # Create final video file

        output_temp = tempfile.NamedTemporaryFile(
            suffix=".mp4",
            delete=False
        )

        output_path = output_temp.name
        output_temp.close()
        files.append(output_path)

        # FFmpeg watermark processing

        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()

        command = [
            ffmpeg,
            "-y",
            "-loglevel", "error",

            "-i", video_path,
            "-i", logo_path,

            "-filter_complex",
            "[1:v]scale=180:-1,format=rgba,"
            "colorchannelmixer=aa=0.88[wm];"
            "[0:v][wm]overlay=W-w-18:18",

            "-map", "0:v:0",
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
            text=True,
            timeout=300
        )

        if result.returncode != 0:
            return {
                "error": "Watermark processing failed",
                "details": result.stderr[-1500:]
            }

        if not os.path.exists(output_path):
            return {
                "error": "Final video was not created"
            }

        if os.path.getsize(output_path) == 0:
            return {
                "error": "Final video is empty"
            }

        # Return branded video

        return FileResponse(
            output_path,
            media_type="video/mp4",
            filename="Nilsagor-AI-Labs.mp4",
            background=BackgroundTask(
                cleanup_files,
                files
            )
        )

    except subprocess.TimeoutExpired:
        cleanup_files(files)

        return {
            "error": "Video processing timed out. Please try again."
        }

    except Exception as e:
        cleanup_files(files)

        return {
            "error": "Video download or processing failed",
            "details": str(e)
        }
