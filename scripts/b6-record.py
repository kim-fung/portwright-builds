"""Record from the virtual cable and say how loud it is and which tones are in it.
record.py <seconds> <file.wav> [<expected tone in Hz> <allowed difference>]
With `phone` as the first word it also acts as the AndroidMic phone app: it connects to the PC app over TCP and sends sound while recording.
AndroidMic adjusts the playback speed by up to 2% (MAX_RATIO_OFFSET in playout.rs) to the clocks of the phone and the sound card, on every kind of PC. So the pitch
has to stay within 2%, and the gaps in the tone may add up to 0.1 s at most, from 5 s after the start to the end. Measured without other load in run 53141147908:
0 to 0.06 s in 18 recordings. When the PC is busy, or after a break-up, it is a lot more, for x64 and Arm64.
The virtual sound card has its own clock. Its real speed is measured with the clock that also paces the phone, and tones are given in real Hz.
phone <seconds> <file.wav> tone|voice [<expected tone> <allowed difference>]
control <seconds> <file.wav> tone 1000 3: the same recording, but a small Python program plays the tone. Shows what the machine does without the app.
With SECOND_TONE=1 a small Python program plays 3000 Hz at the same time as the app plays 1000 Hz. A gap in both tones comes from the machine, a gap in one from that program.
LOAD_AT=<second> keeps all processor cores busy for 6 seconds from then on."""
import ctypes, faulthandler, os, socket, struct, subprocess, sys, threading, time, wave
import numpy as np
import sounddevice as sd

faulthandler.enable()
args = sys.argv[1:]
if args[0] == 'busy':
    end = time.perf_counter() + 6
    while time.perf_counter() < end:
        pass
    os._exit(0)
if args[0] == 'play':
    pitch, level = (float(args[2]), 0.2) if len(args) > 2 else (1000, 0.5)
    hosts = sd.query_hostapis()
    out = next(i for i, d in enumerate(sd.query_devices()) if d['max_output_channels'] and d['name'].startswith('Speakers') and 'VB-Audio' in d['name'] and hosts[d['hostapi']]['name'] == 'Windows WASAPI')
    at = 0
    def tone(data, frames, when, status):
        global at
        data[:] = level * np.sin(2 * np.pi * pitch * (at + np.arange(frames)) / 48000)[:, None]
        at += frames
    player = sd.OutputStream(48000, device=out, channels=2, dtype='float32', latency='low', callback=tone)
    player.start()
    time.sleep(float(args[1]))
    os._exit(0)
control = args[0] == 'control'
phone = args[0] == 'phone'
if phone or control:
    args.pop(0)
if phone:
    # A real phone isn't slowed down when the PC is busy
    ctypes.windll.kernel32.SetPriorityClass(ctypes.c_void_p(-1), 0x80)
seconds, file = float(args.pop(0)), args.pop(0)
kind = args.pop(0) if phone or control else ''
RATE = 44100
WARM_UP = 70 if kind == 'tone' else 2

def varint(n):
    out = b''
    while True:
        out += bytes([n & 127 | (128 if n > 127 else 0)])
        n >>= 7
        if not n:
            return out

def sound():
    t = np.arange(int(RATE * (WARM_UP + seconds + 4))) / RATE
    if kind == 'tone':
        x = 0.5 * np.sin(2 * np.pi * 1000 * t)
    else:  # a rough voice: overtones of a gliding 140 Hz, in syllables, with some noise
        phase = 2 * np.pi * np.cumsum(140 + 15 * np.sin(2 * np.pi * 0.7 * t)) / RATE
        x = sum(np.sin(k * phase) / k for k in range(1, 15)) * np.clip(np.sin(2 * np.pi * 3 * t), 0, 1) * 0.2
        x += np.random.default_rng(1).normal(0, 0.01, len(t))
    return (np.clip(x, -1, 1) * 32767).astype('<i2')

