"""EPUB optimizer adapter for CrossInk Calibre.

Wraps Inky's epubkit pipeline (``backend/app/optimizer/epubkit_pipeline`` in
https://github.com/uxjulia/inky-self-hosted, GPL-3.0 — see the plugin README
and LICENSE) and exposes the interface the device driver already uses, so
``driver.py``/``summary.py`` need no changes beyond the options they pass in:

    resolve_profile(device_target, detected_device) -> (key, profile dict)
    optimize_epub(in_path, out_path, profile, opts, log_fn=None) -> summary dict

On top of image resizing/grayscale, the Inky pipeline additionally:

* quantizes images to 4 e-ink gray levels with contrast boost,
* tree-shakes unused CSS, strips decorative HTML attributes, cleans text,
* splits over-long sections, repairs TOC/NCX, generates a missing cover,
* and writes the CrossInk sidecars the firmware reads:
  ``META-INF/x-locations.json`` (stable reference pages),
  ``META-INF/crossink/optimizer-v1.json`` + ``optimizer-images-v1.idx`` and
  prebuilt ``META-INF/crossink/pxc/*.pxc2`` image caches.

Calibre adaptation notes (vs. Inky upstream):

* ``cssutils`` is not bundled with Calibre; ``html_cleaner`` carries a small
  dependency-free replacement for its two uses (see that module).
* ``cairosvg``/libcairo is not bundled; SVG rasterization falls back to
  Qt's ``QSvgRenderer`` (bundled with Calibre) in ``image_processor``.
* The upstream CrossPoint plugin's paragraph splitter (``textsplit.py``)
  is *not* layered on top: it would invalidate the x-locations manifest.
  Inky's section splitter is the CrossInk-intended mechanism.
"""

import os
import sys
import time

PIPELINE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            'epubkit_pipeline')
if PIPELINE_DIR not in sys.path:
    sys.path.insert(0, PIPELINE_DIR)

from .epub_validation import EpubValidationError, validate_epub_archive  # noqa: E402

# Device profiles use landscape native-panel dimensions (the firmware
# renders rotated; image bounds are in native panel coordinates).
# Order/labels mirror Inky's "Optimize for" device list. Panel sizes:
# X3 528x792 portrait (792x528 native), EEGO A4 UC8279C 768x552, all other
# listed boards 800x480 native (X4/X4 Pro/X4 Classic/Sticky SSD1677, BOOX
# Picco SSD1677/2677) — per CrossInk firmware + freeink-sdk BoardConfig.
DEVICE_PROFILES = {
    'x4': {'width': 800, 'height': 480, 'label': 'Xteink X4'},
    'x3': {'width': 792, 'height': 528, 'label': 'Xteink X3'},
    'x4-pro': {'width': 800, 'height': 480, 'label': 'Xteink X4 Pro'},
    'x4-classic': {'width': 800, 'height': 480, 'label': 'Xteink X4 Classic'},
    'sticky': {'width': 800, 'height': 480, 'label': 'Seeed Studio Sticky'},
    'picco': {'width': 800, 'height': 480, 'label': 'BOOX Picco'},
    'eego-a4': {'width': 768, 'height': 552, 'label': 'EEGO A4'},
}
# Display order for the settings combo (Inky's list order).
DEVICE_PROFILE_ORDER = ['x4', 'x3', 'x4-pro', 'x4-classic', 'sticky',
                        'picco', 'eego-a4']
DEFAULT_DEVICE = 'x4'


def _detected_profile_key(detected_device):
    """Map a /api/status ``device`` string to a profile key (fuzzy)."""
    detected = str(detected_device or '').strip().lower()
    if 'eego' in detected:
        return 'eego-a4'
    if 'picco' in detected:
        return 'picco'
    if 'sticky' in detected:
        return 'sticky'
    if 'x3' in detected:
        return 'x3'
    if 'x4' in detected and 'classic' in detected:
        return 'x4-classic'
    if 'x4' in detected and 'pro' in detected:
        return 'x4-pro'
    if 'x4' in detected:
        return 'x4'
    return DEFAULT_DEVICE


def resolve_profile(device_target, detected_device):
    """Resolve 'auto' | profile key (+ detected model) to (key, profile dict)."""
    if device_target and str(device_target).lower() in DEVICE_PROFILES:
        key = str(device_target).lower()
    else:  # 'auto' (or anything unexpected)
        key = _detected_profile_key(detected_device)
    return key, DEVICE_PROFILES[key]


