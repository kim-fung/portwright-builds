"""Write one workflow per app from the Arm64 job that `portwright suggest --ci` writes. Usage: make.py <portwright folder> <sources folder> <key.json>"""
import json, pathlib, re, sys
import yaml

sys.path.insert(0, sys.argv[1])
import portwright.suggest as suggest
from portwright.frameworks import workflow_suggest as workflow

LIMIT = {'C/C++': 3, '.NET': 2, 'Python': 2, 'Rust/Tauri': 2, 'Go': 1}
SKIP = {'indiff/qttabbar'}  # Windows Defender blocks its download.
here, seen, taken, notes = pathlib.Path(__file__).parent, {}, {}, []
original = workflow.suggest

def spy(*args, **options):
    seen['result'] = original(*args, **options)
    return seen['result']

for module in (workflow, suggest):
    for name in dir(module):
        if getattr(module, name) is original:
            setattr(module, name, spy)

for app in json.loads(pathlib.Path(sys.argv[3]).read_text(encoding='utf-8')):
    repo, group = app['repo'], app['group']
    if app['class'] != 'add-target' or group not in LIMIT or repo in SKIP or taken.get(group, 0) >= LIMIT[group]:
        continue
    seen.clear()
    try:
        suggest.suggest(str(pathlib.Path(sys.argv[2], repo.replace('/', '__'))), ci=True)
    except (ValueError, LookupError, OSError):
        continue
    if 'result' not in seen:
        continue
    path, before, after = seen['result']['edits'][0]
    old, new = yaml.safe_load(before), yaml.safe_load(after)
    added = [name for name in new['jobs'] if name not in old['jobs']]
    if not added or new['jobs'][added[0]].get('needs'):
        continue
    job, left_out = new['jobs'][added[0]], []
    taken[group] = taken.get(group, 0) + 1
    steps = []
    for step in job['steps']:
        text, uses = json.dumps(step), step.get('uses', '')
        if workflow.RELEASES.search(text) or 'attest' in uses or re.search(r'secrets\.(?!GITHUB_TOKEN)', text) or 'signed/*' in text:
            left_out.append(step.get('name') or uses or step.get('run', '')[:40])
            continue
        if uses.startswith('actions/checkout@') and not step.get('with', {}).get('repository'):
            step['with'] = {**step.get('with', {}), 'repository': repo, 'ref': app['commit'], 'persist-credentials': False}
        if uses.startswith('actions/upload-artifact@'):
            step.setdefault('with', {})['retention-days'] = 7
        steps.append(step)
    job.update(steps=steps, permissions={'contents': 'read'})
    job.setdefault('timeout-minutes', 90)
    job.pop('environment', None)
    # These jobs run on a release tag of their own project.
    tag = app['release'] or 'v1.0.0'
    text = json.dumps(job)
    text = re.sub(r'\$\{\{\s*github\.ref_name\s*\}\}', tag, text)
    text = re.sub(r'\$\{\{\s*github\.repository\s*\}\}', repo, text)
    job = json.loads(re.sub(r'(?<![\w])GITHUB_REF(_NAME)?(?!\w)', r'PROJECT_REF\1', text))
    if 'PROJECT_REF' in text or re.search(r'GITHUB_REF', text):
        job['env'] = {**job.get('env', {}), 'PROJECT_REF_NAME': tag, 'PROJECT_REF': f'refs/tags/{tag}'}
    name = repo.split('/')[1].lower()
    file = here / '.github' / 'workflows' / f'{name}.yml'
    content = {'name': name, 'on': {'workflow_dispatch': None, 'push': {'paths': [f'.github/workflows/{name}.yml']}}, 'permissions': {'contents': 'read'}}
    content |= {key: new[key] for key in ('env', 'defaults') if key in new}
    content['jobs'] = {added[0]: job}
    head = f'# {repo} at {app["commit"][:12]}. The job {added[0]} is what `portwright suggest --ci` writes for {path}.\n'
    head += f'# Left out here, because they publish something or need secrets: {", ".join(left_out)}\n' if left_out else ''
    file.write_text(head + yaml.safe_dump(content, sort_keys=False, allow_unicode=True, width=1000), encoding='utf-8', newline='\n')
    notes.append({'repo': repo, 'group': group, 'commit': app['commit'], 'workflow': name, 'left_out': left_out, 'notes': seen['result']['steps']})
(here / 'apps.json').write_text(json.dumps(notes, indent=1, ensure_ascii=False) + '\n', encoding='utf-8', newline='\n')
for note in notes:
    print(note['group'], note['repo'], note['left_out'])
