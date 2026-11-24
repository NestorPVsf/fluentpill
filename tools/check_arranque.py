#!/usr/bin/env python3
"""Check startup and storage with the standard library: python3 -I tools/check_arranque.py.

Each case runs in a fresh interpreter with a clean environment and temporary
storage. A dotenv stub cannot read local files. Provider stubs use fake keys
and a Python audit hook blocks network calls. The desktop and panel use stubs.
"""

import io
import os
import sqlite3
import subprocess
import sys
import tempfile
import time
import wave
from contextlib import closing, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from types import ModuleType, SimpleNamespace
from unittest.mock import MagicMock, patch


SAMPLE = "Este es un texto ficticio para comprobar el guardado local."
CASES = {
    "openai": ({"OPENAI_API_KEY": "test-openai"}, "OK: solo OPENAI_API_KEY (dictado y limpieza)"),
    "groq": ({"GROQ_API_KEY": "test-groq"}, "OK: solo GROQ_API_KEY (dictado y limpieza)"),
    "no-key": ({}, "OK: sin clave, mensaje en espanol con OPENAI_API_KEY y GROQ_API_KEY"),
    "missing-primary": ({"ASR_PRIMARY": "groq", "OPENAI_API_KEY": "test-openai"},
                        "OK: ASR_PRIMARY explicito sin su clave da un error claro"),
    "log-off": ({}, "OK: por defecto no se guardan dictados ni grabaciones"),
    "log-on": ({"SAVE_DICTATION_LOG": "true"}, "OK: SAVE_DICTATION_LOG=true guarda en SQLite"),
    "audio-on": ({"SAVE_RECORDINGS": "true"}, "OK: SAVE_RECORDINGS=true guarda un WAV"),
    "english-tts": ({"GEMINI_API_KEY": "test-gemini"}, "OK: voz en inglés temporal por defecto y caché opcional"),
    "legacy-storage": ({}, "OK: aviso único y purga de grabaciones con el guardado apagado"),
    "history-delete": ({}, "OK: el panel impide borrar con el historial apagado"),
}


def forbid_network(event, _args):
    if event.startswith("socket."):
        raise AssertionError("El check intento usar la red")


def stub_provider(module_name, class_name, created):
    def client(*, api_key, timeout):
        assert api_key == f"test-{module_name}" and timeout > 0
        created.append(module_name)

        def transcribe(**kwargs):
            assert kwargs["file"] == ("recording.wav", b"x" * 200)
            return SAMPLE

        return SimpleNamespace(audio=SimpleNamespace(transcriptions=SimpleNamespace(create=transcribe)))

    module = ModuleType(module_name)
    setattr(module, class_name, client)
    sys.modules[module_name] = module


def check_provider(case):
    from core.transcriber import Transcriber, TranscriptionConfigError

    if case in {"no-key", "missing-primary"}:
        try:
            Transcriber()
        except TranscriptionConfigError as error:
            msg = str(error)
            if case == "no-key":
                assert "Para dictar" in msg and "OPENAI_API_KEY" in msg and "GROQ_API_KEY" in msg, msg
            else:
                assert "ASR_PRIMARY=groq requiere GROQ_API_KEY" in msg, msg
        else:
            raise AssertionError("Falta el error de configuracion")
        return

    from core import cleaner

    created = []
    stub_provider("openai", "OpenAI", created)
    stub_provider("groq", "Groq", created)
    transcriber = Transcriber()
    assert transcriber.provider == case and not created
    assert transcriber.transcribe(io.BytesIO(b"x" * 200)) == SAMPLE
    assert created == [case], created

    cleaned_by = []
    for name in ("openai", "groq", "gemini"):
        def clean(name=name, *, api_key, **_kwargs):
            assert api_key == f"test-{name}"
            cleaned_by.append(name)
            return SAMPLE

        setattr(cleaner, f"_call_{name}", clean)
    assert cleaner.clean_dictation(SAMPLE) == (SAMPLE, True)
    assert cleaned_by == [case], cleaned_by


