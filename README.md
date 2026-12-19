# CrossInk Calibre Plugin

A Calibre device plugin for [CrossInk](https://github.com/uxjulia/CrossInk)
e-readers: send EPUBs to the device over Wi-Fi, with Inky's EPUB optimizer
applied before transfer.

## What it is

- A **fork of the CrossPoint Reader Calibre plugin**
  ([crosspoint-reader/calibre-plugins](https://github.com/crosspoint-reader/calibre-plugins),
  MIT) — discovery, WebSocket upload, on-device book marking, live progress
  dialog. CrossInk firmware keeps that web-server protocol.
- With the optimizer replaced by **Inky's** (`epubkit_pipeline` from
  [uxjulia/inky-self-hosted](https://github.com/uxjulia/inky-self-hosted)):
  panel-sized 4-level-grayscale images, CSS tree-shaking, HTML/text cleanup,
  long-section splitting, embedded fonts removal, missing-cover generation,
  and the CrossInk sidecars the firmware reads — `META-INF/x-locations.json`
  (stable reference pages) and prebuilt PXC2 image caches
  (`META-INF/crossink/...`).

Because the Inky pipeline is GPL-3.0, this plugin is distributed under
GPL-3.0 (`LICENSE`); the upstream driver code remains under its original MIT
license (`LICENSE-MIT-upstream.txt`). See `crossink_calibre_plugin/README.md` for
usage, optimizer options, and Calibre-specific adaptations (no cssutils /
CairoSVG in Calibre's bundled Python — replaced with a built-in CSS filter
and Qt's SVG renderer).

## Why use this instead of the CrossPoint plugin?

Both plugins share the same base (UDP discovery, WebSocket upload, on-device
book marking). This fork is aimed at **CrossInk** firmware specifically, and
differs in three areas:

### 1. Extra optimizations (Inky's pipeline, not CrossPoint's)

The upstream optimizer mainly resizes images to the screen, grayscales them,
and splits oversized paragraphs/chapters for low-RAM upstream firmware. This
plugin instead applies Inky's optimizer, which adds:

- **4-level e-ink image processing** — contrast boost (autocontrast + 1.2×
  multiplier) and Floyd–Steinberg quantization onto the panel's four gray
  levels (black / dark gray / light gray / white), re-encoded as baseline
  JPEG. Images look cleaner on the 4-gray e-ink panel than a plain
  grayscale conversion.
- **SVG rasterization** — SVG covers and inline SVG images are rendered to
  raster (TIFF also supported); upstream only unwraps SVG wrappers.
- **CSS tree-shaking** — unused CSS rules and whole unused stylesheets are
  removed, shrinking and simplifying every chapter file.
- **HTML/text cleanup** — malformed HTML repair, download-site insert
  removal (e.g. OceanOfPDF containers), decorative attribute stripping
  (`data-*`, `aria-*`, …), whitespace normalization, chapter page breaks,
  plus OCR-artifact, mojibake, and punctuation fixes in the text itself.
- **Structure repair** — Inky-style long-section splitting (8k words /
  32 KB soft / 48 KB hard, at natural boundaries), TOC/NCX repair or
  regeneration, empty decorative spine-stub collapse, store-metadata and
  OS-artifact stripping, and **generated cover** when a book has none.
  Options include keeping the cover in color and rotating/splitting
  landscape images for light novels.
- **CrossInk sidecars the firmware actually reads** — this is the main
  difference in day-to-day use:
  - `META-INF/x-locations.json` gives the reader **stable reference page
    numbers** (character-based, default 1,500 chars/page) that stay
    consistent across devices/editions instead of depending on the
    current font size.
  - Prebuilt **PXC2 image caches** (`META-INF/crossink/pxc/...` plus the
    optimizer manifest/index) let the firmware display images without
    decoding/resizing JPEGs on the device — faster page turns with
    images. (Trade-off: the .epub grows somewhat because the caches are
    embedded stored-uncompressed, as the firmware requires.)
  - Upstream's text splitter instead writes a *position map* for upstream
    CrossPoint firmware, which CrossInk does not consume.

### 2. Extra device support

The upstream plugin knows two device profiles (X3 and X4). This plugin
supports **all seven Inky/CrossInk targets**, each with its native panel
bounds: Xteink X4, X3, **X4 Pro**, **X4 Classic**, Seeed Studio Sticky,
**BOOX Picco** (800×480), and **EEGO A4** (768×552). Auto-detect maps the
board name reported by the device's `/api/status` (unknown boards fall back
to the X4 profile), and any target can also be forced manually.

### 3. Reorganized preference panel and UX

- Settings are grouped into **tabs** — Optimizer (first, opens by default),
  Connection, Upload, and Log — in a short window with no scrolling,
  instead of one long mixed form.
- **Optimization is on by default** (existing installs migrated once; still
  toggleable). The upstream plugin defaults it off.
- Options and defaults **mirror Inky's settings UI**: JPEG-quality and
  contrast sliders, filename rendering (`Book Title - Author`, with Swap),
  keep-cover-in-color, light-novel rotation, stable-page characters-per-page,
  and a **Reset Defaults** button that restores Inky's defaults.
- The optimizer **log window is optional and off by default** — upstream
  always pops up its console-style optimizer dialog during transfer; here
  transfers run silently (steps are still recorded in the plugin log).

One trade-off to be aware of: because the Inky pipeline is GPL-3.0, this
plugin is GPL-3.0 overall, whereas the upstream plugin is MIT.

## Install

```
make zip   # produces crossink-calibre-plugin-v0.2.3.zip
```

In Calibre: **Preferences → Advanced → Plugins → Load plugin from file**,
select the ZIP itself (do not extract). The device appears once discoverable
on the network; EPUB optimization is enabled by default and can be adjusted
in the plugin settings (Optimizer tab).

## Develop

```
make install  # calibre-customize -b crossink_calibre_plugin
make test     # tests/run_tests.py under calibre-debug
make remove   # remove from Calibre
```

