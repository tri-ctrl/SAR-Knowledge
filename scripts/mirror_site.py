#!/usr/bin/env python3
"""Mirror the reference site's reachable pages and assets, then apply our branding.

Uses only Python's standard library. Original responses are cached outside the
checkout so rebranding is repeatable without retaining the old site in the app.
"""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from html import unescape
from html.parser import HTMLParser
import hashlib
import json
from pathlib import Path
import posixpath
import re
import tempfile
import time
from urllib.error import HTTPError
from urllib.parse import quote, unquote, urljoin, urlsplit, urlunsplit
from urllib.request import Request, urlopen


ORIGIN = "https://exploresar-shared.giq.project.internal"
ROOT = Path(__file__).resolve().parents[1]
CACHE = Path(tempfile.gettempdir()) / "sar-knowledge-reference"
TEXT_EXTENSIONS = {".html", ".css", ".js", ".mjs", ".json", ".svg", ".xml", ".txt", ".csv", ".geojson", ".md"}
ASSET_PATTERN = re.compile(
    r'''["'`]([^"'`\s<>]+\.(?:html?|css|m?js|json|svg|png|jpe?g|gif|webp|avif|ico|mp4|webm|mov|pdf|csv|geojson|glb|gltf|woff2?|ttf|otf|tiff?)(?:\?[^"'`\s<>]*)?)["'`]''',
    re.IGNORECASE,
)
CSS_PATTERN = re.compile(r"url\(\s*['\"]?([^)'\"\s]+)", re.IGNORECASE)
RENAMES = {"blog/space42-venezuela-earthquake-response.html": "blog/sar-knowledge-venezuela-earthquake-response.html"}
FALLBACKS = {"data/what-sar-can-and-cannot-see.html": "what-is-sar.html"}


def local_path(url):
    path = unquote(urlsplit(url).path).lstrip("/")
    if not path or path.endswith("/"):
        path += "index.html"
    path = posixpath.normpath(path)
    if path.startswith("../") or path.startswith("."):
        raise ValueError(f"Unsafe reference: {url}")
    return path


def internal_url(reference, base):
    reference = unescape(reference.strip())
    if not reference or reference.startswith(("#", "data:", "mailto:", "tel:", "javascript:", "blob:")) or any(c in reference for c in ("${", "{{", "\\")):
        return None
    url = urlsplit(urljoin(base, reference))
    if url.netloc != urlsplit(ORIGIN).netloc or url.scheme not in ("http", "https"):
        return None
    path = local_path(urlunsplit(url))
    if path.lower().endswith("space42-logo.png"):
        return None
    return ORIGIN + "/" + quote(path, safe="/!$&'()*+,;=:@-._~")


class References(HTMLParser):
    def __init__(self):
        super().__init__()
        self.references = set()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        for name in ("href", "src", "poster", "data-src", "data-image", "data-before", "data-after"):
            if attrs.get(name):
                self.references.add(attrs[name])
        if attrs.get("srcset"):
            for item in attrs["srcset"].split(","):
                self.references.add(item.strip().split()[0])


def references(text, suffix):
    found = set()
    if suffix == ".html":
        parser = References()
        parser.feed(text)
        found.update(parser.references)
    found.update(ASSET_PATTERN.findall(text))
    found.update(CSS_PATTERN.findall(text))
    return found


def download(url, refresh):
    path = local_path(url)
    cached = CACHE / path
    if cached.exists() and not refresh:
        return cached.read_bytes()
    for attempt in range(3):
        try:
            request = Request(url, headers={"User-Agent": "SAR-Knowledge site mirror/1.0"})
            with urlopen(request, timeout=90) as response:
                data = response.read()
            cached.parent.mkdir(parents=True, exist_ok=True)
            cached.write_bytes(data)
            return data
        except HTTPError as error:
            if error.code < 500 or attempt == 2:
                raise
        except OSError:
            if attempt == 2:
                raise
        time.sleep(attempt + 1)


