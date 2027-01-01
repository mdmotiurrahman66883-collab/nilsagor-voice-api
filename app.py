

import httpx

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
