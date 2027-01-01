"""Record from the virtual cable and say how loud it is and which tones are in it.
record.py <seconds> <file.wav> [<expected tone in Hz> <allowed difference>]
With `phone` as the first word it also acts as the AndroidMic phone app: it connects to the PC app over TCP and sends sound while recording.
AndroidMic changes the playback speed by up to 2% until it knows the clock of the phone (about 60 s), so the tone is recorded after that.
The virtual sound card has its own clock. Its real speed is measured with the clock that also paces the phone, and tones are given in real Hz.
phone <seconds> <file.wav> tone|voice [<expected tone> <allowed difference>]"""
import faulthandler, socket, struct, sys, threading, time, wave
import numpy as np
import sounddevice as sd

faulthandler.enable()
args = sys.argv[1:]
phone = args[0] == 'phone'
if phone:
    args.pop(0)
seconds, file = float(args.pop(0)), args.pop(0)
kind = args.pop(0) if phone else ''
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
        data, step, start = sound(), RATE // 100, time.perf_counter()
        for i in range(0, len(data) - step, step):
            if stop.is_set():
                break
            body = data[i:i + step].tobytes()
            packet = b'\x0a' + varint(len(body)) + body + b'\x10' + varint(RATE) + b'\x18\x01\x20\x02'
            s.sendall(struct.pack('>I', len(packet)) + packet)
            wait = start + (i + step) / RATE - time.perf_counter()
            if wait > 0:
                time.sleep(wait)
        s.close()
    except Exception as e:
        problem.append(e)

stop, problem = threading.Event(), []
if phone:
    threading.Thread(target=send, args=(stop, problem), daemon=True).start()
    time.sleep(WARM_UP)
hosts = sd.query_hostapis()
device = next(i for i, d in enumerate(sd.query_devices()) if d['max_input_channels'] and 'CABLE Output' in d['name'] and hosts[d['hostapi']]['name'] == 'Windows WASAPI')
rate = int(sd.query_devices(device)['default_samplerate'])
blocks, times = [], []
done = threading.Event()
def keep(data, frames, when, status):
    times.append(time.perf_counter())
    blocks.append(data[:, 0].copy())
    if status:
        print('Recorder:', status, flush=True)
    if sum(map(len, blocks)) >= seconds * rate:
        raise sd.CallbackStop  # closing a stream that still runs crashed Python on Arm64
stream = sd.InputStream(rate, device=device, channels=1, dtype='float32', callback=keep, finished_callback=done.set)
stream.start()
if not done.wait(seconds + 20):
    sys.exit('The recording did not finish')
stream.close()
x = np.concatenate(blocks)
ends = np.cumsum([len(b) for b in blocks])
skip = len(blocks) // 10  # the first blocks can arrive late
speed = float(np.polyfit(np.array(times[skip:]) - times[0], ends[skip:], 1)[0])
stop.set()
if problem:
    raise problem[0]
with wave.open(file, 'wb') as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate)
    w.writeframes((np.clip(x, -1, 1) * 32767).astype('<i2').tobytes())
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
    if abs(peak - want) > limit or share < 0.9:
        sys.exit(f'Expected a clean {want} Hz tone')
