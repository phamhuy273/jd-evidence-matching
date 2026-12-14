import asyncio
import hmac
import json
import logging
import os
import time

from fastapi import APIRouter, WebSocket
from starlette.websockets import WebSocketDisconnect
from websockets.exceptions import ConnectionClosed, InvalidStatus

from engine.infrastructure import live_transcribe as live

router = APIRouter()
logger = logging.getLogger(__name__)


async def upload(client, provider, finishing):
    byte_count = 0
    started = time.monotonic()
    while True:
        frame = await client.receive()
        if frame["type"] == "websocket.disconnect":
            raise WebSocketDisconnect()
        data = frame.get("bytes")
        if data is None and frame.get("text") == "finish":
            finishing.set()
            await live.end_audio(provider)
            return
        if not data or len(data) % 2 or len(data) > live.FRAME_BYTES:
            raise ValueError("Invalid audio frame")
        byte_count += len(data)
        if byte_count > min(live.MAX_AUDIO_BYTES, (time.monotonic() - started + 2) * 32000):
            raise ValueError("Audio limit")
        await live.send_audio(provider, data)


async def download(client, provider, finishing):
    has_final = False
    pending_interim = False
    while True:
        try:
            raw = await asyncio.wait_for(provider.recv(), timeout=0.8)
        except TimeoutError:
            if finishing.is_set() and has_final and not pending_interim:
                await client.send_json({"type": "finished"})
                return
            continue
        message = json.loads(raw)
        for event in live.transcript_events(message):
            pending_interim = event["type"] == "interim"
            has_final |= not pending_interim
            await client.send_json(event)
        content = message.get("serverContent", {})
        if message.get("goAway"):
            raise RuntimeError("Live session ending")
        if finishing.is_set() and content.get("turnComplete"):
            await client.send_json({"type": "finished"})
            return



@router.websocket("/api/v1/internal/interviews/voice/live")
async def transcribe(client: WebSocket):
    # The public-facing Spring relay verifies ownership and consent for each capture.
    expected = os.getenv("EVI_INTERNAL_TOKEN", "").strip()
    actual = client.headers.get("X-Internal-Token", "")
    enabled = os.getenv("EVI_LIVE_TRANSCRIBE_ENABLED", "").lower() == "true"
    if not enabled or not expected or not hmac.compare_digest(actual.encode(), expected.encode()):
        await client.close(code=1008)
        return

    await client.accept()
    tasks = []
    try:
        async with asyncio.timeout(80):
            async with live.connect_live() as provider:
                setup = json.loads(await asyncio.wait_for(provider.recv(), timeout=10))
                if "setupComplete" not in setup:
                    raise RuntimeError("Live setup rejected")
                await client.send_json({"type": "ready"})
                finishing = asyncio.Event()
                reader = asyncio.create_task(download(client, provider, finishing))
                writer = asyncio.create_task(upload(client, provider, finishing))
                tasks = [reader, writer]
                done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
                for task in done:
                    task.result()
                if writer in done:
                    await asyncio.wait_for(reader, timeout=5)
    except WebSocketDisconnect:
        return
    except Exception as error:
        kind = "LIVE_UNAVAILABLE"
        if (isinstance(error, InvalidStatus) and error.response.status_code == 429
                or isinstance(error, ConnectionClosed) and error.rcvd and error.rcvd.code == 1013):
            kind = "LIVE_RATE_LIMIT"
        logger.info("Evi Live ended with %s", type(error).__name__)
        try:
            await client.send_json({"type": "error", "code": kind})
        except (RuntimeError, WebSocketDisconnect, OSError):
            return
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
    try:
        await client.close()
    except (RuntimeError, WebSocketDisconnect, OSError):
        pass

