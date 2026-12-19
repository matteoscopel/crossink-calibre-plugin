"""Adapter-level tests: crossink_calibre_plugin.optimizer.optimize_epub.

Ported from Inky's test_optimizer_service.py (which targets the FastAPI
service layer) to this plugin's driver-facing adapter API.
"""

import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from crossink_calibre_plugin.optimizer import (  # noqa: E402
    DEVICE_PROFILE_ORDER,
    Options,
    optimize_epub,
    render_output_filename,
    resolve_profile,
)


def write_minimal_epub(path, title, author, *, chapter_text="Complete",
                       embedded_font=False):
    font_items = ""
    if embedded_font:
        font_items = (
            '<item id="publisher-font" href="fonts/publisher.ttf" media-type="font/ttf"/>'
            '<item id="style" href="style.css" media-type="text/css"/>'
        )
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("mimetype", "application/epub+zip")
        archive.writestr(
            "META-INF/container.xml",
            """<?xml version="1.0"?>
<container xmlns="urn:oasis:names:tc:opendocument:xmlns:container" version="1.0">
  <rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles>
</container>""",
        )
        archive.writestr(
            "OEBPS/content.opf",
            f"""<?xml version="1.0"?>
<package xmlns:dc="http://purl.org/dc/elements/1.1/" version="3.0">
  <metadata><dc:title>{title}</dc:title><dc:creator>{author}</dc:creator></metadata>
  <manifest><item id="chapter" href="chapter.xhtml" media-type="application/xhtml+xml"/>{font_items}</manifest>
  <spine><itemref idref="chapter"/></spine>
</package>""",
        )
        chapter = (
            '<html><head><link rel="stylesheet" href="style.css"/></head>'
            f'<body><p>{chapter_text}</p></body></html>'
            if embedded_font else f"<html><body>{chapter_text}</body></html>"
        )
        archive.writestr("OEBPS/chapter.xhtml", chapter)
        if embedded_font:
            archive.writestr("OEBPS/fonts/publisher.ttf", b"publisher font fixture")
            archive.writestr(
                "OEBPS/style.css",
                '@font-face { font-family: Publisher; src: url("fonts/publisher.ttf"); }'
                'p { font-family: Publisher; }',
            )


