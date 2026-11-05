# SAR-Knowledge

Static clone of the pages reachable from `https://exploresar-shared.giq.project.internal/`, rebranded as SAR-Knowledge. Includes 36 source pages, the shared design, 78 source images, the landing-page carousel, gallery filters, mobile navigation, animated SAR diagrams, and reference-page navigation. Internal links resolve inside this checkout; third-party reference links remain external.

Run locally from this directory:

```sh
python3 -m http.server 8000 --bind 127.0.0.1
```

Open <http://127.0.0.1:8000/>. No dependencies or build step are required. The directory can also be served by any static web server.

Validate local page links, fragment targets, assets, and HTML branding:

```sh
python3 scripts/check_site.py
```

Refresh the mirror while connected to the reference site's network:

```sh
python3 scripts/mirror_site.py --refresh
python3 scripts/check_site.py
```

The mirror caches original responses in the operating system's temporary directory, outside the project. It preserves the verified rebranded images recorded in `branding-assets.json`; their checksums prevent an accidental overwrite. That file also records the built-in imagegen prompt set and the image regions updated. Only branded regions were composited into the original imagery; maps, radar imagery, and measurement content were retained at their original dimensions.

`mirror-manifest.json` records the copied files, source URLs, checksums, and unavailable source destinations. The reference URL `/data/what-sar-can-and-cannot-see.html` returns HTTP 404; the local URL redirects to the existing SAR primer. The previous Venezuela article URL redirects to its SAR-Knowledge URL. A small shared CSS correction keeps long reference pages within mobile viewports.

Verification completed in Chrome: all 36 source pages at desktop and mobile widths, plus tablet navigation; local image loading; carousel controls; gallery filtering; Learn and mobile menus; animated radar diagrams; and both redirects. The local link check covers 38 HTML documents and 1,386 references.