def send(stop, problem):
    try:
        s = socket.create_connection(('127.0.0.1', 54345), 10)
        s.sendall(b'AndroidMic1')
        answer = s.recv(11)
        assert answer == b'AndroidMic2', answer
        print('The PC app answered:', answer.decode(), flush=True)
        data, step = sound(), RATE // 100
        start = time.perf_counter()
        for i in range(0, len(data) - step, step):
            if stop.is_set():
                break
            body = data[i:i + step].tobytes()
            packet = b'\x0a' + varint(len(body)) + body + b'\x10' + varint(RATE) + b'\x18\x01\x20\x02'
            s.sendall(struct.pack('>I', len(packet)) + packet)
            wait = start + (i + step) / RATE - time.perf_counter()
            if -wait > late[0]:
                late[:] = [-wait, i / RATE]
            if wait > 0:
                time.sleep(wait)
        s.close()
    except Exception as e:
        problem.append(e)

stop, problem, late = threading.Event(), [], [0, 0]
two = bool(os.environ.get('SECOND_TONE'))
if two:
    subprocess.Popen([sys.executable, __file__, 'play', str(WARM_UP + seconds + 5), '3000'])
    time.sleep(3)
busy_at = float(os.environ.get('LOAD_AT') or 0)
if busy_at:
    def busy():
        for _ in range(os.cpu_count() * 2):
            subprocess.Popen([sys.executable, __file__, 'busy'])
    timer = threading.Timer(busy_at, busy); timer.daemon = True; timer.start()
if control:
    subprocess.Popen([sys.executable, __file__, 'play', str(WARM_UP + seconds + 5)])
if phone:
    threading.Thread(target=send, args=(stop, problem), daemon=True).start()
    time.sleep(0 if kind == 'tone' else WARM_UP)
hosts = sd.query_hostapis()
device = next(i for i, d in enumerate(sd.query_devices()) if d['max_input_channels'] and 'CABLE Output' in d['name'] and hosts[d['hostapi']]['name'] == 'Windows WASAPI')
rate = int(sd.query_devices(device)['default_samplerate'])
total = seconds + (WARM_UP if kind == 'tone' else 0)
blocks, times = [], []
done = threading.Event()
def keep(data, frames, when, status):
    times.append(time.perf_counter())
    blocks.append(data[:, 0].copy())
    if status:
        print('Recorder:', status, flush=True)
    if len(blocks) * frames >= total * rate:
        raise sd.CallbackStop  # closing a stream that still runs crashed Python on Arm64
stream = sd.InputStream(rate, device=device, channels=1, dtype='float32', callback=keep, finished_callback=done.set)
stream.start()
if not done.wait(total + 20):
    sys.exit('The recording did not finish')
stream.close()
x = np.concatenate(blocks)
ends = np.cumsum([len(b) for b in blocks])
if phone:
    print(f'The phone script was late by at most {late[0] * 1000:.0f} ms (at {late[1]:.1f} s)')
skip = len(blocks) // 10  # the first blocks can arrive late
speed = float(np.polyfit(np.array(times[skip:]) - times[0], ends[skip:], 1)[0])
stop.set()
if problem:
    raise problem[0]
with wave.open(file, 'wb') as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate)
    w.writeframes((np.clip(x, -1, 1) * 32767).astype('<i2').tobytes())
