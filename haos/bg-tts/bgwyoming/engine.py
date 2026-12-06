"""Thread-safe wrapper around the bgmtts and bgmtts2 synthesizers."""

import asyncio
import logging
import os
from dataclasses import dataclass, field
from typing import Any, Optional

import numpy as np

_LOGGER = logging.getLogger(__name__)

# Both bgmtts models output float32 mono at 24 kHz
SAMPLE_RATE = 24000
SAMPLE_WIDTH = 2  # bytes (16-bit PCM on the wire)
CHANNELS = 1

# The two Hugging Face models that can be served side by side:
#   bgmtts  — https://huggingface.co/monydochev/bgmtts  (12 MB, 2 voices)
#   bgmtts2 — https://huggingface.co/monydochev/bgmtts2 (45 MB or 15 MB, 5 voices)
ENGINES = ("bgmtts", "bgmtts2")

# bgmtts 0.3.2 / bgmtts2 0.4.1 dropped the base (100 MB) and large (238 MB) stress
# models: the small one (18 MB) is the only one and is better on new text.
LEGACY_STRESS_SIZES = {"base": "small", "large": "small"}


@dataclass(frozen=True)
class Voice:
    """One voice offered to Wyoming clients, served by one of the two models."""

    id: str  # what Home Assistant sends back in Synthesize
    engine: str  # which bgmtts package serves it
    engine_voice: str  # the name that package expects
    description: str  # shown to the user
    aliases: tuple[str, ...] = field(default_factory=tuple)


# The newer bgmtts2 model serves the plain names (it is the successor of bgmtts and
# keeps the same first two voices in spirit); the original model stays available as
# "classic-*" so nothing is lost.
VOICES: tuple[Voice, ...] = (
    Voice("woman", "bgmtts2", "woman", "Жена / Woman", ("жена", "zhenа", "woman1", "v2-woman")),
    Voice("man", "bgmtts2", "man", "Мъж / Man", ("мъж", "mazh", "man1", "v2-man")),
    Voice("woman2", "bgmtts2", "woman2", "Жена 2 — топъл и спокоен / Woman 2 (warm, calm)", ("жена2", "v2-woman2")),
    Voice("man2", "bgmtts2", "man2", "Мъж 2 — нисък и мек / Man 2 (low, soft)", ("мъж2", "v2-man2")),
    Voice("woman3", "bgmtts2", "woman3", "Жена 3 — ясен и енергичен / Woman 3 (clear, lively)", ("жена3", "v2-woman3")),
    Voice(
        "classic-woman",
        "bgmtts",
        "woman",
        "Класическа жена / Classic woman (bgmtts 1)",
        ("жена-класика", "класическажена", "v1-woman", "woman-v1", "bgmtts-woman", "woman-classic"),
    ),
    Voice(
        "classic-man",
        "bgmtts",
        "man",
        "Класически мъж / Classic man (bgmtts 1)",
        ("мъж-класика", "класическимъж", "v1-man", "man-v1", "bgmtts-man", "man-classic"),
    ),
)

DEFAULT_VOICE = "woman"

_VOICE_BY_ID = {voice.id: voice for voice in VOICES}
_VOICE_BY_ALIAS = {alias: voice for voice in VOICES for alias in voice.aliases}

# Prefixes a client may put in front of a voice id (e.g. "bgmtts2-woman2")
_VOICE_PREFIXES = ("bgmtts2-", "bgmtts-", "bg-tts-", "bgvoice-", "v1-", "v2-")


def parse_models(models: Optional[Any]) -> tuple[str, ...]:
    """Normalize the requested models into a tuple of engine names."""
    if models is None:
        return ENGINES
    if isinstance(models, str):
        models = [m.strip() for m in models.split(",")]

    selected: list[str] = []
    for model in models:
        key = str(model).strip().lower()
        if key in ("", "both", "all", "bgmtts+bgmtts2"):
            for engine in ENGINES:
                if engine not in selected:
                    selected.append(engine)
            continue
        engine = {"bgmtts1": "bgmtts", "bgmtts2": "bgmtts2", "bgmtts": "bgmtts"}.get(key)
        if engine is None:
            raise ValueError(f"Unknown model '{model}', use one of {ENGINES} or 'both'")
        if engine not in selected:
            selected.append(engine)

    return tuple(selected) if selected else ENGINES


def normalize_voice_key(name: str) -> str:
    return name.strip().lower().replace("_", "-").replace(" ", "")


