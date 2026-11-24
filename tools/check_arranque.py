#!/usr/bin/env python3
"""Check startup and storage with the standard library: python3 -I tools/check_arranque.py.

Each case runs in a fresh interpreter with a clean environment and temporary
storage. A dotenv stub cannot read local files. Provider stubs use fake keys
and a Python audit hook blocks network calls. No desktop or audio imports.
"""

import io
import os
import sqlite3
import subprocess
import sys
from contextlib import closing, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from types import ModuleType, SimpleNamespace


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
        else:
            check_provider(case)


def main():
    script = Path(__file__).resolve()
    with TemporaryDirectory(prefix="fluentpill-check-") as tmp:
        for case, (settings, report) in CASES.items():
            directory = Path(tmp) / case
            directory.mkdir()
            env = {"HOME": str(directory), "LOCALAPPDATA": str(directory), "TEMP": str(directory)}
            if sys.platform == "win32":
                env["SystemRoot"] = os.environ["SystemRoot"]
            result = subprocess.run(
                [sys.executable, "-I", str(script), "--case", case, str(directory)],
                env=env | settings, cwd=directory, stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT, encoding="utf-8", errors="backslashreplace",
            )
            if result.returncode:
                print(f"FALLO: {case}")
                print(result.stdout.encode("ascii", "backslashreplace").decode("ascii"), end="")
                return 1
            print(report)
    print("check_arranque OK")
    return 0


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "--case":
        run_case(sys.argv[2], Path(sys.argv[3]))
    else:
        sys.exit(main())
