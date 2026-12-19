# Vendored: Inky epubkit_pipeline (GPL-3.0)

Copied from `backend/app/optimizer/epubkit_pipeline/` in
https://github.com/uxjulia/inky-self-hosted (GPL-3.0; see the repo-root
`LICENSE`). `epub_validation.py` in the parent package is likewise from
Inky's `backend/app/epub_validation.py`.

Local modifications for Calibre's bundled Python / plugin needs:

- `epub_processor.py`: added `ProcessingOptions.generate_crossink_sidecars`
  (default on). When off, the X-locations manifest, CrossInk optimizer
  manifest/index, and prebuilt PXC2 files are not written, so output
  suits upstream CrossPoint firmware too. Exposed in plugin preferences
  as "Embed CrossInk sidecars".

- `html_cleaner.py`: `cssutils` is not bundled with Calibre. The two
  cssutils-based functions (`remove_unused_css`,
  `remove_embedded_fonts_from_css`) are reimplemented on a small
  dependency-free top-level CSS rule filter (`_filter_top_level_rules`),
  preserving Inky's semantics (top-level style rules evaluated, at-rules
  kept verbatim, malformed CSS returned unchanged).
- `image_processor.py`: `cairosvg`/libcairo is not bundled with Calibre.
  SVG rasterization falls back to Qt's `QSvgRenderer` (bundled) when
  CairoSVG is unavailable.

Everything else is verbatim upstream, including Inky's defaults in
`epub_processor.ProcessingOptions`. The plugin adapter
(`../optimizer.py`) keeps Inky's `sys.path`-insert loading style from
Inky's `optimizer/service.py`.
