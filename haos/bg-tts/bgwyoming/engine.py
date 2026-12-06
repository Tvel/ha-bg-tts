"""Thread-safe wrapper around the bgmtts synthesizer."""

import asyncio
import logging
import os
from typing import Optional

import numpy as np

_LOGGER = logging.getLogger(__name__)

# bgmtts outputs float32 mono at 24 kHz
SAMPLE_RATE = 24000
SAMPLE_WIDTH = 2  # bytes (16-bit PCM on the wire)
CHANNELS = 1

# bgmtts 0.3.2 dropped the base (100 MB) and large (238 MB) stress models: the small
# one (18 MB) is better on new text. Old configurations are mapped onto it.
LEGACY_STRESS_SIZES = {"base": "small", "large": "small"}

VOICE_ALIASES = {
    "woman": "woman",
    "жена": "woman",
    "zhenа": "woman",
    "man": "man",
    "мъж": "man",
    "mazh": "man",
}


def resolve_voice(name: Optional[str], default: str) -> str:
    """Map a Wyoming voice/speaker name to a bgmtts voice."""
    if not name:
        return default

    key = name.strip().lower()
    if key in VOICE_ALIASES:
        return VOICE_ALIASES[key]

    # Voice ids may be prefixed (e.g. "bgmtts-woman")
    for suffix, voice in (("-woman", "woman"), ("-man", "man"), ("_woman", "woman"), ("_man", "man")):
        if key.endswith(suffix):
            return voice

    _LOGGER.warning("Unknown voice '%s', using default '%s'", name, default)
    return default


class BgVoiceEngine:
    """Loads the bgmtts models once and serializes synthesis requests."""

    def __init__(
        self,
        stress: Optional[str] = "small",
        speed: float = 1.0,
        threads: int = 0,
        model_dir: Optional[str] = None,
    ) -> None:
        self.speed = speed
        self._lock = asyncio.Lock()

        from bgmtts import TTS  # lazy: heavy imports

        if stress in ("none", ""):
            stress = None
        elif stress in LEGACY_STRESS_SIZES:
            new_size = LEGACY_STRESS_SIZES[stress]
            _LOGGER.warning(
                "Stress model '%s' was removed in bgmtts 0.3.2, using '%s' instead", stress, new_size
            )
            stress = new_size

        if model_dir:
            model_dir = os.path.abspath(os.path.expanduser(model_dir))

        _LOGGER.info(
            "Loading bgmtts (stress=%s, threads=%s, model_dir=%s)...",
            stress or "dictionary only",
            threads or "auto",
            model_dir or "Hugging Face cache",
        )
        self._tts = TTS(stress=stress, threads=threads, model_dir=model_dir)
        _LOGGER.info("bgmtts ready")

    async def synthesize(self, text: str, voice: str, speed: Optional[float] = None) -> bytes:
        """Synthesize text to 16-bit PCM mono bytes at SAMPLE_RATE."""
        speed = speed if speed is not None else self.speed

        def _run() -> np.ndarray:
            return self._tts.synth(text, voice=voice, speed=speed)

        async with self._lock:  # one synthesis at a time (CPU friendly)
            audio = await asyncio.to_thread(_run)

        # float32 [-1, 1] -> int16 PCM
        pcm = np.clip(audio, -1.0, 1.0)
        pcm = (pcm * 32767.0).astype(np.int16)
        return pcm.tobytes()
