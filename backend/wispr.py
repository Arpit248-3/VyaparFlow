"""Wispr Flow audio transport. Business interpretation stays downstream."""

import asyncio
import json
import struct
from base64 import b64encode
from io import BytesIO
from shutil import which
from subprocess import TimeoutExpired, run
from urllib.parse import quote
from wave import Error
from wave import open as open_wav

from starlette.websockets import WebSocketDisconnect
from websockets.asyncio.client import connect
from websockets.exceptions import WebSocketException

from backend.config import settings
from backend.providers import InvalidOutput, Unavailable, post

HOST = "platform-api.wisprflow.ai"
PACKET_BYTES = 32000
MAX_PACKETS = 45


def options(language, terms):
    result = {
        "context": {
            "app": {"name": "VyaparFlow", "type": "other"},
            "dictionary_context": terms,
        }
    }
    if language != "auto":
        result["language"] = (
            ["hi", "en"] if language == "hinglish" else [language.split("-")[0]]
        )
    return result


def key():
    value = settings.wispr_flow_api_key
    if not value or not value.get_secret_value().strip():
        raise Unavailable
    return value.get_secret_value().strip()


def wav_16k(data, mime):
    if mime == "audio/wav":
        try:
            with open_wav(BytesIO(data)) as audio:
                if (
                    audio.getframerate(),
                    audio.getnchannels(),
                    audio.getsampwidth(),
                ) == (16000, 1, 2):
                    return data
        except (Error, EOFError):
            raise InvalidOutput from None
    ffmpeg = which("ffmpeg")
    if not ffmpeg:
        raise Unavailable
    try:
        decoded = run(
            [
                ffmpeg,
                "-nostdin",
                "-v",
                "error",
                "-protocol_whitelist",
                "pipe",
                "-f",
                {"audio/webm": "matroska", "audio/ogg": "ogg", "audio/wav": "wav"}[
                    mime
                ],
                "-i",
                "pipe:0",
                "-vn",
                "-t",
                "15.25",
                "-ac",
                "1",
                "-ar",
                "16000",
                "-f",
                "s16le",
                "pipe:1",
            ],
            input=data,
            capture_output=True,
            timeout=6,
            check=False,
        )
    except (OSError, TimeoutExpired):
        raise Unavailable from None
    if (
        decoded.returncode
        or not decoded.stdout
        or len(decoded.stdout) > 15 * PACKET_BYTES
    ):
        raise InvalidOutput
    buffer = BytesIO()
    with open_wav(buffer, "wb") as audio:
        audio.setparams((1, 2, 16000, 0, "NONE", ""))
        audio.writeframes(decoded.stdout)
    return buffer.getvalue()


def transcribe(data, mime, language, terms):
    return post(
        f"https://{HOST}/api/v1/dash/api",
        {"Authorization": "Bearer " + key()},
        {"audio": b64encode(wav_16k(data, mime)).decode(), **options(language, terms)},
        timeout=10,
    )


async def relay(browser, language, terms, normalize):
    """Relay bounded fixed-duration PCM packets using the server API-key endpoint."""
    url = f"wss://{HOST}/api/v1/dash/ws?api_key=" + quote("Bearer " + key(), safe="")
    try:
        async with (
            asyncio.timeout(65),
            connect(
                url, open_timeout=6, close_timeout=1, max_size=64 * 1024, proxy=None
            ) as upstream,
        ):
            await upstream.send(
                json.dumps({"type": "auth", **options(language, terms)})
            )
            while True:
                reply = json.loads(await upstream.recv())
                if reply.get("status") == "auth":
                    break
                if reply.get("status") == "error":
                    raise Unavailable
            await browser.send_json({"type": "ready"})

            async def upload():
                count = 0
                while True:
                    packet = await browser.receive()
                    if packet["type"] == "websocket.disconnect":
                        raise WebSocketDisconnect
                    if packet.get("text") == "commit" and count:
                        await upstream.send(
                            json.dumps({"type": "commit", "total_packets": count})
                        )
                        # Watch for cancellation while awaiting the final provider result.
                        await browser.receive()
                        raise WebSocketDisconnect
                    pcm = packet.get("bytes")
                    if not pcm or len(pcm) != PACKET_BYTES or count >= MAX_PACKETS:
                        raise InvalidOutput
                    peak = max(abs(value) for (value,) in struct.iter_unpack("<h", pcm))
                    await upstream.send(
                        json.dumps(
                            {
                                "type": "append",
                                "position": count,
                                "audio_packets": {
                                    "packets": [b64encode(pcm).decode()],
                                    "volumes": [peak / 32768],
                                    "packet_duration": 1,
                                    "audio_encoding": "wav",
                                    "byte_encoding": "base64",
                                },
                            }
                        )
                    )
                    count += 1

            async def download():
                async for raw in upstream:
                    msg = json.loads(raw)
                    if msg.get("status") == "error":
                        raise Unavailable
                    if msg.get("status") == "text":
                        final = msg.get("final") is True
                        body = msg.get("body") or {}
                        await browser.send_json(
                            {
                                "type": "final" if final else "partial",
                                **normalize(body).model_dump(),
                            }
                        )
                        if final:
                            return
                raise Unavailable

            tasks = [asyncio.create_task(upload()), asyncio.create_task(download())]
            try:
                finished, _ = await asyncio.wait(
                    tasks, return_when=asyncio.FIRST_COMPLETED
                )
                for task in finished:
                    task.result()
            finally:
                for task in tasks:
                    task.cancel()
                await asyncio.gather(*tasks, return_exceptions=True)
    except (
        OSError,
        TimeoutError,
        WebSocketException,
        ValueError,
        TypeError,
        AttributeError,
    ):
        raise Unavailable from None
