"""Wyoming event handler and TCP server for bgmtts."""

import argparse
import asyncio
import logging
from typing import Optional, Sequence

from wyoming.audio import AudioChunk, AudioStop
from wyoming.error import Error
from wyoming.event import Event
from wyoming.info import Attribution, Describe, Info, TtsProgram, TtsVoice
from wyoming.server import AsyncEventHandler, AsyncServer
from wyoming.tts import Synthesize

from . import __version__
from .engine import (
    CHANNELS,
    DEFAULT_VOICE,
    SAMPLE_RATE,
    SAMPLE_WIDTH,
    VOICES,
    BgVoiceEngine,
    Voice,
    resolve_voice,
)

_LOGGER = logging.getLogger(__name__)

# Keep the program name "bgmtts": Home Assistant derives the tts entity id from it,
# so existing automations (tts.bgmtts) keep working when bgmtts2 is added.
PROGRAM_NAME = "bgmtts"
PROGRAM_DESCRIPTION = "Bulgarian text-to-speech (bgmtts, bgmtts2 & bgmtts3)"
DEFAULT_ATTRIBUTION = Attribution(name="monydochev/bgmtts", url="https://huggingface.co/monydochev/bgmtts")
ATTRIBUTIONS = {
    "bgmtts": Attribution(name="monydochev/bgmtts", url="https://huggingface.co/monydochev/bgmtts"),
    "bgmtts2": Attribution(name="monydochev/bgmtts2", url="https://huggingface.co/monydochev/bgmtts2"),
    "bgmtts3": Attribution(name="monydochev/bgmtts3", url="https://huggingface.co/monydochev/bgmtts3"),
}

# 100 ms chunks of 16-bit mono at 24 kHz
CHUNK_BYTES = int(SAMPLE_RATE * 0.1) * SAMPLE_WIDTH * CHANNELS


def build_info(voices: Sequence[Voice] = VOICES) -> Info:
    """Build the Wyoming info message.

    Every served voice is advertised as a separate TtsVoice so Home Assistant lists all
    of them in the Assist TTS voice dropdown. Languages: Bulgarian natively; English
    words get English sounds on the bgmtts3 voices (espeak-ng) and a Bulgarian-flavoured
    reading on the older ones.
    """
    return Info(
        tts=[
            TtsProgram(
                name=PROGRAM_NAME,
                description=PROGRAM_DESCRIPTION,
                attribution=DEFAULT_ATTRIBUTION,
                installed=True,
                version=__version__,
                voices=[
                    TtsVoice(
                        name=voice.id,
                        description=voice.description,
                        attribution=ATTRIBUTIONS.get(voice.engine, DEFAULT_ATTRIBUTION),
                        installed=True,
                        version=__version__,
                        languages=["bg", "en"],
                    )
                    for voice in voices
                ],
            )
        ]
    )


