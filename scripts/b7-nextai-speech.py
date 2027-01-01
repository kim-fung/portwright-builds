"""Compares the speech files that the app made on each machine with those of the released x64 version on x64."""
import glob, os, sys, wave
import numpy as np

def read(path):
    with wave.open(path) as w:
        return w.getframerate(), np.frombuffer(w.readframes(w.getnframes()), dtype='<i2') / 32768

def spectrum(x, size=1024, hop=256):
    frames = np.lib.stride_tricks.sliding_window_view(x, size)[::hop] * np.hanning(size)
    return np.log1p(100 * np.abs(np.fft.rfft(frames)))

files = {}
for path in glob.glob(sys.argv[1] + '/**/speech-*.wav', recursive=True):
    name = os.path.relpath(path, sys.argv[1]).split(os.sep)[0].removeprefix('nextai-start-')
    files[name, os.path.basename(path)[7:-4]] = read(path)
names = sorted({n for n, _ in files})
print(names)
assert len(names) == 5 and len(files) == 10, files.keys()
for lang in ('en', 'zh-Hans'):
    rate, want = files['released x64 version on x64', lang]
    for name in names:
        r, got = files[name, lang]
        n = min(len(got), len(want))
        a, b = spectrum(got[:n]), spectrum(want[:n])
        same = np.corrcoef(a.ravel(), b.ravel())[0, 1]
        print(f'{lang:8} {name:40} {len(got) / r:6.2f} s (x64: {len(want) / rate:.2f} s), spectrum like x64: {same:.3f}')
        assert r == rate and abs(len(got) - len(want)) / len(want) < 0.25
