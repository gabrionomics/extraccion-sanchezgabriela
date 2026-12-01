"""Transcribe con Whisper (faster-whisper, CPU) las grabaciones de audio/.

Uso (desde la carpeta del repositorio):
    .venv\\Scripts\\python.exe scripts\\transcribir.py                  # audios de 60 s o más
    .venv\\Scripts\\python.exe scripts\\transcribir.py audio\\uno.wav     # solo ese

Salida, por cada audio, en datos/transcripciones/:
    <audio>.json  segmentos con inicio, fin, texto y medidas de fiabilidad
    <audio>.txt   lo mismo para leer: [mm:ss - mm:ss] texto

Se transcribe todo el audio, también lo cantado. Sobre música o ruido Whisper
puede inventar texto: hay que revisar los tramos de baja confianza.
"""

import argparse
import json
import sys
import time
import wave
from pathlib import Path

from faster_whisper import WhisperModel

RAIZ = Path(__file__).resolve().parent.parent
ENTRADA = RAIZ / "audio"
SALIDA = RAIZ / "datos" / "transcripciones"


def duracion(ruta):
    with wave.open(str(ruta), "rb") as w:
        return w.getnframes() / w.getframerate()


def reloj(segundos):
    return f"{int(segundos) // 60:02d}:{int(segundos) % 60:02d}"


def cargar_modelo(nombre):
    opciones = {"device": "cpu", "compute_type": "int8", "cpu_threads": 4}
    try:  # modelo ya descargado: no necesita internet
        return WhisperModel(nombre, local_files_only=True, **opciones)
    except Exception:
        return WhisperModel(nombre, **opciones)


def main():
    parser = argparse.ArgumentParser(description="Transcribe audios con Whisper")
    parser.add_argument("audios", nargs="*", type=Path)
    parser.add_argument("--modelo", default="small")
    parser.add_argument(
        "--con-filtro-de-voz",
        action="store_true",
        help="descarta lo que no parece voz (puede perder locuciones sobre música)",
    )
    parser.add_argument("--salida", type=Path, default=SALIDA)
    args = parser.parse_args()
    salida = args.salida.resolve()

    audios = args.audios or [a for a in sorted(ENTRADA.glob("*.wav")) if duracion(a) >= 60]
    if not audios:
        sys.exit(f"No hay audios que transcribir en {ENTRADA}")
    faltan = [str(a) for a in audios if not a.is_file()]
    if faltan:
        sys.exit(f"No existe: {', '.join(faltan)}")

    modelo = cargar_modelo(args.modelo)
    salida.mkdir(parents=True, exist_ok=True)
    for audio in audios:
        inicio = time.time()
        segmentos, info = modelo.transcribe(
            str(audio),
            language="es",
            beam_size=5,
            vad_filter=args.con_filtro_de_voz,
            condition_on_previous_text=False,  # evita repeticiones en bucle
        )
        filas = [
            {
                "inicio": round(s.start, 2),
                "fin": round(s.end, 2),
                "texto": s.text.strip(),
                "confianza": round(s.avg_logprob, 3),
                "sin_voz": round(s.no_speech_prob, 3),
            }
            for s in segmentos
        ]
        datos = {
            "audio": audio.name,
            "duracion": round(info.duration, 2),
            "modelo": args.modelo,
            "segmentos": filas,
        }
        (salida / f"{audio.stem}.json").write_text(
            json.dumps(datos, ensure_ascii=False, indent=1), encoding="utf-8"
        )
        (salida / f"{audio.stem}.txt").write_text(
            "".join(f"[{reloj(f['inicio'])} - {reloj(f['fin'])}] {f['texto']}\n" for f in filas),
            encoding="utf-8",
        )
        print(
            f"{audio.name}: {len(filas)} segmentos, {info.duration:.0f} s de audio "
            f"en {time.time() - inicio:.0f} s",
            flush=True,
        )


if __name__ == "__main__":
    main()
