"""Test data for QOwnNotes in portable mode: settings and notes, and later the test script and Git in its database."""
import configparser, glob, os, sqlite3, sys

folder, what = sys.argv[1], sys.argv[2]
data = os.path.join(folder, 'Data')
ini = os.path.join(data, 'PBE', 'QOwnNotes.ini')


def settings(values):
    c = configparser.RawConfigParser(strict=False)
    c.optionxform = str
    if os.path.exists(ini):
        c.read(ini, encoding='utf-8')
    for (section, key), value in values.items():
        if not c.has_section(section):
            c.add_section(section)
        c.set(section, key, value)
    os.makedirs(os.path.dirname(ini), exist_ok=True)
    with open(ini, 'w', encoding='utf-8') as f:
        c.write(f, space_around_delimiters=False)


if what == 'start':
    notes = os.path.join(data, 'Notes')
    os.makedirs(notes, exist_ok=True)
    for name in ('Alpha', 'Beta', 'Übung 日本語 Привет'):
        with open(os.path.join(notes, name + '.md'), 'w', encoding='utf-8') as f:
            f.write(f'{name}\n=====\n\nA note that is not searched for.\n')
    settings({('General', 'notesPath'): 'Notes', ('General', 'demoNotesCreated'): 'true',
              ('General', 'checkSpelling'): 'true', ('General', 'spellCheckLanguage'): 'en_US',
              ('General', 'disableAutomaticUpdateDialog'): 'true',
              ('appMetrics', 'notificationShown'): 'true', ('appMetrics', 'disableTracking'): 'true',
              ('appMetrics', 'disableAppHeartbeat'): 'true'})
elif what == 'script':
    with open(os.path.join(data, 'pwtest.qml'), 'w', encoding='utf-8') as f:
        f.write('''import QtQml 2.0
import QOwnNotesTypes 1.0

QtObject {
    function init() { script.registerCustomAction("pwtest", "PW test"); }
    function customActionInvoked(identifier) {
        if (identifier !== "pwtest") return;
        var good = script.downloadUrlToString("https://raw.githubusercontent.com/pbek/QOwnNotes/main/README.md");
        var bad = script.downloadUrlToString("https://expired.badssl.com/");
        script.writeToFile("C:/qon-out/https.txt", good.length + " " + bad.length + " " + script.currentNote().name);
    }
}
''')
    files = glob.glob(os.path.join(data, '**', 'QOwnNotes.sqlite'), recursive=True)
    print('Database:', files)
    db = sqlite3.connect(files[0])
    db.execute('delete from script')
    db.execute("insert into script(name, script_path, enabled) values('pwtest', 'pwtest.qml', 1)")
    db.execute('update noteFolder set use_git = 1')
    db.commit()
    print('Note folders:', db.execute('select name, local_path, use_git from noteFolder').fetchall())
elif what == 'spelling':
    c = configparser.RawConfigParser(strict=False)
    c.optionxform = str
    c.read(ini, encoding='utf-8')
    print('checkSpelling =', c.get('General', 'checkSpelling'))
    sys.exit(0 if c.get('General', 'checkSpelling') == 'true' else 1)
elif what == 'update':
    settings({('General', 'disableAutomaticUpdateDialog'): 'false', ('Debug', 'fakeOldVersionNumber'): 'true'})
