import io
from pathlib import Path
import socket
import unittest
from unittest.mock import patch

import httpx
from dotenv import dotenv_values
import config
from core import transcriber as asr


class TestProviders(unittest.TestCase):
    def setUp(self):
        providers = patch.multiple(
            asr, WHISPER_PC_URL="http://127.0.0.1:8178/v1/audio/transcriptions",
            WHISPER_PC_TOKEN="fixture", GROQ_API_KEY="fixture", OPENAI_API_KEY="fixture",
            ASR_PRIMARY="openai", WHISPER_LANGUAGE="es",
        )
        providers.start()
        self.addCleanup(providers.stop)
        self.client = asr.Transcriber()
        self.audio = b"abc" * 100

    def test_pc_first(self):
        self.client.set_whisper_prompt("ejemplo")
        with patch.object(httpx, "post") as post, patch.object(self.client, "_transcribe_openai_primary") as cloud:
            post.return_value.json.return_value = {"text": "hola"}
            self.assertEqual(self.client.transcribe(io.BytesIO(self.audio)), "hola")
            args = post.call_args.kwargs
            self.assertEqual(args["timeout"].connect, 1.8)
            self.assertFalse(args["follow_redirects"] or args["trust_env"])
            self.assertEqual(args["data"]["prompt"], "ejemplo")
            self.assertEqual(args["data"]["language"], "es")
            cloud.assert_not_called()

    def test_closed_port_falls_back_with_same_audio(self):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))  # Bound, never listening.
            url = f"http://127.0.0.1:{sock.getsockname()[1]}/v1/audio/transcriptions"
            for provider in ("groq", "openai"):
                with self.subTest(provider=provider), patch.multiple(asr, WHISPER_PC_URL=url, ASR_PRIMARY=provider), \
                        patch.object(self.client, "_transcribe_" + provider, return_value="ok") as fallback:
                    self.assertEqual(self.client.transcribe(io.BytesIO(self.audio)), "ok")
                    fallback.assert_called_once_with(self.audio, False)

    def test_http_error_without_groq_key(self):
        with patch.object(asr, "GROQ_API_KEY", ""), patch.object(httpx, "post") as post:
            post.return_value = httpx.Response(503, request=httpx.Request("POST", asr.WHISPER_PC_URL))
            client = asr.Transcriber()
            with patch.object(client, "_transcribe_openai", return_value="ok") as cloud:
                self.assertEqual(client.transcribe(io.BytesIO(self.audio)), "ok")
                cloud.assert_called_once_with(self.audio, False)

    def test_example_keys_ignored(self):
        values = dotenv_values(Path(config.__file__).with_name(".env.example"))
        with patch.dict(config.os.environ, values):
            for name in ("GROQ_API_KEY", "OPENAI_API_KEY", "GEMINI_API_KEY"):
                self.assertFalse(config._credential(name))

    def test_unconfigured_pc_skipped(self):
        with patch.object(asr, "WHISPER_PC_TOKEN", ""), patch.object(httpx, "post") as post, \
                patch.object(self.client, "_transcribe_openai", return_value="ok"):
            self.assertEqual(self.client.transcribe(io.BytesIO(self.audio)), "ok")
            post.assert_not_called()
