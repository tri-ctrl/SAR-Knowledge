#!/usr/bin/env python3
"""Check local navigation, assets, fragments, and rendered-source branding."""

from html.parser import HTMLParser
from pathlib import Path
import re
from urllib.parse import unquote, urljoin, urlsplit

ROOT = Path(__file__).resolve().parents[1]
BASE = "http://sar-knowledge.local/"


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = set()
        self.references = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "id" in attrs:
            self.ids.add(attrs["id"])
        for key in ("href", "src", "poster"):
            if attrs.get(key):
                self.references.append(attrs[key])


def main():
    pages = {}
    errors = []
    count = 0
    for path in ROOT.rglob("*.html"):
        if any(part.startswith(".") for part in path.relative_to(ROOT).parts):
            continue
        parser = Page()
        text = path.read_text()
        parser.feed(text)
        pages[path.resolve()] = parser
        if re.search(r"space\s*42", text, re.IGNORECASE):
            errors.append(f"Old branding: {path.relative_to(ROOT)}")
    for path, page in pages.items():
        base = BASE + path.relative_to(ROOT).as_posix()
        for reference in page.references:
            url = urlsplit(urljoin(base, reference))
            if url.netloc != "sar-knowledge.local":
                if "exploresar-shared.giq.project.internal" in url.netloc:
                    errors.append(f"Reference-origin dependency: {path.relative_to(ROOT)} -> {reference}")
                continue
            target = ROOT / unquote(url.path).lstrip("/")
            if target.is_dir():
                target /= "index.html"
            count += 1
            if not target.is_file():
                errors.append(f"Missing destination: {path.relative_to(ROOT)} -> {reference}")
            elif url.fragment and target.resolve() in pages and unquote(url.fragment) not in pages[target.resolve()].ids:
                errors.append(f"Missing fragment: {path.relative_to(ROOT)} -> {reference}")
    for error in sorted(set(errors)):
        print(error)
    print(f"Checked {len(pages)} HTML documents and {count} local references; {len(set(errors))} issues.")
    raise SystemExit(bool(errors))


if __name__ == "__main__":
    main()
