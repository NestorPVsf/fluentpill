<p align="center">
  <img src="assets/brand/fluentpill-lockup-light.svg" width="360" alt="fluentpill">
</p>

fluentpill es una aplicación de dictado para Windows. Usa un atajo para grabar, transcribe lo que dices, limpia el texto y lo pega en la aplicación donde estás escribiendo.

## Instalación en Windows

Necesitas Windows 10 u 11, Git, Python 3.12 o posterior, un micrófono y una clave de OpenAI o Groq. Marca **Add python.exe to PATH** en el instalador de Python. Después, abre el Símbolo del sistema (cmd) y sigue estos pasos.

1. Clona el repositorio y entra en la carpeta.

   ```bat
   git clone https://github.com/NestorPVsf/fluentpill.git
   cd fluentpill
   ```

2. Crea y activa el entorno de Python. Instala las dependencias.

   ```bat
   python -m venv .venv
   .venv\Scripts\activate.bat
   pip install -r requirements.txt
   ```

3. Copia el archivo de ejemplo y ábrelo.

   ```bat
   copy .env.example .env.local
   notepad .env.local
   ```

   Rellena **una sola clave** para dictar. Usa `OPENAI_API_KEY` con una clave de OpenAI o `GROQ_API_KEY` con una clave de Groq. Deja la otra vacía. Gemini es opcional. [Claves de OpenAI](https://platform.openai.com/api-keys) · [Claves de Groq](https://console.groq.com/keys) · [Claves de Gemini](https://aistudio.google.com/apikey)

4. Arranca la aplicación. Verás su icono en la bandeja del sistema.

   ```bat
   fluentpill.bat
   ```

| Archivo | Qué hace |
| --- | --- |
| `fluentpill.bat` | Cierra una instancia anterior de este proyecto, borra la marca de parada voluntaria y arranca la aplicación sin abrir una consola. |
| `fluentpill-stop.bat` | Escribe la marca de parada voluntaria y cierra la aplicación. El vigilante respeta esa marca hasta el siguiente arranque. |
| `install-autostart.bat` | Quita la entrada antigua de Howl y registra fluentpill para que arranque al iniciar sesión con el usuario actual. |
| `uninstall-autostart.bat` | Quita del registro la entrada de inicio de fluentpill y la antigua de Howl. |
| `install-watchdog.bat` | Registra una tarea de Windows que comprueba cada cinco minutos si fluentpill sigue abierto en la sesión del usuario y lo vuelve a abrir tras un cierre inesperado. |
| `uninstall-watchdog.bat` | Quita la tarea programada, la antigua de Howl y el archivo con la última señal de actividad. |

Para ver los mensajes de diagnóstico en la consola, ejecuta `.venv\Scripts\python.exe main.py`. Los registros de diagnóstico están en `%LOCALAPPDATA%\fluentpill`. En el primer arranque, la aplicación migra la carpeta anterior de Howl si existe y la nueva todavía no existe.

## Dictado

| Acción | Teclas |
| --- | --- |
| Hablar mientras mantienes pulsado el atajo | **Ctrl+Mayús** |
| Empezar a grabar y volver a pulsar para terminar | **Ctrl+Espacio** |
| Volver a pegar el último texto limpio | **Alt+Mayús+Z** |
| Volver a pegar el último texto antes de limpiarlo | **Ctrl+Mayús+R** |

La pastilla flotante indica el estado sin quitar el foco a la aplicación activa. El limpiador puede adaptar el tono según el nombre y la categoría de esa aplicación. Los atajos se suspenden al usar una aplicación a pantalla completa cuando la detección está activada. El icono de la bandeja sigue disponible.

Si configuras ambos proveedores de dictado, la aplicación puede recurrir al segundo si falla el primero. Puedes abrir el panel local en `http://localhost:5000` para gestionar el vocabulario y consultar el historial si lo has activado.

## Práctica de inglés

El atajo por defecto es **Ctrl+Alt+Espacio**. Púlsalo, habla en inglés y vuelve a pulsarlo para terminar. fluentpill pega el texto corregido y muestra las correcciones y sus motivos en español. Desde el panel puedes repetir las frases en voz alta para recibir una puntuación o usar **Explícame** para ver una explicación.

Con una clave de Gemini puedes escuchar la frase corregida, también al 75 % de la velocidad. Si activas el historial, la pestaña de inglés del panel web muestra tus errores repetidos en los últimos 7 o 30 días, o desde el inicio.

<p align="center">
  <img src="docs/english-shadowing.png" width="380" alt="Panel de correcciones con puntuación de pronunciación">
  <img src="docs/english-explain.png" width="380" alt="Explicación de una corrección de inglés">
</p>

## Configuración

La aplicación lee `.env` y después `.env.local` en la carpeta del repositorio. Los valores de `.env.local` tienen prioridad. Los ajustes opcionales de `.env.example` están comentados. Descomenta uno y dale un valor para cambiarlo.

| Variable | Qué controla |
| --- | --- |
| `OPENAI_API_KEY` | Una de las dos claves válidas para dictar. Sirve también para limpiar texto y corregir inglés. |
| `GROQ_API_KEY` | Una de las dos claves válidas para dictar. Sirve también para limpiar texto y corregir inglés. |
| `GEMINI_API_KEY` | Opcional. Limpieza, voz en inglés y reformulación. |
| `ASR_PRIMARY` | `openai` o `groq`. Si lo dejas vacío, se usa OpenAI si tiene clave, o Groq si es la única. Una selección explícita requiere su clave. |
| `WHISPER_LANGUAGE` | Idioma del dictado normal. Por defecto `es`. Vacío activa la detección automática. |
| `OPENAI_TRANSCRIBE_MODEL`, `GROQ_WHISPER_MODEL` | Modelos de transcripción de cada proveedor. |
| `OPENAI_TRANSCRIBE_FALLBACK` | Permite usar OpenAI con su clave si Groq falla. Por defecto `true`. |
| `TRANSCRIBE_TIMEOUT_SECONDS`, `TRANSCRIBE_GROQ_ATTEMPTS` | Tiempo de espera y número de intentos con Groq. |
| `CLEANER_ENABLED` | Con `false` omite la limpieza con modelos de lenguaje. |
| `CLEANER_MIN_WORDS`, `CLEANER_LONG_WORDS`, `CLEANER_TIMEOUT_SECONDS` | Mínimo de palabras para limpiar, umbral de dictado largo y tiempo de espera. |
| `OPENAI_CLEANER_MODEL`, `OPENAI_CLEANER_MODEL_LONG`, `GROQ_CLEANER_MODEL`, `GEMINI_CLEANER_MODEL`, `GEMINI_CLEANER_MODEL_LONG` | Modelos de limpieza por proveedor y longitud del dictado. |
| `REFINE_ENABLED`, `GEMINI_MODEL` | Opción de reformular el texto y modelo de Gemini que usa. Requiere una clave de Gemini. |
| `APP_CONTEXT_ENABLED`, `APP_CONTEXT_SEND_TITLE` | Usar el contexto de la aplicación activa y permitir enviar su título al limpiador. El envío del título está desactivado por defecto. |
| `CORRECTION_TOAST_ENABLED` | Muestra un aviso para corregir y enseñar términos al vocabulario. |
| `VOCAB_AUTOLEARN_ENABLED`, `VOCAB_PROMOTE_AFTER`, `VOCAB_MAX_CANDIDATES_PER_DICTATION` | Aprendizaje automático de vocabulario, apariciones necesarias y límite de sugerencias por dictado. Requiere historial. |
| `ENGLISH_MODE_HOTKEY` | Atajo de práctica de inglés. Vacío desactiva el modo. |
| `ENGLISH_MODEL` | Modelo de OpenAI para correcciones y explicaciones de inglés. Con Groq se usa `GROQ_CLEANER_MODEL`. |
| `ENGLISH_POPUP_ENABLED`, `ENGLISH_SHADOWING_ENABLED`, `ENGLISH_EXPLAIN_ENABLED` | Panel de correcciones, práctica de repetición y botón de explicaciones. |
| `ENGLISH_TTS_PROVIDER`, `ENGLISH_TTS_MODEL`, `ENGLISH_TTS_VOICE`, `ENGLISH_TTS_STYLE`, `ENGLISH_TTS_TIMEOUT_SECONDS` | Proveedor de voz (Gemini), modelo, voz, estilo y tiempo de espera. |
| `MAX_RECORDING_SECONDS`, `CHUNK_SECONDS` | Duración máxima de la grabación y longitud de los fragmentos para transcribir. |
| `SILENCE_PEAK_RMS`, `SILENCE_GATE_SKIP_INITIAL_SECONDS`, `SILENCE_TRIM_ENABLED` | Umbral de silencio, segundos iniciales que se omiten en esa medición y recorte del silencio. |
| `SOUND_CUES_ENABLED` | Activa los sonidos al grabar. |
| `PILL_ALWAYS_VISIBLE`, `PILL_VERTICAL_ANCHOR`, `PILL_REVEAL_MS`, `PILL_DISMISS_MS` | Visibilidad, posición y tiempos de animación de la pastilla. |
| `MAX_PENDING_PASTES` | Límite de textos pendientes de pegar durante otra grabación. |
| `GAME_MUTE_ENABLED`, `HOTKEY_REGISTERHOTKEY` | Suspensión de atajos en pantalla completa y uso del registro de atajos de Windows para Ctrl+Espacio. |
| `HEARTBEAT_INTERVAL_SECONDS`, `WATCHDOG_STALE_SECONDS` | Intervalo del registro de actividad y tiempo tras el que se avisa si el vigilante deja de dar señales. |
| `SAVE_RECORDINGS`, `RECORDINGS_RETENTION_HOURS` | Con `SAVE_RECORDINGS=true` guarda WAV del micrófono y conserva la voz en inglés. El guardado está desactivado por defecto. La retención de los WAV del micrófono es de 24 horas por defecto, aunque el guardado esté desactivado. |
| `SAVE_DICTATION_LOG` | Con `true` guarda dictados, correcciones y repeticiones de inglés y sugerencias de vocabulario en SQLite. Desactivado por defecto. |

Puedes ajustar las instrucciones de limpieza y corrección en los archivos de la carpeta `prompts/`.

## Privacidad

El audio se envía al proveedor que transcribe. Si activas la limpieza o practicas inglés, los proveedores configurados reciben el texto necesario para esas funciones. El limpiador puede recibir el nombre y la categoría de la aplicación activa. Solo recibe el título de la ventana si activas `APP_CONTEXT_SEND_TITLE`. La voz en inglés envía la frase a Gemini. Por defecto el WAV se borra al terminar la reproducción o en el siguiente arranque si queda un archivo temporal. Con `SAVE_RECORDINGS=true` se guarda en `%LOCALAPPDATA%\fluentpill\tts`.

El historial está desactivado por defecto. El panel web muestra esos apartados vacíos y oculta el botón para borrar dictados mientras esté desactivado. La base de datos `transcriptions.db` está en la carpeta del repositorio. El vocabulario que añadas expresamente sigue disponible en SQLite y la práctica de inglés sigue dando resultados en pantalla.

Los WAV del micrófono solo se guardan si activas `SAVE_RECORDINGS`, en `%LOCALAPPDATA%\fluentpill\recordings`. La purga se aplica al arrancar y después de grabar un dictado.

### Si ya lo usabas

Si quedan dictados o audios guardados y falta la opción correspondiente, verás un aviso al arrancar en `%LOCALAPPDATA%\fluentpill\fluentpill.log`. Se emite una vez por base de datos y se marca en `transcriptions.db.privacy-notice`.

Pon `SAVE_DICTATION_LOG=true` en `.env.local` para ver tus dictados y borrarlos por antigüedad en el panel. Para borrar la base entera, cierra fluentpill y elimina `transcriptions.db`. Eso borra también el vocabulario guardado y la práctica de inglés. Usa `SAVE_RECORDINGS=true` para volver a guardar audio. Puedes borrar manualmente los WAV antiguos de las carpetas `recordings` y `tts` indicadas arriba.

Git ignora `.env.local`. Guarda ahí tus claves.

## Pruebas

La comprobación de arranque y guardado funciona sin micrófono, PyQt6, sounddevice ni conexión.

```bat
python -I tools\check_arranque.py
```

Las pruebas de historial en `tools/` activan el guardado para cargar datos de ejemplo en una base temporal. Ejecuta las pruebas en un clon sin archivos de entorno locales. Las pruebas de interfaz requieren PyQt6.

## Créditos

fluentpill deriva de [SFlow](https://github.com/daniel-carreon/sflow), de [Daniel Carreón](https://github.com/daniel-carreon). La versión para Windows y la práctica de inglés son de [Néstor Martínez](https://github.com/NestorPVsf). Se conservan los gráficos de marca existentes.

## Contacto

If you want to adapt it to your stack, go deeper than the code, or
build something of your own, get in touch:

- Portfolio: [nestormartinez.dev](https://www.nestormartinez.dev)
- Email: info@podervsfuerza.com
- LinkedIn: [Nestor Martinez](https://www.linkedin.com/in/nestor-martinez-batista-pvsf/)

## Licencia

El código de fluentpill se publica bajo la licencia MIT. Los dos avisos de copyright están en [LICENSE](LICENSE).

PyQt6 se ofrece bajo GPLv3 o bajo licencia comercial. Si redistribuyes un binario que incluye la versión GPL de PyQt6, debes cumplir la GPLv3. [Licencia de PyQt6](https://www.riverbankcomputing.com/software/pyqt/)