def resolve_voice(name: Optional[str], default: str = DEFAULT_VOICE) -> Voice:
    """Map a Wyoming voice/speaker name to one of the served voices."""
    if not name:
        return _VOICE_BY_ID[default]

    key = normalize_voice_key(name)
    voice = _VOICE_BY_ID.get(key) or _VOICE_BY_ALIAS.get(key)
    if voice is not None:
        return voice

    # Ids may be prefixed, e.g. "bgmtts2-woman2" or "bg-tts-man"
    for prefix in _VOICE_PREFIXES:
        if key.startswith(prefix):
            stripped = key[len(prefix) :]
            voice = _VOICE_BY_ID.get(stripped) or _VOICE_BY_ALIAS.get(stripped)
            if voice is not None:
                return voice

    _LOGGER.warning("Unknown voice '%s', using default '%s'", name, default)
    return _VOICE_BY_ID[default]


class BgVoiceEngine:
    """Loads the requested bgmtts models once and serializes synthesis requests."""

    def __init__(
        self,
        models: Optional[Any] = None,
        stress: Optional[str] = "small",
        speed: float = 1.0,
        threads: int = 0,
        model_dir: Optional[str] = None,
        bgmtts2_small: bool = False,
    ) -> None:
        self.speed = speed
        self._lock = asyncio.Lock()

        if stress in ("none", ""):
            stress = None
        elif stress in LEGACY_STRESS_SIZES:
            _LOGGER.warning(
                "Stress model '%s' was removed, using '%s' instead", stress, LEGACY_STRESS_SIZES[stress]
            )
            stress = LEGACY_STRESS_SIZES[stress]

        if model_dir:
            model_dir = os.path.abspath(os.path.expanduser(model_dir))

        self._engines: dict[str, Any] = {}
        for engine in parse_models(models):
            if engine == "bgmtts":
                from bgmtts import TTS  # lazy: heavy imports

                _LOGGER.info(
                    "Loading bgmtts (stress=%s, threads=%s, model_dir=%s)...",
                    stress or "dictionary only",
                    threads or "auto",
                    model_dir or "Hugging Face cache",
                )
                self._engines[engine] = TTS(stress=stress, threads=threads, model_dir=model_dir)
            else:
                from bgmtts2 import TTS  # lazy: heavy imports

                _LOGGER.info(
                    "Loading bgmtts2 (%s model, stress=%s, threads=%s, model_dir=%s)...",
                    "15 MB" if bgmtts2_small else "45 MB",
                    stress or "dictionary only",
                    threads or "auto",
                    model_dir or "Hugging Face cache",
                )
                self._engines[engine] = TTS(
                    stress=stress, threads=threads, model_dir=model_dir, small=bgmtts2_small
                )

            _LOGGER.info("%s ready", engine)

        _LOGGER.info(
            "Serving %d voices: %s",
            len(self.voices),
            ", ".join(voice.id for voice in self.voices),
        )

    @property
    def models(self) -> tuple[str, ...]:
        return tuple(self._engines)

    @property
    def voices(self) -> tuple[Voice, ...]:
        """Voices of the models that are actually loaded."""
        return tuple(voice for voice in VOICES if voice.engine in self._engines)

    def _pick(self, voice: Voice) -> tuple[Any, str]:
        """Engine + engine voice for a requested voice, falling back when a model is off."""
        engine = self._engines.get(voice.engine)
        if engine is not None:
            return engine, voice.engine_voice

        # The voice belongs to a model that is not loaded — use the same voice
        # from the other model if it exists (e.g. "woman" while only bgmtts runs).
        for candidate in self.voices:
            if candidate.engine_voice == voice.engine_voice:
                _LOGGER.warning(
                    "Model '%s' is not enabled, serving voice '%s' from '%s'",
                    voice.engine,
                    voice.id,
                    candidate.engine,
                )
                return self._engines[candidate.engine], candidate.engine_voice

        raise ValueError(
            f"Voice '{voice.id}' needs the model '{voice.engine}', which is not enabled "
            f"(enabled: {', '.join(self._engines)})"
        )

    async def synthesize(self, text: str, voice: Optional[str], speed: Optional[float] = None) -> bytes:
        """Synthesize text to 16-bit PCM mono bytes at SAMPLE_RATE."""
        speed = speed if speed is not None else self.speed
        spec = resolve_voice(voice, DEFAULT_VOICE)
        engine, engine_voice = self._pick(spec)

        def _run() -> np.ndarray:
            return engine.synth(text, voice=engine_voice, speed=speed)

        async with self._lock:  # one synthesis at a time (CPU friendly)
            audio = await asyncio.to_thread(_run)

        # float32 [-1, 1] -> int16 PCM
        pcm = np.clip(audio, -1.0, 1.0)
        pcm = (pcm * 32767.0).astype(np.int16)
        return pcm.tobytes()
