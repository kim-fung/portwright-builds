# For tests only. Compares the sound that the Arm64 and the x64 build decoded from the same files.
import pathlib, sys
import numpy as np

x64, arm = (next(pathlib.Path(p).rglob('pcm')) for p in sys.argv[1:3])
bad = []
for f in sorted(x64.glob('beep-*.raw')):
    a, b = np.fromfile(f, '<i2').astype(int), np.fromfile(arm / f.name, '<i2').astype(int)
    same = len(a) == len(b)
    most = int(np.abs(a - b).max()) if same and len(a) else -1
    print(f'{f.stem}: {len(a) // 2} and {len(b) // 2} samples, largest difference {most} of 32768')
    # Speex calculates with floating point numbers and keeps less of the sound, so rounding shows more
    if not same or most > (16 if f.stem == 'beep-spx' else 2): bad.append(f.stem)
for p in (x64, arm): print(p.parent, (p.parent / 'quality.txt').read_text().split('\n'))
if bad: sys.exit('Different: ' + ', '.join(bad))
