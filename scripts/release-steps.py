"""Run named steps of a workflow job the way GitHub would, for one matrix entry. Only simple ${{ a.b }} values are filled in."""
import json, os, re, subprocess, sys, tempfile
import yaml

workflow, job_name, matrix_key, matrix_value, *names = sys.argv[1:]
flow = yaml.safe_load(open(workflow, encoding='utf-8'))
job = flow['jobs'][job_name]
matrix = next(m for m in job.get('strategy', {}).get('matrix', {}).get('include', [{}]) if str(m.get(matrix_key)) == matrix_value)
state = 'step-outputs.json'
outputs = json.load(open(state)) if os.path.exists(state) else {}

def fill(text, env):
    def value(match):
        parts = match.group(1).split('.')
        if parts[0] == 'matrix':
            return str(matrix.get(parts[1], ''))
        if parts[0] == 'env':
            return env.get(parts[1], '')
        if parts[0] == 'secrets':
            return os.environ.get(parts[1], '')
        if parts[0] == 'steps':
            return outputs.get(parts[1], {}).get(parts[3], '')
        if parts[:2] == ['github', 'repository']:
            return os.environ['REPOSITORY']
        raise SystemExit(f'Not supported: {match.group(0)}')
    return re.sub(r'\$\{\{\s*([\w.-]+)\s*\}\}', value, str(text))

for name in names:
    step = next(s for s in job['steps'] if s.get('name') == name)
    print(f'::group::{name}', flush=True)
    env = dict(os.environ)
    for source in (flow.get('env', {}), job.get('env', {}), step.get('env', {})):
        for key, text in source.items():
            if '||' in str(text):
                continue
            env[key] = fill(text, env)
    out = tempfile.NamedTemporaryFile(delete=False, suffix='.txt'); out.close()
    env['GITHUB_OUTPUT'] = out.name.replace('\\', '/')
    pwsh = step.get('shell') == 'pwsh'
    script = tempfile.NamedTemporaryFile('w', delete=False, suffix='.ps1' if pwsh else '.sh', encoding='utf-8', newline='\n')
    script.write(fill(step['run'], env)); script.close()
    bash = r'C:\Program Files\Git\bin\bash.exe' if os.name == 'nt' else 'bash'
    command = ['pwsh', '-File', script.name] if pwsh else [bash, '--noprofile', '--norc', '-eo', 'pipefail', script.name.replace('\\', '/')]
    subprocess.run(command, env=env, check=True)
    text = open(out.name, encoding='utf-8').read()
    found = {}
    for m in re.finditer(r'^(\w+)<<(\w+)\n(.*?)\n\2$|^(\w+)=(.*)$', text, re.S | re.M):
        found[m.group(1) or m.group(4)] = m.group(3) if m.group(1) else m.group(5)
    if step.get('id'):
        outputs[step['id']] = found
        json.dump(outputs, open(state, 'w'))
    print('::endgroup::', flush=True)