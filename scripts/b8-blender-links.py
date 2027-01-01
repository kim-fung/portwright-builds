# For tests only. Runs the app's own search for builds from its source and lists what it would offer on this PC.
import collections, sys
sys.path.insert(0, 'source')
from PySide6.QtWidgets import QApplication
from semver import Version
app = QApplication([])
from modules.connection_manager import ConnectionManager
from modules.platform_utils import get_architecture
from threads.scraper import Scraper
class Parent: version = Version(2, 9, 0)
cm = ConnectionManager(version=Parent.version); cm.setup()
s = Scraper(Parent(), cm)
links = []
s.links.connect(lambda b: links.append((b.branch, b.link)))
s.get_download_links()
wanted = sys.argv[1]
print('Architecture of this PC for the app:', get_architecture(), '| offered:', len(links))
for branch, n in collections.Counter(b for b, _ in links).items(): print(f'  {branch}: {n}, for example', next(l for b, l in links if b == branch).rsplit('/', 1)[-1])
wrong = [l for _, l in links if ('arm64' in l.lower()) != (wanted == 'arm64')]
print('Wrong architecture:', wrong[:5])
sys.exit(bool(wrong or not links))
