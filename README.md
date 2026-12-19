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

## Why this instead of the CrossPoint plugin?

Shared base (discovery, upload, on-device marking), but built for **CrossInk** firmware:

- **Better optimizations (Inky pipeline):** 4-level e-ink quantization with contrast boost (vs. plain grayscale), CSS tree-shaking, HTML/text cleanup, SVG rasterization, TOC/cover repair, and long-section splitting — plus the sidecars CrossInk actually reads: stable reference page numbers (`x-locations.json`) and prebuilt PXC2 image caches for faster image rendering. Upstream instead writes a position map CrossInk ignores. (Trade-off: embedded caches make the .epub somewhat larger.)
- **More devices:** all seven Inky targets — Xteink X4, X3, X4 Pro, X4 Classic, Seeed Sticky, BOOX Picco, EEGO A4 — vs. upstream's X3/X4 only. Auto-detect by board name.
- **Better settings UX:** tabbed panel (Optimizer first, no scrolling), optimization **on by default**, Inky-matching options/defaults with Reset Defaults, and an **optional** log window (upstream always shows its console dialog).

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

