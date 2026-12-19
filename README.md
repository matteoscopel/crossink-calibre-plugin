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

## Install

```
make zip   # produces crossink-calibre-plugin-v0.2.2.zip
```

In Calibre: **Preferences → Advanced → Plugins → Load plugin from file**,
select the ZIP itself (do not extract). The device appears once discoverable
on the network; enable "Optimize EPUBs before transfer" in the plugin
settings to apply Inky's optimizer on send.

## Develop

```
make install  # calibre-customize -b crossink_calibre_plugin
make test     # tests/run_tests.py under calibre-debug
make remove   # remove from Calibre
```

