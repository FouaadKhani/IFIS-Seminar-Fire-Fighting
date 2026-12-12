import sys
import wave
from pathlib import Path
from time import perf_counter

import numpy as np
from sherpa_onnx import OfflineRecognizer

model = Path(__file__).resolve().parent / "sherpa-onnx-nemo-canary-180m-flash-en-es-de-fr-int8"
with wave.open(sys.argv[1], "rb") as wav:
    if wav.getnchannels() != 1 or wav.getsampwidth() != 2:
        raise SystemExit("Bitte eine Mono-WAV-Datei mit 16-Bit-PCM verwenden.")
    sample_rate = wav.getframerate()
    samples = np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2").astype(np.float32) / 32768

recognizer = OfflineRecognizer.from_nemo_canary(
    encoder=str(model / "encoder.int8.onnx"),
    decoder=str(model / "decoder.int8.onnx"),
    tokens=str(model / "tokens.txt"),
    src_lang="de",
    tgt_lang="de",
    num_threads=4,
)
stream = recognizer.create_stream()
stream.accept_waveform(sample_rate, samples)
start = perf_counter()
recognizer.decode_stream(stream)
print(stream.result.text)
print(f"{len(samples) / sample_rate:.2f} s Audio, {perf_counter() - start:.2f} s Erkennung", file=sys.stderr)
