"""Gemini Live transport. Audio frames stay in memory."""
import base64
import json
import os
from contextlib import asynccontextmanager

from websockets.asyncio.client import connect

ENDPOINT = (
    "wss://generativelanguage.googleapis.com/ws/"
    "google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent"
)
MODEL = "gemini-transcribe-live-1"
FRAME_BYTES = 3200
MAX_AUDIO_BYTES = 60 * 32000


@asynccontextmanager
async def connect_live(model=MODEL, modality="TEXT", language="vi-VN"):
    key = os.environ.get("EVI_LIVE_API_KEY", "").strip()
    if not key:
        raise RuntimeError("Missing Live API credential")
    setup = {
        "model": f"models/{model}",
        "generationConfig": {"responseModalities": [modality]},
    }
    if modality == "TEXT":
        setup["inputAudioTranscription"] = {"languageCodes": [language]}
    async with connect(ENDPOINT, additional_headers={"x-goog-api-key": key},
                       open_timeout=10, close_timeout=2, max_queue=8, max_size=131072) as socket:
        await socket.send(json.dumps({"setup": setup}))
        yield socket


async def send_audio(socket, data):
    await socket.send(json.dumps({"realtimeInput": {"audio": {
        "data": base64.b64encode(data).decode("ascii"),
        "mimeType": "audio/pcm;rate=16000",
    }}}))


async def end_audio(socket):
    await socket.send('{"realtimeInput":{"audioStreamEnd":true}}')


def transcript_events(message):
    content = message.get("serverContent", {})
    for key, kind in (("interimInputTranscription", "interim"), ("inputTranscription", "final")):
        value = content.get(key, {})
        line = value.get("text", "").strip()
        if line:
            yield {"type": kind, "text": line[:8000]}