def rebrand(text, path):
    directory = posixpath.dirname(path) or "."
    home = posixpath.relpath("index.html", directory)
    logo = posixpath.relpath("uploads/sar-knowledge-logo.svg", directory)
    # Preserve the original page geometry, CSS, scripts and image references.
    text = re.sub(r"(?:\.\./|\./|/)*uploads/space42-logo\.png", lambda _: logo, text, flags=re.IGNORECASE)
    text = re.sub(r"https?://(?:www\.)?space42\.ai/?", lambda _: home, text, flags=re.IGNORECASE)
    for old, new in RENAMES.items():
        text = text.replace(posixpath.basename(old), posixpath.basename(new))
    # Resolve absolute references to the mirrored origin relative to this page.
    text = re.sub(
        re.escape(ORIGIN) + r"/([^\s\"'<>)]*)",
        lambda match: posixpath.relpath(unquote(match[1]) or "index.html", directory),
        text,
    )
    text = re.sub(r"space42(?:\.ai)?", "SAR-Knowledge", text, flags=re.IGNORECASE)
    if path == "style.css":
        # A grid child's automatic minimum otherwise makes the source's long
        # reference pages wider than the viewport on phones.
        text += "\n/* Keep reference content within the mobile grid. */\n.page-layout > .prose { min-width: 0; }\n"
    if path.endswith(".html") and 'rel="icon"' not in text:
        text = text.replace("</head>", f'<link rel="icon" href="{logo}" type="image/svg+xml">\n</head>', 1)
    return text


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--refresh", action="store_true", help="Download fresh source responses")
    options = args.parse_args()
    CACHE.mkdir(parents=True, exist_ok=True)
    pending = {ORIGIN + "/index.html"}
    visited = set()
    files = {}
    errors = {}
    external = set()
    branding_manifest = ROOT / "branding-assets.json"
    branded_assets = json.loads(branding_manifest.read_text())["assets"] if branding_manifest.exists() else {}
    with ThreadPoolExecutor(max_workers=8) as pool:
        while pending:
            batch = sorted(pending - visited)
            pending.clear()
            visited.update(batch)
            if not batch:
                break
            jobs = {pool.submit(download, url, options.refresh): url for url in batch}
            for job in as_completed(jobs):
                url = jobs[job]
                path = local_path(url)
                try:
                    data = job.result()
                except Exception as error:
                    errors[path] = str(error)
                    print(f"UNAVAILABLE {path}: {error}", flush=True)
                    continue
                suffix = Path(path).suffix.lower()
                output_path = RENAMES.get(path, path)
                if path in branded_assets:
                    # Preserve verified image edits when refreshing site copy.
                    edited = ROOT / path
                    if not edited.exists():
                        raise ValueError(f"Missing rebranded asset: {path}")
                    data = edited.read_bytes()
                    if hashlib.sha256(data).hexdigest() != branded_assets[path]["sha256"]:
                        raise ValueError(f"Rebranded asset changed; update branding-assets.json before refreshing: {path}")
                if suffix in TEXT_EXTENSIONS:
                    text = data.decode("utf-8-sig")
                    for reference in references(text, suffix):
                        target = internal_url(reference, url)
                        if target and target not in visited:
                            pending.add(target)
                        elif reference.startswith(("http://", "https://", "//")) and not target:
                            external.add(reference)
                    data = rebrand(text, output_path).encode("utf-8")
                output = ROOT / output_path
                output.parent.mkdir(parents=True, exist_ok=True)
                output.write_bytes(data)
                files[path] = {"path": output_path, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
                if path in RENAMES:
                    alias = ROOT / path
                    target = posixpath.basename(output_path)
                    alias.write_text(f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>SAR-Knowledge</title><meta http-equiv="refresh" content="0;url={target}"><link rel="canonical" href="{target}"></head><body><a href="{target}">Continue to SAR-Knowledge</a></body></html>\n')
                print(f"COPIED {output_path} ({len(data):,} bytes)", flush=True)
            print(f"Progress: {len(files)} files, {len(pending - visited)} discovered, {len(errors)} unavailable", flush=True)
    manifest = {
        "source": ORIGIN,
        "pages": sum(Path(name).suffix == ".html" for name in files),
        "files": dict(sorted(files.items())),
        "unavailable": dict(sorted(errors.items())),
        "external_references": sorted(external),
        "rebranded_assets": sorted(branded_assets),
    }
    # This destination is already missing on the reference site. Keep the URL
    # usable by directing it to the existing SAR primer, without inventing an
    # article that was not available to copy.
    for old, new in FALLBACKS.items():
        alias = ROOT / old
        alias.parent.mkdir(parents=True, exist_ok=True)
        target = posixpath.relpath(new, posixpath.dirname(old))
        alias.write_text(f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>SAR-Knowledge — SAR Primer</title><meta http-equiv="refresh" content="0;url={target}"><link rel="canonical" href="{target}"></head><body><a href="{target}">Continue to the SAR primer</a></body></html>\n')
    manifest["fallbacks"] = FALLBACKS
    (ROOT / "mirror-manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"Finished: {manifest['pages']} pages, {len(files)} files, {sum(f['bytes'] for f in files.values()):,} bytes, {len(errors)} unavailable.", flush=True)


if __name__ == "__main__":
    main()
