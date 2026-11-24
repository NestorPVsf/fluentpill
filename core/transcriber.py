"""Transcribe with OpenAI or Groq, using the other provider when available."""

import io
import time

from config import (
    GROQ_API_KEY,
    GROQ_MODEL,
    WHISPER_LANGUAGE,
    TRANSCRIBE_TIMEOUT_SECONDS,
    TRANSCRIBE_GROQ_ATTEMPTS,
    OPENAI_API_KEY,
    OPENAI_TRANSCRIBE_MODEL,
    OPENAI_TRANSCRIBE_FALLBACK,
    ASR_PRIMARY,
)


class TranscriptionConfigError(ValueError):
    pass


def get_asr_provider() -> str:
    if not (OPENAI_API_KEY or GROQ_API_KEY):
        raise TranscriptionConfigError(
            "Para dictar, configura OPENAI_API_KEY o GROQ_API_KEY en .env.local."
        )
    keys = {"openai": OPENAI_API_KEY, "groq": GROQ_API_KEY}
    if ASR_PRIMARY not in keys:
        raise TranscriptionConfigError("ASR_PRIMARY debe ser openai o groq.")
    if not keys[ASR_PRIMARY]:
        raise TranscriptionConfigError(
            f"ASR_PRIMARY={ASR_PRIMARY} requiere {ASR_PRIMARY.upper()}_API_KEY. "
            "Deja ASR_PRIMARY vacío para usar la clave disponible."
        )
    return ASR_PRIMARY


class Transcriber:
    def __init__(self):
        self.provider = get_asr_provider()
        self.client = None
        self._whisper_prompt: str = ""

    def set_whisper_prompt(self, prompt: str):
        """Set vocabulary prompt to bias Whisper toward known words."""
        self._whisper_prompt = prompt

    def transcribe(self, wav_buffer: io.BytesIO, english: bool = False) -> str:
        """Transcribe WAV audio through the resilience chain.

        Order depends on ASR_PRIMARY and the available keys:
        - openai-primary: OpenAI once, then Groq × TRANSCRIBE_GROQ_ATTEMPTS.
        - groq-primary: Groq × TRANSCRIBE_GROQ_ATTEMPTS
          (backoff 0.5s·attempt between tries), then OpenAI once if
          OPENAI_TRANSCRIBE_FALLBACK and a key is present.
        """
        wav_buffer.seek(0)
        data = wav_buffer.read()
        if len(data) < 100:
            return ""

        if self.provider == "openai":
            try:
                return self._transcribe_openai(data, english)
            except Exception as e:
                if not GROQ_API_KEY:
                    raise
                print(f"[transcriber] provider=openai (primary) FAILED: {type(e).__name__}")
                return self._transcribe_groq_with_retries(data, english)
        try:
            return self._transcribe_groq_with_retries(data, english)
        except Exception:
            if not (OPENAI_TRANSCRIBE_FALLBACK and OPENAI_API_KEY):
                raise
            return self._transcribe_openai(data, english)

    def _transcribe_groq_with_retries(self, data: bytes, english: bool) -> str:
        attempts = max(1, TRANSCRIBE_GROQ_ATTEMPTS)
        for attempt in range(1, attempts):
            try:
                return self._transcribe_groq(data, english)
            except Exception as e:
                print(f"[transcriber] provider=groq attempt {attempt}/{attempts} FAILED: {type(e).__name__}")
                time.sleep(0.5 * attempt)
        return self._transcribe_groq(data, english)

    def _common_kwargs(self, english: bool = False) -> dict:
        kwargs: dict = {
            "file": ("recording.wav", None),  # data filled by caller
            "response_format": "text",
            "temperature": 0.0,
        }
        # "es" anchors Spanish (English tech words come via prompt). Empty
        # WHISPER_LANGUAGE omits the param → the model auto-detects.
        # English practice mode: force "en" and skip the Spanish vocabulary prompt.
        if english:
            kwargs["language"] = "en"
        elif WHISPER_LANGUAGE:
            kwargs["language"] = WHISPER_LANGUAGE
        if self._whisper_prompt and not english:
            kwargs["prompt"] = self._whisper_prompt
        return kwargs

    def _transcribe_groq(self, data: bytes, english: bool = False) -> str:
        if self.client is None:
            from groq import Groq

            self.client = Groq(api_key=GROQ_API_KEY, timeout=TRANSCRIBE_TIMEOUT_SECONDS)
        t0 = time.monotonic()
        kwargs = self._common_kwargs(english)
        kwargs["file"] = ("recording.wav", data)
        kwargs["model"] = GROQ_MODEL
        transcription = self.client.audio.transcriptions.create(**kwargs)
        text = transcription.strip() if isinstance(transcription, str) else str(transcription).strip()
        duration_ms = int((time.monotonic() - t0) * 1000)
        print(f"[transcriber] provider=groq model={GROQ_MODEL} duration={duration_ms}ms chars={len(text)}")
        return text

    def _transcribe_openai(self, data: bytes, english: bool = False) -> str:
        t0 = time.monotonic()
        from openai import OpenAI

        client = OpenAI(api_key=OPENAI_API_KEY, timeout=TRANSCRIBE_TIMEOUT_SECONDS)
        kwargs = self._common_kwargs(english)
        kwargs["file"] = ("recording.wav", data)
        kwargs["model"] = OPENAI_TRANSCRIBE_MODEL
        transcription = client.audio.transcriptions.create(**kwargs)
        text = transcription.strip() if isinstance(transcription, str) else getattr(transcription, "text", str(transcription)).strip()
        duration_ms = int((time.monotonic() - t0) * 1000)
        print(f"[transcriber] provider=openai model={OPENAI_TRANSCRIBE_MODEL} duration={duration_ms}ms chars={len(text)}")
        return text