class AdapterTests(unittest.TestCase):
    def run_optimizer(self, epub_path, tmpdir, **opts_kwargs):
        _key, profile = resolve_profile('auto', 'X4')
        out = Path(tmpdir) / "optimized.epub"
        summary = optimize_epub(str(epub_path), str(out), profile,
                                Options(**opts_kwargs))
        return out, summary

    def test_preserves_curly_quotes_by_default(self):
        text = "“Hello,” she said. ‘It’s fine.’"
        with tempfile.TemporaryDirectory() as tmp:
            epub_path = Path(tmp) / "source.epub"
            write_minimal_epub(epub_path, "The Book", "O'Brian", chapter_text=text)
            out, _summary = self.run_optimizer(epub_path, tmp)
            with zipfile.ZipFile(out) as archive:
                chapter = archive.read("OEBPS/chapter.xhtml").decode("utf-8")
            self.assertIn(text, chapter)

    def test_embedded_fonts_removed_by_default_and_can_be_kept(self):
        for remove_fonts in (True, False):
            with self.subTest(remove_fonts=remove_fonts):
                with tempfile.TemporaryDirectory() as tmp:
                    epub_path = Path(tmp) / "source.epub"
                    write_minimal_epub(epub_path, "Font Book", "Author",
                                       embedded_font=True)
                    out, _summary = self.run_optimizer(
                        epub_path, tmp, remove_fonts=remove_fonts)
                    with zipfile.ZipFile(out) as archive:
                        self.assertEqual(
                            "OEBPS/fonts/publisher.ttf" in archive.namelist(),
                            not remove_fonts)

    def test_sidecars_written_and_stored(self):
        with tempfile.TemporaryDirectory() as tmp:
            epub_path = Path(tmp) / "source.epub"
            write_minimal_epub(epub_path, "Sidecar Book", "Author")
            out, summary = self.run_optimizer(epub_path, tmp)
            self.assertEqual(summary['images'], 0)
            with zipfile.ZipFile(out) as archive:
                names = archive.namelist()
                self.assertEqual(names[0], 'mimetype')
                self.assertIn('META-INF/x-locations.json', names)
                self.assertIn('META-INF/crossink/optimizer-v1.json', names)
                self.assertIn('META-INF/crossink/optimizer-images-v1.idx', names)
                infos = {i.filename: i.compress_type for i in archive.infolist()}
                self.assertEqual(infos['mimetype'], zipfile.ZIP_STORED)
                self.assertEqual(
                    infos['META-INF/crossink/optimizer-images-v1.idx'],
                    zipfile.ZIP_STORED)
                self.assertEqual(
                    infos['META-INF/crossink/optimizer-v1.json'],
                    zipfile.ZIP_STORED)

    def test_all_inky_device_profiles(self):
        self.assertEqual(
            DEVICE_PROFILE_ORDER,
            ['x4', 'x3', 'x4-pro', 'x4-classic', 'sticky', 'picco', 'eego-a4'])
        expectations = {
            'X4': ('x4', 800, 480),
            'X3': ('x3', 792, 528),
            'X4 Pro': ('x4-pro', 800, 480),
            'X4 Classic': ('x4-classic', 800, 480),
            'Sticky': ('sticky', 800, 480),
            'Picco': ('picco', 800, 480),
            'EEGO A4': ('eego-a4', 768, 552),
            'Something Unknown': ('x4', 800, 480),
        }
        for detected, (key, width, height) in expectations.items():
            with self.subTest(detected=detected):
                got_key, profile = resolve_profile('auto', detected)
                self.assertEqual(got_key, key)
                self.assertEqual((profile['width'], profile['height']),
                                 (width, height))
        # Manual override wins over detection.
        key, _profile = resolve_profile('eego-a4', 'X4')
        self.assertEqual(key, 'eego-a4')

    def test_render_output_filename(self):
        with tempfile.TemporaryDirectory() as tmp:
            epub_path = Path(tmp) / "source.epub"
            write_minimal_epub(epub_path, "The Book", "O'Brian")
            self.assertEqual(
                render_output_filename(epub_path, 'Book Title', 'Author'),
                "The Book - O'Brian.epub")
            self.assertEqual(
                render_output_filename(epub_path, 'Author', 'Book Title'),
                "O'Brian - The Book.epub")
            self.assertIsNone(
                render_output_filename(epub_path, '', ''))

    def test_inky_defaults(self):
        opts = Options()
        self.assertEqual(opts.quality, 70)
        self.assertEqual(opts.contrast_factor, 1.2)
        self.assertTrue(opts.use_original_filename)
        self.assertTrue(opts.crossink_sidecars)
        self.assertEqual(opts.characters_per_reference_page, 1500)
        self.assertEqual(opts.filename_render_first, 'Book Title')
        self.assertEqual(opts.filename_render_second, 'Author')

    def test_sidecars_can_be_disabled_for_crosspoint(self):
        with tempfile.TemporaryDirectory() as tmp:
            epub_path = Path(tmp) / "source.epub"
            write_minimal_epub(epub_path, "Plain Book", "Author")
            out, _summary = self.run_optimizer(
                epub_path, tmp, crossink_sidecars=False)
            with zipfile.ZipFile(out) as archive:
                names = archive.namelist()
                self.assertNotIn('META-INF/x-locations.json', names)
                self.assertFalse(
                    any(n.startswith('META-INF/crossink/') for n in names))
                self.assertEqual(names[0], 'mimetype')

    def test_invalid_epub_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "bad.epub"
            bad.write_bytes(b"not a zip")
            with self.assertRaises(Exception):
                self.run_optimizer(bad, tmp)


if __name__ == "__main__":
    unittest.main()