def check_storage(case, directory):
    import config
    from core.recordings import save_recording
    from db.database import TranscriptionDB

    history_on = case == "log-on"
    audio_on = case == "audio-on"
    assert config.SAVE_DICTATION_LOG is history_on
    assert config.SAVE_RECORDINGS is audio_on
    saved = save_recording(b"RIFF sample")
    if audio_on:
        assert saved.is_relative_to(directory) and saved.read_bytes() == b"RIFF sample"
    else:
        assert saved is None and not list(directory.rglob("*.wav"))

    db = TranscriptionDB()
    row_id = db.insert(SAMPLE, language="en", raw_text=SAMPLE)
    db.insert_english_corrections(row_id, [{"original": SAMPLE, "better": "A sample sentence."}])
    db.insert_english_shadowing("A sample sentence.", SAMPLE, 90)
    db.bump_vocab_candidate("Ejemplo", sample_raw=SAMPLE, sample_clean=SAMPLE)
    db.add_vocabulary_word("SQLite")

    tables = ("transcriptions", "english_corrections", "english_shadowing", "vocab_candidates")
    with closing(sqlite3.connect(db.db_path)) as conn:
        for table in tables:
            count = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            assert count == int(history_on), (table, count)

    if history_on:
        assert db.get_by_id(row_id)["raw_text"] == SAMPLE
        assert db.update_texts(row_id, text="Texto actualizado.")
    else:
        assert row_id is None and not db.update_texts(1, text=SAMPLE)
        assert not db.update_model_and_texts(1, SAMPLE, SAMPLE, "test")
    assert db.get_vocabulary_words() == ["SQLite"]

    # Disabling the setting hides existing history and keeps the schema usable.
    config.SAVE_DICTATION_LOG = False
    if history_on:
        assert not db.update_texts(row_id, text=SAMPLE)
        assert not db.update_model_and_texts(row_id, SAMPLE, SAMPLE, "test")
        with closing(sqlite3.connect(db.db_path)) as conn:
            assert conn.execute("SELECT text FROM transcriptions").fetchone() == ("Texto actualizado.",)
    assert not db.get_recent() and not db.search(SAMPLE)
    assert not db.get_vocab_candidates() and not db.get_english_corrections()
    assert db.stats()["total_dictations"] == db.english_stats()["dictations"] == 0


def check_english_tts():
    import config
    from core import english_tts

    calls = []

    def speech(text, settings):
        assert settings["api_key"] == "test-gemini"
        calls.append(text)
        return b"\x00\x00" * 100

    english_tts._request_audio = speech
    first = english_tts.synthesize(SAMPLE)
    temp_root = Path(tempfile.gettempdir()) / "fluentpill-tts"
    assert first.parent == temp_root, "El WAV de voz en inglés se guardó fuera de la carpeta temporal"
    with wave.open(str(first), "rb") as wav:
        assert wav.getnframes() == 100
    assert not english_tts.cache_dir().exists()
    second = english_tts.synthesize(SAMPLE)
    assert first != second and len(calls) == 2
    english_tts.discard_temporary_audio(first)
    assert not first.exists() and second.exists()
    unrelated = temp_root / "otro.wav"
    unrelated.touch()
    english_tts.cleanup_temporary_audio()
    assert not second.exists() and unrelated.exists()

    config.SAVE_RECORDINGS = True
    saved = english_tts.synthesize(SAMPLE)
    assert saved.parent == english_tts.cache_dir() and saved.is_file()
    assert english_tts.synthesize(SAMPLE) == saved and len(calls) == 3
    english_tts.discard_temporary_audio(saved)
    assert saved.is_file()
    config.SAVE_RECORDINGS = False
    assert english_tts.synthesize(SAMPLE).parent == temp_root and len(calls) == 4
    english_tts.cleanup_temporary_audio()


def check_legacy_storage():
    import config
    from core.recordings import recordings_dir
    from db.database import TranscriptionDB

    class Console(io.StringIO):
        def isatty(self):
            return True

    # Run the desktop startup method with only the devices and panel stubbed.
    desktop_modules = (
        "PyQt6.QtWidgets", "ui.pill_widget", "ui.refine_widget", "ui.preview_widget",
        "ui.correction_toast", "ui.tray_icon", "core.recorder", "core.hotkey",
        "core.dictionary", "core.sounds", "core.app_context", "web.server",
    )
    stubs = {name: MagicMock() for name in desktop_modules}
    stubs["PyQt6.QtCore"] = SimpleNamespace(
        QObject=object, Qt=MagicMock(), QTimer=None,
        pyqtSignal=lambda *_args: None, pyqtSlot=lambda *_args: lambda fn: fn,
    )
    log = Console()
    db = TranscriptionDB()
    with closing(sqlite3.connect(db.db_path)) as conn, conn:
        conn.execute("INSERT INTO transcriptions (text) VALUES (?)", (SAMPLE,))
    old = recordings_dir() / "antiguo.wav"
    recent = recordings_dir() / "reciente.wav"
    old.touch()
    recent.touch()
    expired = time.time() - (config.RECORDINGS_RETENTION_HOURS + 1) * 3600
    os.utime(old, (expired, expired))

    with patch.dict(sys.modules, stubs), patch.object(sys, "excepthook"), redirect_stdout(log):
        from main import FluentpillApp

        desktop = MagicMock()
        with patch.dict(os.environ, {"SAVE_DICTATION_LOG": "false", "SAVE_RECORDINGS": "false"}):
            FluentpillApp._deferred_setup(desktop)
        assert "[privacidad]" not in log.getvalue(), "Se avisó con las opciones ya definidas"
        assert not old.exists(), "Al arrancar no se purgaron los WAV antiguos con el guardado apagado"
        assert recent.exists()

        FluentpillApp._deferred_setup(desktop)
        FluentpillApp._deferred_setup(desktop)
        output = log.getvalue()
        assert output.count("[privacidad]") == 1, "Falta el aviso único al arrancar con datos anteriores"
        for expected in (db.db_path, str(recordings_dir()), "SAVE_DICTATION_LOG=true", "SAVE_RECORDINGS=true"):
            assert expected in output, expected

        old.touch()
        os.utime(old, (expired, expired))
        desktop.recorder.stop.return_value = 2
        desktop.recorder.peak_rms.return_value = 500
        desktop.recorder.get_wav_buffer.return_value = io.BytesIO(b"RIFF sample")
        with patch("main.threading.Thread"):
            FluentpillApp._on_hotkey_released(desktop)
        assert not old.exists() and recent.exists(), "La purga tras un dictado depende del guardado"


