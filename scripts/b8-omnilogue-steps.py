# For tests only. Takes the scripts of the "latest.json" steps out of both release workflows and fills in the values of a release.
import json, yaml
release = json.load(open('release.json', encoding='utf-8')); steps = {}
for name, job in (('updater-release', 'generate-updater-metadata'), ('updater-release-retry', 'finalize-release')):
    flow = yaml.safe_load(open(f'.github/workflows/{name}.yml', encoding='utf-8'))
    s = next(s for s in flow['jobs'][job]['steps'] if s['name'] == 'Generate and upload latest.json')['with']['script']
    steps[name] = s.replace('${{ needs.create-release.outputs.release_id }}', str(release['id'])).replace('${{ needs.create-release.outputs.tag }}', release['tag_name'])
    assert '${{' not in steps[name]
json.dump(steps, open('steps.json', 'w', encoding='utf-8'))
