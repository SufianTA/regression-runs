"""Check the navigation a reader sees after the Jupyter Book build."""
from html.parser import HTMLParser
from pathlib import Path


class Navigation(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = set()

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.links.add(dict(attrs).get("href"))


root = Path("handbook/kempner_computing_handbook/_build/html/s1_high_performance_computing")
page = root / "kempner_cluster/overview_of_kempner_cluster.html"
markup = page.read_text()
section = markup.split('<section id="where-should-i-put-my-training-files">', 1)[1].split("</section>", 1)[0]
nav = Navigation()
nav.feed(section)
print("Storage links", nav.links)
for target in ("understanding_storage_options", "data_transfer"):
    link = f"../storage_and_data_transfer/{target}.html"
    assert link in nav.links and (page.parent / link).is_file(), link
    print("Resolves", link)
assert "data-storage-workflow-rdm/" not in markup
