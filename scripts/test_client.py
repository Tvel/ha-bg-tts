#!/usr/bin/env python3
"""Test client: connects to the Wyoming TTS server, prints voices, saves audio as WAV.

Usage:
    python scripts/test_client.py "Здравейте! Как сте днес?" [-o out.wav]
        [--uri tcp://127.0.0.1:10300] [--voice NAME] [--describe]

Voices: woman, man, woman2, man2, woman3 (bgmtts2), man3, bgmtts3-woman ... bgmtts3-woman3
(bgmtts3) and classic-woman, classic-man (bgmtts).
"""

import argparse
import asyncio
import io
import sys
import time
import wave

from wyoming.audio import AudioChunk, AudioStop
from wyoming.client import AsyncTcpClient
from wyoming.error import Error
from wyoming.info import Describe, Info
from wyoming.tts import Synthesize, SynthesizeVoice


def parse_uri(uri: str):
    assert uri.startswith("tcp://"), "only tcp:// URIs supported here"
    host, _, port = uri[len("tcp://") :].rpartition(":")
    return host or "127.0.0.1", int(port)


async def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("text", nargs="?", default="Здравейте! Днес е 7 ноември 2026 г. Това е тест.")
    parser.add_argument("-o", "--output", default="test_out.wav")
    parser.add_argument("--uri", default="tcp://127.0.0.1:10300")
    parser.add_argument(
        "--voice",
        default=None,
        help="woman, man, woman2, man2, woman3, man3, bgmtts3-woman ... bgmtts3-woman3, "
        "classic-woman, classic-man (omit to test the server default)",
    )
    parser.add_argument("--describe", action="store_true", help="Only print the info message")
    args = parser.parse_args()

    host, port = parse_uri(args.uri)

    async with AsyncTcpClient(host, port) as client:
        # 1) describe
        await client.write_event(Describe().event())
        event = await client.read_event()
        if event is None or not Info.is_type(event.type):
            print("No info event from server", file=sys.stderr)
            return 1

        info = Info.from_event(event)
        for prog in info.tts:
            print(f"TTS program: {prog.name} v{prog.version} installed={prog.installed}")
            for v in prog.voices:
                print(f"  voice: {v.name!r} ({v.description}) languages={v.languages}")
        if args.describe:
            return 0

        # 2) synthesize
        voice = SynthesizeVoice(name=args.voice) if args.voice else None
        t0 = time.monotonic()
        await client.write_event(Synthesize(text=args.text, voice=voice).event())

        frames = io.BytesIO()
        wav: wave.Wave_write | None = None
        seconds = 0.0
        while True:
            event = await client.read_event()
            if event is None:
                print("Connection lost", file=sys.stderr)
                return 1

            if Error.is_type(event.type):
                print(f"ERROR from server: {Error.from_event(event).text}", file=sys.stderr)
                return 1

            if AudioChunk.is_type(event.type):
                chunk = AudioChunk.from_event(event)
                if wav is None:
                    wav = wave.open(frames, "wb")
                    wav.setframerate(chunk.rate)
                    wav.setsampwidth(chunk.width)
                    wav.setnchannels(chunk.channels)
                wav.writeframes(chunk.audio)
                seconds += chunk.seconds
            elif AudioStop.is_type(event.type):
                break

    elapsed = time.monotonic() - t0
    if wav is None:
        print("No audio received", file=sys.stderr)
        return 1

    wav.close()
    with open(args.output, "wb") as f:
        f.write(frames.getvalue())
    print(f"Wrote {args.output}: {seconds:.2f}s audio in {elapsed:.2f}s (RTF {elapsed / max(seconds, 1e-9):.3f})")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