# Defaults mirror Inky's frontend defaultOptimizerSettings
# (frontend/src/appConstants.ts) — the settings the Inky UI ships with.
DEFAULT_JPEG_QUALITY = 70
DEFAULT_CONTRAST_FACTOR = 1.2
DEFAULT_CHARACTERS_PER_REFERENCE_PAGE = 1500
DEFAULT_FILENAME_RENDER_FIRST = 'Book Title'
DEFAULT_FILENAME_RENDER_SECOND = 'Author'


class Options(object):
    def __init__(self, quality=DEFAULT_JPEG_QUALITY, grayscale=True,
                 contrast_boost=True, contrast_factor=DEFAULT_CONTRAST_FACTOR,
                 eink_quantize=True, preserve_cover_color=False,
                 light_novel=False, remove_fonts=True, remove_css=True,
                 text_cleanup=True, split_text=True,
                 section_split_word_threshold=8000,
                 section_split_byte_threshold=32768,
                 section_split_hard_byte_limit=49152,
                 characters_per_reference_page=DEFAULT_CHARACTERS_PER_REFERENCE_PAGE,
                 use_original_filename=True,
                 filename_render_first=DEFAULT_FILENAME_RENDER_FIRST,
                 filename_render_second=DEFAULT_FILENAME_RENDER_SECOND,
                 crossink_sidecars=True):
        self.quality = int(quality)
        self.grayscale = bool(grayscale)
        self.contrast_boost = bool(contrast_boost)
        self.contrast_factor = float(contrast_factor)
        self.eink_quantize = bool(eink_quantize)
        self.preserve_cover_color = bool(preserve_cover_color)
        self.light_novel = bool(light_novel)
        self.remove_fonts = bool(remove_fonts)
        self.remove_css = bool(remove_css)
        self.text_cleanup = bool(text_cleanup)
        # "Split large chapters ..." checkbox; Inky section splitting only
        # (see module docstring for why the old paragraph splitter is gone).
        self.split_text = bool(split_text)
        self.section_split_word_threshold = int(section_split_word_threshold)
        self.section_split_byte_threshold = int(section_split_byte_threshold)
        self.section_split_hard_byte_limit = int(section_split_hard_byte_limit)
        self.characters_per_reference_page = int(characters_per_reference_page)
        # Inky default (frontend): keep the original filename. Renaming to
        # the rendered Author - Title form is opt-in (see driver wiring).
        self.use_original_filename = bool(use_original_filename)
        self.filename_render_first = filename_render_first or ''
        self.filename_render_second = filename_render_second or ''
        # CrossInk-only sidecars (x-locations + PXC2 caches); off makes the
        # output a plain EPUB usable with upstream CrossPoint firmware too.
        self.crossink_sidecars = bool(crossink_sidecars)


