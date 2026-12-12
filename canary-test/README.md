# Canary-Spracherkennung

Dieses Beispiel verwendet [NVIDIA Canary 180M Flash](https://huggingface.co/nvidia/canary-180m-flash) in der [INT8-ONNX-Konvertierung von sherpa-onnx](https://k2-fsa.github.io/sherpa/onnx/nemo/canary.html). Die Originalgewichte von NVIDIA stehen unter [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Für dieses Repository wurden die ONNX-Gewichte ohne weitere Quantisierung in mehrere externe Datendateien aufgeteilt. Die `.onnx`- und `.bin`-Dateien gehören zusammen und werden beim Klonen mitgeliefert.

Das Skript transkribiert deutsche Sprache auf der CPU. Es erwartet eine Mono-WAV mit 16-Bit-PCM. Richte nach dem Klonen einmal die Python-Umgebung ein:

```bash
cd canary-test
python3.12 -m venv .venv
.venv/bin/python -m pip install sherpa-onnx==2.0.4 numpy
.venv/bin/python transcribe.py ownvoice.wav
```

Für den Kontrolltest mit der mitgelieferten deutschen Beispieldatei:

```bash
.venv/bin/python transcribe.py sherpa-onnx-nemo-canary-180m-flash-en-es-de-fr-int8/test_wavs/de.wav
```