class BgVoiceEventHandler(AsyncEventHandler):
    """Handles one Wyoming client connection."""

    def __init__(self, tts_engine: BgVoiceEngine, default_voice: str, speed: float, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.engine = tts_engine
        self.default_voice = default_voice
        self.speed = speed
        self._info = build_info(tts_engine.voices)

    async def handle_event(self, event: Event) -> bool:
        if Describe.is_type(event.type):
            await self.write_event(self._info.event())
            return True

        if Synthesize.is_type(event.type):
            await self._synthesize(Synthesize.from_event(event))
            return True

        _LOGGER.debug("Ignoring event: %s", event.type)
        return True

    async def _synthesize(self, synthesize: Synthesize) -> None:
        text = synthesize.text.strip()
        requested = None
        if synthesize.voice is not None:
            requested = synthesize.voice.name or synthesize.voice.speaker
        voice = resolve_voice(requested, self.default_voice)

        _LOGGER.info("Synthesize (voice=%s / %s): %s", voice.id, voice.engine, text[:120])

        try:
            if text:
                pcm = await self.engine.synthesize(text, voice.id, self.speed)
                for i in range(0, len(pcm), CHUNK_BYTES):
                    chunk = AudioChunk(
                        rate=SAMPLE_RATE,
                        width=SAMPLE_WIDTH,
                        channels=CHANNELS,
                        audio=pcm[i : i + CHUNK_BYTES],
                    )
                    await self.write_event(chunk.event())
        except asyncio.CancelledError:
            raise
        except Exception as err:  # noqa: BLE001
            _LOGGER.exception("Synthesis failed")
            await self.write_event(Error(text=f"Synthesis failed: {err}").event())
        finally:
            await self.write_event(AudioStop().event())


class BgVoiceServer:
    """Wraps the Wyoming TCP server with a shared bgmtts engine."""

    def __init__(
        self,
        uri: str,
        engine: BgVoiceEngine,
        default_voice: str,
        speed: float,
        discover: bool = False,
        discover_name: str = "bgmtts",
    ) -> None:
        self.uri = uri
        self.engine = engine
        self.default_voice = default_voice
        self.speed = speed
        self.discover = discover
        self.discover_name = discover_name

    async def run(self) -> None:
        server = AsyncServer.from_uri(self.uri)
        handler_factory = _make_handler_factory(self.engine, self.default_voice, self.speed)

        if self.discover:
            from urllib.parse import urlparse

            from wyoming.zeroconf import HomeAssistantZeroconf

            port = urlparse(self.uri).port
            if port is None:
                _LOGGER.warning("--discover requires a tcp:// URI with a port; skipping mDNS")
            else:
                zeroconf_server = HomeAssistantZeroconf(port=port, name=self.discover_name)
                await zeroconf_server.register_server()
                _LOGGER.info("Announced '%s' via mDNS (_wyoming._tcp) at %s:%s", self.discover_name, zeroconf_server.host, port)

        _LOGGER.info("Serving Wyoming TTS '%s' on %s (%s)", PROGRAM_NAME, self.uri, ", ".join(self.engine.models))
        await server.run(handler_factory)


def _make_handler_factory(engine: BgVoiceEngine, default_voice: str, speed: float):
    def factory(reader, writer):
        return BgVoiceEventHandler(engine, default_voice, speed, reader, writer)

    return factory


def main() -> None:
    parser = argparse.ArgumentParser(description="Wyoming text-to-speech server for bgmtts")
    parser.add_argument(
        "--uri",
        default="tcp://0.0.0.0:10300",
        help="Wyoming URI to bind (default: tcp://0.0.0.0:10300)",
    )
    parser.add_argument(
        "--models",
        default="both",
        help="Models to serve: 'all' (13 voices), 'both' (default: bgmtts2 + bgmtts, 7 voices), "
        "'bgmtts3' (6 voices), 'bgmtts2' (5 voices), 'bgmtts' (2 classic voices) "
        "or a comma separated list of them",
    )
    parser.add_argument(
        "--voice",
        default=DEFAULT_VOICE,
        choices=[voice.id for voice in VOICES],
        help=f"Default voice when the client does not request one (default: {DEFAULT_VOICE})",
    )
    parser.add_argument(
        "--stress",
        default="small",
        choices=["none", "small", "base", "large"],
        help="Stress prediction model (default: small, 18 MB — the only one since bgmtts 0.3.2 / "
        "bgmtts2 0.4.1; 'base' and 'large' are legacy aliases for it)",
    )
    parser.add_argument(
        "--speed",
        type=float,
        default=1.0,
        help="Speech rate multiplier (default: 1.0)",
    )
    parser.add_argument(
        "--threads",
        type=int,
        default=0,
        help="onnxruntime threads per model (0 = auto)",
    )
    parser.add_argument(
        "--model-dir",
        default=None,
        help="Folder with the .onnx files of the models (bgmtts3 in its bgmtts3/ subfolder); "
        "default: download from Hugging Face and cache",
    )
    parser.add_argument(
        "--bgmtts2-small",
        action="store_true",
        help="Use the 15 MB copy of bgmtts2 (text.fp16 + decoder.mix) instead of the 45 MB one",
    )
    parser.add_argument(
        "--bgmtts3-small",
        action="store_true",
        help="Use the 18 MB copy of bgmtts3 (text.fp16 + prosody.fp16 + decoder.mix) instead of the 52 MB one",
    )
    parser.add_argument(
        "--discover",
        action="store_true",
        help="Announce the service via mDNS (zeroconf) so Home Assistant can auto-discover it",
    )
    parser.add_argument(
        "--discover-name",
        default="bgmtts",
        help="mDNS service name used for discovery (default: bgmtts)",
    )
    parser.add_argument("--debug", action="store_true", help="Verbose logging")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.INFO,
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )

    engine = BgVoiceEngine(
        models=args.models,
        stress=None if args.stress == "none" else args.stress,
        speed=args.speed,
        threads=args.threads,
        model_dir=args.model_dir,
        bgmtts2_small=args.bgmtts2_small,
        bgmtts3_small=args.bgmtts3_small,
    )
    server = BgVoiceServer(
        args.uri,
        engine,
        args.voice,
        args.speed,
        discover=args.discover,
        discover_name=args.discover_name,
    )

    try:
        asyncio.run(server.run())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
