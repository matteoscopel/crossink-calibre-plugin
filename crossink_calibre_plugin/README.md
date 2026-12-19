# CrossInk Calibre Plugin

This plugin adds CrossInk e-readers as a wireless device in Calibre. It uploads
EPUB files over WebSocket to the CrossInk web server (inherited from CrossPoint
firmware, which CrossInk forks).

It is a fork of the [CrossPoint Reader Calibre plugin](https://github.com/crosspoint-reader/calibre-plugins)
(MIT, see `LICENSE-MIT-upstream.txt`) with the optimizer replaced by the one
from [Inky](https://github.com/uxjulia/inky-self-hosted) (GPL-3.0, see the
repo-root `LICENSE`). Because the vendored Inky pipeline is GPL-3.0, this
plugin as distributed is GPL-3.0.

Protocol:

- Connect to ws://<host>:<port>/
- Send: START:<filename>:<size>:<path>
- Wait for READY
- Send binary frames with file content
- Wait for DONE (or ERROR:<message>)

Default settings:

- Auto-discover device via UDP
- Host fallback: 192.168.4.1
- Port: 81
- Upload path: /
- Upload template: blank, which uses Calibre's send-to-device template
- Upload reliability: 3 retries, 2s retry delay, 1s delay between books,
  30s socket timeout

## Optimizer

When enabled (Preferences > Plugins > device config >
"Optimize EPUBs before transfer"), each EPUB is processed before upload with
Inky's `epubkit_pipeline` (the same optimizer Inky, CrossInk's web companion,
applies):

- Images are resized to the device panel (native bounds: Xteink X4 /
  X4 Pro / X4 Classic / Seeed Sticky / BOOX Picco 800×480, Xteink X3
  792×528, EEGO A4 768×552), converted to grayscale with contrast boost and
  optional **4-level e-ink quantization**, and re-encoded as baseline JPEG
  (quality configurable, default 70). SVG images are rasterized (via CairoSVG
  if installed, otherwise Qt's `QSvgRenderer`, which Calibre bundles).
  Landscape images can optionally be rotated/split for light novels, and the
  cover can optionally be kept in color. A missing cover is generated.
- HTML is repaired, download-site containers (OceanOfPDF) and decorative
  attributes (`data-*`, `aria-*`, …) are stripped, empty elements normalized,
  chapter page-breaks added, and **unused CSS rules/files are tree-shaken**
  (Calibre does not bundle `cssutils`, so the plugin ships a small
  dependency-free replacement for that step).
- Embedded fonts and `@font-face` rules are removed, text is cleaned
  (OCR artifacts, mojibake, punctuation/whitespace), over-long sections are
  split (8,000-word / 32 KB soft / 48 KB hard thresholds), defective TOC/NCX
  references are repaired or regenerated, and store metadata/OS artifacts
  are stripped.
- **CrossInk sidecars are embedded** so the firmware can use them:
  `META-INF/x-locations.json` (stable, character-based reference pages —
  default 1,500 characters/page), `META-INF/crossink/optimizer-v1.json`,
  `META-INF/crossink/optimizer-images-v1.idx`, and prebuilt
  `META-INF/crossink/pxc/*.pxc2` 2-bit image caches. The .pxc2/.idx entries
  are stored uncompressed, as the firmware reads them stored.

The target comes from the device profile — auto-detected from the device's
`/api/status` endpoint on connect (X3/X4 report those names; other CrossInk
boards report their board name, which is mapped, unknown boards using the
X4 profile), or set manually (Auto / X4 / X3 / Sticky) in the plugin settings.

Defaults and settings mirror Inky's frontend `defaultOptimizerSettings`
(quality 70, contrast 1.2×, 4-level quantization on, stable pages
1,500 chars/page, **Use Original Filename on**). When original-filename is
unchecked, the uploaded basename is rendered Inky-style from the two
filename-render fields (default `Book Title - Author.epub`), inside
whatever folder Calibre's send template chose.

Differences from the upstream CrossPoint plugin:

- The upstream plugin's paragraph-level splitter (`textsplit.py`, ~1.2 KB
  paragraphs + position map for upstream firmware) is **not** applied —
  it would invalidate the x-locations manifest. Inky's section splitter is
  the CrossInk-intended mechanism.

The optimizer log window is **opt-in** ("Show optimizer log window during
transfer", off by default): when enabled, a live dialog streams the steps
and finishes with totals; when disabled, transfers run silently (steps are
still recorded in the plugin log). If optimization fails for a book, the
original is sent unchanged so a transfer is never blocked.

### Using the optimizer

1. Open **Preferences → Plugins**, expand **Device Interface plugins**, select
   **CrossInk Calibre**, and click **Customize plugin**.
2. Check **Optimize EPUBs before transfer**. The options below it enable:
   "Optimize for" device (Auto-detect, Xteink X4/X3/X4 Pro/X4 Classic,
   Seeed Sticky, BOOX Picco, EEGO A4), Use Original Filename + filename
   render fields, JPEG quality / contrast sliders, grayscale,
   keep-cover-in-color, contrast boost, 4-level e-ink grayscale,
   rotate/split landscape images, Remove Embedded Fonts, split-long-
   sections, and stable-page characters-per-page. **Reset Defaults**
   restores Inky's defaults. Optionally check **Show optimizer log window
   during transfer** to watch per-book progress (off by default).
3. Click **OK**, restart Calibre if it was already running.
4. Send a book to the device as usual. The EPUB is optimized just before upload.

To turn the feature off, uncheck **Optimize EPUBs before transfer** — books
are sent exactly as Calibre exports them.

## On-device status

Identical to the upstream plugin: sent-book cache (uuid/title/author) first,
then library title matching, with optional one-time metadata fetch as a last
resort. No download needed for the common cases.

Install:

1. Download/build the release ZIP (`make zip`) — do not open or extract it;
   install the ZIP itself via Preferences > Advanced > Plugins >
   Load plugin from file.
2. The device should appear in Calibre once it is discoverable on the network.

No configuration needed. The plugin auto-discovers the device via UDP and
falls back to 192.168.4.1:81.

## Development

```
make install   # build+install into Calibre (calibre-customize -b)
make test      # unit tests under Calibre's bundled Python
make zip       # crossink-calibre-plugin-vX.Y.Z.zip
make remove    # remove "CrossInk Calibre" from Calibre
```

Tests live in `../tests/` and run with `calibre-debug tests/run_tests.py`
(Calibre's Python provides the Pillow/lxml the pipeline needs). They are
ported from Inky's `backend/tests/` (PXC golden vectors, CSS tree-shake,
HTML cleaner, image processor, section splitter/x-locations, EPUB
validation) plus adapter tests for `optimizer.optimize_epub`.

Not yet verified on physical hardware: UDP discovery reply token, PXC2 cache
use, and reference-page display assume CrossInk firmware behavior as read
from `uxjulia/CrossInk` (`lib/Epub/Epub.cpp`). Please test on a real device
and report issues.