if two:
    n = rate // 200
    parts = x[:len(x) // n * n].reshape(-1, n)
    def gaps(f):
        level = np.abs(parts @ np.exp(-2j * np.pi * f / rate * np.arange(n)))
        on = np.flatnonzero(level > 0.3 * np.median(level))
        print(f'  {f} Hz: middle level {np.median(level) * 2 / n:.2f}')
        return [(a * n / rate, (b - a - 1) * 5) for a, b in zip(on, on[1:]) if b - a > 2 and a * n / rate > 5]
    app, other = gaps(1000), gaps(3000)
    shared = [g for g in app if any(abs(g[0] - o[0]) < 0.1 for o in other)]
    for name, found in ('app', app), ('python', other):
        print(f'  gaps of {name}:', ' '.join(f'{at:.1f}s/{ms}ms' for at, ms in found[:25]) or 'none')
    # the recorder itself stood still: sound is missing compared with the clock
    behind = (np.array(times) - times[0]) * speed - (ends - ends[0])
    lost = [f'{times[i] - times[0]:.1f}s/{(behind[i:i + 50].min() - behind[i - 50:i].min()) / rate * 1000:.0f}ms' for i in range(50, len(behind) - 50, 50) if (behind[i:i + 50].min() - behind[i - 50:i].min()) / rate > 0.05]
    print('  sound card itself stood still:', ' '.join(lost) or 'never')
    tail = x[-int(seconds * rate):]
    s = np.abs(np.fft.rfft(tail * np.hanning(len(tail)))); f = np.fft.rfftfreq(len(tail), 1 / speed)
    low = f < 2000
    print(f"SUMMARY {os.environ.get('LABEL', '')}: app {len(app)} gaps {sum(g[1] for g in app)} ms, of them {len(shared)} also in the other tone; python {len(other)} gaps {sum(g[1] for g in other)} ms; phone late {late[0] * 1000:.0f} ms; last tone {f[low][s[low].argmax()]:.1f} Hz")
    sys.stdout.flush()
    os._exit(0)
stops = []
if kind == 'tone':
    # the recorder itself stood still: sound is missing compared with the clock
    behind = (np.array(times) - times[0]) * speed - (ends - ends[0])
    w = 50
    for i in range(w, len(behind) - w, w):
        lost = (behind[i:i + w].min() - behind[i - w:i].min()) / rate
        if lost > 0.05:
            stops.append((times[i] - times[0], lost, 'the sound card'))
    # the app stood still: silence inside the tone
    n = rate // 200
    loud = np.sqrt(np.mean(x[:len(x) // n * n].reshape(-1, n) ** 2, axis=1)) > 0.05
    on = np.flatnonzero(loud)
    for a, b in zip(on, on[1:]):
        if b - a > 2:
            stops.append((a * n / rate, (b - a - 1) * n / rate, 'silence from the app'))
    for at, long, what in sorted(stops):
        print(f'  {at:5.1f} s: {long * 1000:4.0f} ms {what}')
    pitch = []
    for a in range(0, len(x) - rate * 2 + 1, rate * 2):
        part = x[a:a + rate * 2]
        up = np.flatnonzero((part[:-1] < 0) & (part[1:] >= 0))
        pitch.append(f'{speed / np.median(np.diff(up)) if len(up) < 9 else (len(up) - 1) / (up[-1] - up[0]) * speed:.0f}')
    print('Pitch every 2 s:', ' '.join(pitch))
    x = x[-int(seconds * rate):]
rms = float(np.sqrt(np.mean(x ** 2)))
spectrum = np.abs(np.fft.rfft(x * np.hanning(len(x))))
freqs = np.fft.rfftfreq(len(x), 1 / speed)
peak = float(freqs[spectrum.argmax()])
near = np.abs(freqs - peak) < 5
share = float((spectrum[near] ** 2).sum() / (spectrum ** 2).sum()) if rms else 0
quiet = float(np.mean(np.abs(x) < 1e-4))
print(f'The sound card says {rate} Hz and really runs at {speed:.0f} Hz')
print(f'Recorded {len(x) / rate:.1f} s: level {20 * np.log10(rms + 1e-9):.1f} dB, strongest tone {peak:.1f} Hz with {share:.1%} of the energy, {quiet:.1%} silent samples')
if rms < 0.001:
    sys.exit('Nothing was heard')
if args:
    want, limit = map(float, args)
    # Not counted: the pause the app makes itself 3 s after the start (PROBE in playout.rs)
    gaps = sum(long for at, long, what in stops if at > 5 and what == 'silence from the app')
    print(f'Gaps in the tone: {gaps * 1000:.0f} ms of {total - 5:.0f} s. Pitch: {peak - want:+.1f} Hz')
    if gaps > 0.1:
        sys.exit('The sound broke up')
    if abs(peak - want) >= limit or share < 0.9:
        sys.exit(f'Expected a clean {want} Hz tone')
