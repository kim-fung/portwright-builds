"""Run named `run` steps of one job of a workflow on a Windows machine, with the shell and the environment that the workflow gives them. Usage: b8-neovide-steps.py <workflow> <job> <step name>..."""
import os, re, subprocess, sys, tempfile, time
import yaml

flow = yaml.safe_load(open(sys.argv[1], encoding='utf-8'))
steps = {s.get('name'): s for s in flow['jobs'][sys.argv[2]]['steps']}


def fill(text):
    return re.sub(r'\$\{\{\s*env\.(\w+)\s*\}\}', lambda m: os.environ[m.group(1)], str(text))


for name in sys.argv[3:]:
    step = steps[name]
    print(f"::group::{name}\n{step['run']}", flush=True)
    script = os.path.join(tempfile.mkdtemp(), 'step.sh')
    open(script, 'w', encoding='utf-8', newline='\n').write(fill(step['run']))
    env = {**os.environ, **{k: fill(v) for k, v in {**flow.get('env', {}), **step.get('env', {})}.items()}}
    start = time.time()
    subprocess.run([r'C:\Program Files\Git\bin\bash.exe', '--noprofile', '--norc', '-eo', 'pipefail', script.replace('\\', '/')], env=env, check=True)
    print(f'::endgroup::\n{name}: {time.time() - start:.0f} seconds', flush=True)