def optimize_epub(in_path, out_path, profile, opts, log_fn=None):
    """Optimize an EPUB at ``in_path``, writing the result to ``out_path``.

    ``profile`` is a device-profile dict from :func:`resolve_profile`;
    ``log_fn(tag, message)`` receives per-step events (may be None).
    Returns a summary dict in the shape ``summary.py`` expects.
    Raises on failure so the driver can fall back to the original file.
    """
    from epub_processor import ProcessingOptions, process_epub  # noqa: E402

    start = time.time()
    steps = []

    def log(tag, message):
        steps.append((tag, message))
        if log_fn is not None:
            try:
                log_fn(tag, message)
            except Exception:
                pass

    orig_size = os.path.getsize(in_path)
    summary = {
        'name': os.path.basename(in_path),
        'orig_size': orig_size,
        'new_size': orig_size,
        'images': 0, 'cropped': 0, 'errors': 0, 'fixes': 0,
        'profile': profile['label'],
        'steps': steps,
        'elapsed': 0.0,
    }

    try:
        validate_epub_archive(in_path)
    except EpubValidationError as exc:
        raise ValueError('Cannot optimize an incomplete or invalid EPUB: %s' % exc)

    target_key = _profile_key(profile)
    log('INFO', '%s (%s) — target %s %dx%d, quality %d%%, grayscale %s, '
                '4-level %s, contrast %s' % (
                    summary['name'], _human(orig_size), profile['label'],
                    profile['width'], profile['height'], opts.quality,
                    'ON' if opts.grayscale else 'OFF',
                    'ON' if (opts.grayscale and opts.eink_quantize) else 'OFF',
                    ('%.1fx' % opts.contrast_factor) if opts.contrast_boost else 'OFF'))

    processing_options = ProcessingOptions(
        grayscale=opts.grayscale,
        preserve_cover_color=opts.preserve_cover_color,
        contrast_boost=opts.contrast_boost,
        contrast_factor=opts.contrast_factor,
        quality=opts.quality,
        max_width=profile['width'],
        max_height=profile['height'],
        target_device=target_key,
        eink_quantize=bool(opts.grayscale and opts.eink_quantize),
        remove_fonts=opts.remove_fonts,
        remove_unused_css=opts.remove_css,
        light_novel_mode=opts.light_novel,
        characters_per_reference_page=opts.characters_per_reference_page,
        split_long_sections=opts.split_text,
        section_split_word_threshold=opts.section_split_word_threshold,
        section_split_byte_threshold=opts.section_split_byte_threshold,
        section_split_hard_byte_limit=opts.section_split_hard_byte_limit,
        text_cleanup=opts.text_cleanup,
        use_original_filename=opts.use_original_filename,
        filename_render_first=opts.filename_render_first,
        filename_render_second=opts.filename_render_second,
        generate_crossink_sidecars=opts.crossink_sidecars,
    )

    def _progress(_pct, message):
        log('OPT', message)

    report = process_epub(str(in_path), str(out_path), processing_options,
                          _progress)
    if not report.success:
        raise RuntimeError(report.error or 'EPUB optimization failed')

    try:
        validate_epub_archive(out_path)
    except EpubValidationError as exc:
        raise RuntimeError('Optimizer produced an incomplete EPUB: %s' % exc)

    summary['new_size'] = report.optimized_size or os.path.getsize(out_path)
    summary['images'] = report.images_converted
    summary['fixes'] = (
        report.fonts_removed + report.css_rules_removed
        + report.css_files_removed + report.svg_covers_fixed
        + report.metadata_items_stripped
        + report.empty_spine_items_collapsed + report.whitespace_cleaned
        + report.oceanofpdf_containers_removed + report.attrs_stripped
        + report.text_fixes_total + report.os_artifacts_removed
        + (1 if report.cover_generated else 0)
        + report.x_locations + report.crossink_image_caches)
    summary['elapsed'] = time.time() - start
    log('DONE', '%s — %d image(s) converted, %s → %s in %.1fs' % (
        report.summary(), summary['images'], _human(summary['orig_size']),
        _human(summary['new_size']), summary['elapsed']))
    return summary


def render_output_filename(epub_path, render_first, render_second):
    """Inky-style device filename from EPUB metadata, or None on failure.

    Mirrors Inky service._render_output_filename: the two render templates
    (default 'Book Title' / 'Author') are filled from OPF metadata and
    joined as ``<first> - <second>.epub``, sanitized by the pipeline's
    ``format_filename``. Returns None if metadata cannot be read, so the
    caller keeps the original/Calibre-templated filename.
    """
    import zipfile

    from lxml import etree

    def resolve(template, metadata):
        value = (template or '').strip()
        replacements = {
            'Book Title': metadata.get('title', ''),
            'Author': metadata.get('author', ''),
        }
        for token, replacement in replacements.items():
            value = value.replace(token, replacement or '')
        return ' '.join(value.split())

    try:
        from metadata_handler import extract_metadata, format_filename

        with zipfile.ZipFile(epub_path) as archive:
            container = etree.fromstring(archive.read('META-INF/container.xml'))
            opf_path = None
            for element in container.iter():
                if isinstance(element.tag, str) and element.tag.split('}')[-1] == 'rootfile':
                    opf_path = element.get('full-path')
                    break
            if not opf_path:
                return None
            opf_tree = etree.ElementTree(etree.fromstring(archive.read(opf_path)))
        metadata = extract_metadata(opf_tree)
        first = resolve(render_first, metadata)
        second = resolve(render_second, metadata)
        if not first and not second:
            return None
        return format_filename(first, second, 'title-author') or None
    except Exception:
        return None


def _profile_key(profile):
    for key, candidate in DEVICE_PROFILES.items():
        if candidate is profile:
            return key
    # Fall back to matching by dimensions/label (driver passes our dicts).
    for key, candidate in DEVICE_PROFILES.items():
        if (candidate['width'], candidate['height']) == (
                profile.get('width'), profile.get('height')):
            return key
    return DEFAULT_DEVICE


def _human(n):
    n = float(n or 0)
    for unit in ('B', 'KB', 'MB', 'GB'):
        if n < 1024.0 or unit == 'GB':
            return '%.1f %s' % (n, unit) if unit != 'B' else '%d B' % int(n)
        n /= 1024.0
    return '%.1f GB' % n
