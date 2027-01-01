import json, os, yaml

real = yaml.safe_load(open('.github/workflows/release.yml', encoding='utf-8'))['jobs']
mine = yaml.safe_load(open('tools/.github/workflows/b5-readany-timeout.yml', encoding='utf-8'))['jobs']
step = lambda job: next(s for s in job['steps'] if s.get('name') == 'Build Tauri app')
assert mine['all-build']['continue-on-error'] == real['build']['continue-on-error']
assert step(mine['all-build'])['timeout-minutes'] == step(real['build'])['timeout-minutes']
assert mine['all-android']['if'] == real['build-android']['if']
assert mine['all-updater']['if'].replace('all-android', 'build-android') == real['create-updater-json']['if']
assert [s.get('name') for s in real['create-updater-json']['steps'][-2:]] == [s.get('name') for s in mine['all-updater']['steps'][-2:]]

needs = json.loads(os.environ['NEEDS'])
expected = {
    'all': ('success', 'success', 'true'),
    'limit': ('success', 'success', 'false'),
    'arm': ('success', 'success', 'false'),
    'x64': ('failure', 'skipped', ''),
    'missing': ('failure', 'skipped', ''),
}
bad = 0
for case, want in expected.items():
    out = needs[f'{case}-updater'].get('outputs', {})
    got = tuple(out.get(k, '') for k in ('script', 'upload', 'arm64'))
    print(f"{case}: build={needs[f'{case}-build']['result']} android={needs[f'{case}-android']['result']} updater={needs[f'{case}-updater']['result']} script, upload, arm64 entry={got}", 'OK' if got == want else f'EXPECTED {want}')
    bad += got != want or needs[f'{case}-android']['result'] != 'success'
raise SystemExit(bad)