def check_history_delete():
    import config
    from db.database import TranscriptionDB

    # Import the real handlers without requiring Flask for this check.
    flask = SimpleNamespace(
        Flask=lambda _name: SimpleNamespace(
            config={}, route=lambda *_args, **_kwargs: lambda fn: fn, before_request=lambda fn: fn,
        ),
        jsonify=lambda payload: payload,
        render_template_string=lambda template, **settings: (template, settings),
        send_from_directory=None, request=None,
    )
    with patch.dict(sys.modules, {"flask": flask}):
        from web import server

        db = TranscriptionDB()
        with closing(sqlite3.connect(db.db_path)) as conn, conn:
            conn.execute("INSERT INTO transcriptions (text, created_at) VALUES (?, '2000-01-01')", (SAMPLE,))
        response = server.delete_older_than(1)
        assert isinstance(response, tuple) and response[1] == 403, "El endpoint permite borrar historial oculto"
        assert db.has_saved_transcriptions() and db.delete_older_than_days(1) == 0
        template, settings = server.index()
        assert settings.get("history_enabled") is False
        assert '{% if history_enabled %}' in template and 'cleanupBtn?.addEventListener' in template

        config.SAVE_DICTATION_LOG = True
        assert server.index()[1]["history_enabled"] is True
        assert server.delete_older_than(1) == {"ok": True, "removed": 1}
        assert not db.has_saved_transcriptions()


def run_case(case, directory):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    sys.addaudithook(forbid_network)
    dotenv = ModuleType("dotenv")
    dotenv.load_dotenv = lambda *_args, **_kwargs: False
    sys.modules["dotenv"] = dotenv

    import config
    config.DB_PATH = str(directory / "test.db")
    with redirect_stdout(io.StringIO()):
        if case in {"log-off", "log-on", "audio-on"}:
            check_storage(case, directory)
        elif case == "english-tts":
            check_english_tts()
        elif case == "legacy-storage":
            check_legacy_storage()
        elif case == "history-delete":
            check_history_delete()
        else:
            check_provider(case)


def main():
    script = Path(__file__).resolve()
    failed = False
    with TemporaryDirectory(prefix="fluentpill-check-") as tmp:
        for case, (settings, report) in CASES.items():
            directory = Path(tmp) / case
            directory.mkdir()
            env = {"HOME": str(directory), "LOCALAPPDATA": str(directory),
                   "TEMP": str(directory), "TMPDIR": str(directory)}
            if sys.platform == "win32":
                env["SystemRoot"] = os.environ["SystemRoot"]
                env["USERPROFILE"] = str(directory)
            result = subprocess.run(
                [sys.executable, "-I", str(script), "--case", case, str(directory)],
                env=env | settings, cwd=directory, stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT, encoding="utf-8", errors="backslashreplace",
            )
            if result.returncode:
                print(f"FALLO: {case}")
                print(result.stdout.encode("ascii", "backslashreplace").decode("ascii"), end="")
                failed = True
            else:
                print(report)
    if failed:
        print("check_arranque FALLO")
        return 1
    print("check_arranque OK")
    return 0


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "--case":
        run_case(sys.argv[2], Path(sys.argv[3]))
    else:
        sys.exit(main())
