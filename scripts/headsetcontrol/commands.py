"""Runs every command of HeadsetControl on its built-in test device and saves the answers, so that two builds can be compared."""
import subprocess
import sys
from pathlib import Path

exe, out = str(Path(sys.argv[1]).resolve()), Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
commands = {
    'help-all': ['--help-all'], 'help': ['-h'], 'readme': ['--readme-helper'], 'udev': ['-u'],
    'capabilities': ['--caps'], 'battery': ['-b'], 'chatmix': ['-m'], 'connected': ['--connected'],
    'sidetone-get': ['-s'], 'sidetone-set': ['-s', '64'], 'sidetone-wrong': ['-s', '300'],
    'lights': ['-l', '1'], 'light-color': ['--light-color', 'ff8000'], 'inactive-get': ['-i'], 'inactive-set': ['-i', '30'],
    'voice': ['-v', '1'], 'rotate': ['-r', '1'], 'sound': ['-n', '1'],
    'preset-get': ['-p'], 'preset-set': ['-p', '1'], 'equalizer': ['-e', '1.5,-2,0,3.25,-4.75,0.1,0,0,0,0'],
    'parametric': ['--parametric-equalizer', '300,3.5,1.5,peaking;14000,-2,1.414,highshelf'],
    'led-brightness': ['--microphone-mute-led-brightness', '2'], 'mic-volume': ['--microphone-volume', '100'],
    'volume': ['--volume', '64'], 'limiter': ['--volume-limiter', '1'], 'noise-filter': ['--noise-filter', '1'],
    'anc': ['--anc', '1'], 'bt-power': ['--bt-when-powered-on', '1'], 'bt-call': ['--bt-call-volume', '1'],
    'mic-attached': ['--microphone-attachment-status'], 'mic-mute': ['--microphone-mute-status'],
    'json': ['-b', '-m', '-o', 'json'], 'yaml': ['-b', '-m', '-o', 'yaml'], 'env': ['-b', '-m', '-o', 'env'], 'short': ['-b', '-c'],
    'several': ['-s', '20', '-l', '0', '-i', '5', '-e', '1,2,3,4,5,6,7,8,9,10', '-o', 'json'],
}
good = 0
for name, arguments in commands.items():
    options = [] if name in ('help-all', 'readme', 'udev') else ['--test-device']
    r = subprocess.run([exe, *options, *arguments], capture_output=True, timeout=60)
    text = (r.stdout + b'\n--- error output\n' + r.stderr).decode('utf-8', 'replace').replace('\r\n', '\n').replace(exe, 'headsetcontrol')
    (out / f'{name}.txt').write_text(f'exit code {r.returncode}\n{text}', encoding='utf-8', newline='\n')
    good += r.returncode == 0
    print(f'=== {" ".join(options + arguments)}: exit code {r.returncode}')
    print('\n'.join(text.splitlines()[:14]))
print(f'{len(commands)} commands, {good} with exit code 0')
# One of them is wrong on purpose
if good < len(commands) - 3:
    sys.exit('Too many commands failed.')
