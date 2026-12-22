#!/usr/bin/env bash
# noise_check.sh - objective "is this music clean?" test. Rejects shellac/78rpm hiss and noisy transfers.
#   noise_check.sh track.mp3 [out_prefix]     -> prints verdict, writes <prefix>_spec.png (spectrogram)
# Method: in the quietest ~2% of frames, compare 6-10 kHz energy to 100-1000 Hz energy. Hiss/crackle keeps the high band
# up even when the music pauses (ratio near 0 dB or positive). Clean studio audio drops far below (-10 dB or lower).
# Reference measurements: 1922 78rpm transfer +1.4 (REJECTED by a user as "static"); clean band recordings -12 to -22.
# ALWAYS also look at the spectrogram: noise = bright flat haze across all frequencies between notes.
set -euo pipefail
IN="$1"; PRE="${2:-${IN%.*}}"
ffmpeg -v error -y -i "$IN" -ac 1 -ar 22050 "$PRE._mono.wav"
ffmpeg -v error -y -i "$IN" -lavfi "showspectrumpic=s=1200x360:legend=0:scale=log" "${PRE}_spec.png"
python3 - "$PRE._mono.wav" <<'PY'
import sys, wave
try:
    import numpy as np
except ImportError:
    sys.exit("numpy required: pip install numpy")
w = wave.open(sys.argv[1]); x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(float) / 32768; sr = w.getframerate()
N = 2048; m = len(x) // N
S = np.abs(np.fft.rfft(x[:m * N].reshape(m, N) * np.hanning(N), axis=1)) ** 2
f = np.fft.rfftfreq(N, 1 / sr); tot = S.sum(1)
ok = np.where(tot > 1e-6 * tot.max())[0]            # ignore digital silence
q = ok[np.argsort(tot[ok])[:max(5, len(ok) // 50)]]  # quietest 2% non-silent frames
hf = 10 * np.log10(S[q][:, (f > 6000) & (f < 10000)].mean() + 1e-12)
lf = 10 * np.log10(S[q][:, (f > 100) & (f < 1000)].mean() + 1e-12)
n = int(0.25 * sr); k = len(x) // n
db = np.array([20 * np.log10(np.sqrt(np.mean(x[i * n:(i + 1) * n] ** 2)) + 1e-9) for i in range(k)])
quiet = np.sort(db[db > -75])[:5]
clip = int((np.abs(x) > 0.999).sum())
ratio = hf - lf
verdict = "CLEAN" if ratio < -10 else ("BORDERLINE (listen + check spectrogram)" if ratio < -6 else "NOISY - REJECT")
print(f"duration {len(x)/sr:.1f}s | quietest non-silent 0.25s windows (dB): {np.round(quiet,1).tolist()}")
print(f"quiet-frame HF(6-10k) minus LF(0.1-1k) = {ratio:+.1f} dB | clipped samples: {clip}")
print("VERDICT:", verdict)
PY
rm -f "$PRE._mono.wav"; echo "spectrogram: ${PRE}_spec.png"
