"""
HTML cleaner for Xteink X4 EPUB Optimizer.
Handles: HTML repair, unused CSS removal, embedded font removal, whitespace/page-break normalization.
"""

import re
from pathlib import Path
from typing import Optional

from lxml import etree

# Calibre does not bundle cssutils, so unused-CSS / @font-face removal below
# uses a small dependency-free top-level rule filter (_filter_top_level_rules)
# instead of Inky's cssutils-based implementation. Behavior matches Inky for
# top-level style rules and @font-face rules; at-rules (@media, @import, ...)
# are kept verbatim, exactly as Inky kept non-STYLE_RULE rules.

XHTML_NS = 'http://www.w3.org/1999/xhtml'
FONT_EXTENSIONS = {'.ttf', '.otf', '.woff', '.woff2', '.eot'}
FONT_MEDIA_TYPES = {
    'application/font-woff', 'application/font-woff2',
    'font/woff', 'font/woff2', 'font/ttf', 'font/otf',
    'application/vnd.ms-opentype', 'application/x-font-ttf',
    'application/x-font-otf', 'application/font-sfnt',
}
HORIZONTAL_WHITESPACE = frozenset({' ', '\t', '\u00a0'})
OCEAN_OF_PDF_URL_RE = re.compile(
    r'(?:^|[/:.@])(?:www\.)?oceanofpdf(?:\.com)?(?:[/:?#]|$)', re.IGNORECASE
)
OCEAN_OF_PDF_TEXT_RE = re.compile(r'^oceanofpdf(?:com)?$', re.IGNORECASE)


def repair_html(html_bytes: bytes) -> bytes:
    """
    Repair malformed HTML/XHTML using lxml's recovery parser.
    Returns well-formed XHTML bytes.
    """
    # Try parsing as proper XML first
    try:
        tree = etree.fromstring(html_bytes)
        # Already valid - just re-serialize cleanly
        return etree.tostring(tree, encoding='unicode', pretty_print=True).encode('utf-8')
    except etree.XMLSyntaxError:
        pass

    # Fall back to HTML parser with recovery
    parser = etree.HTMLParser(recover=True, encoding='utf-8')
    try:
        tree = etree.fromstring(html_bytes, parser)
    except Exception:
        # Completely broken - return as-is
        return html_bytes

    if tree is None:
        return html_bytes

    # Re-serialize as XHTML
    result = etree.tostring(tree, encoding='unicode', pretty_print=True, method='html')
    return result.encode('utf-8')


def remove_oceanofpdf_containers(xhtml_bytes: bytes) -> tuple[bytes, int]:
    """Remove standalone Ocean of PDF link/text containers from XHTML."""
    try:
        tree = etree.fromstring(xhtml_bytes)
    except etree.XMLSyntaxError:
        parser = etree.HTMLParser(recover=True)
        tree = etree.fromstring(xhtml_bytes, parser)
        if tree is None:
            return xhtml_bytes, 0

    def local_name(element) -> str:
        return element.tag.split('}')[-1] if isinstance(element.tag, str) else ''

    def is_marker_text(element) -> bool:
        # A cover page can contain an image plus an OceanofPDF footer.  Image
        # alt text is not part of itertext(), so without this guard its body
        # looks like it contains only the footer and gets removed wholesale.
        if any(
            local_name(child) in {'img', 'image', 'svg', 'video', 'audio'}
            for child in element.iter()
        ):
            return False
        text = ''.join(element.itertext())
        normalized = re.sub(r'[^a-z0-9]+', '', text.casefold())
        return bool(OCEAN_OF_PDF_TEXT_RE.fullmatch(normalized))

    def contains_media(element) -> bool:
        return any(
            local_name(child) in {'img', 'image', 'svg', 'video', 'audio'}
            for child in element.iter()
        )

    def removable_container(element):
        closest_block = None
        outermost_marker_container = element if is_marker_text(element) else None
        parent = element.getparent()
        while parent is not None and local_name(parent) not in ('body', 'html'):
            if closest_block is None and local_name(parent) in {
                'p', 'div', 'section', 'aside', 'li', 'blockquote', 'figure'
            }:
                closest_block = parent
            if is_marker_text(parent):
                outermost_marker_container = parent
            parent = parent.getparent()
        if outermost_marker_container is not None:
            return outermost_marker_container
        return closest_block if closest_block is not None else element

    candidates = set()
    for element in tree.iter():
        if not isinstance(element.tag, str):
            continue
        href = element.get('href') or ''
        if OCEAN_OF_PDF_URL_RE.search(href) or is_marker_text(element):
            candidate = removable_container(element)
            if not contains_media(candidate):
                candidates.add(candidate)

    removable = [
        candidate for candidate in candidates
        if not any(
            other is not candidate and candidate in other.iterdescendants()
            for other in candidates
        )
    ]
    removed = 0
    for candidate in removable:
        parent = candidate.getparent()
        if parent is not None:
            parent.remove(candidate)
            removed += 1

    if removed == 0:
        return xhtml_bytes, 0
    return etree.tostring(tree, encoding='utf-8', pretty_print=True), removed


def _filter_top_level_rules(css_text: str, keep_rule) -> tuple[str, int]:
    """Split CSS into top-level rules and drop those ``keep_rule`` rejects.

    ``keep_rule(prelude, block)`` receives the selector/at-rule prelude and the
    raw ``{...}`` block (or ``None`` for ``;``-terminated statements) and returns
    True to keep. Returns (css_text, removed_count); on malformed CSS the input
    is returned unchanged with 0 removed (mirrors Inky's parse-failure path).
    Strings, comments and parentheses are respected while scanning.
    """
    out = []
    removed = 0
    i, n = 0, len(css_text)

    def skip_string(j):
        quote = css_text[j]
        j += 1
        while j < n:
            if css_text[j] == '\\':
                j += 2
                continue
            if css_text[j] == quote:
                return j + 1
            j += 1
        return n

    def skip_comment(j):
        end = css_text.find('*/', j + 2)
        return n if end == -1 else end + 2

    while i < n:
        start = i
        # Whitespace/comments between rules: keep verbatim.
        while i < n:
            if css_text[i].isspace():
                i += 1
            elif css_text.startswith('/*', i):
                i = skip_comment(i)
            else:
                break
        if i >= n:
            out.append(css_text[start:i])
            break

        prelude_start = i
        depth_paren = 0
        terminator = None
        while i < n:
            ch = css_text[i]
            if ch in ('"', "'"):
                i = skip_string(i)
                continue
            if css_text.startswith('/*', i):
                i = skip_comment(i)
                continue
            if ch == '(':
                depth_paren += 1
            elif ch == ')':
                depth_paren = max(0, depth_paren - 1)
            elif depth_paren == 0 and ch in '{;':
                terminator = ch
                break
            i += 1
        if terminator is None:
            return css_text, 0
        prelude = css_text[prelude_start:i].strip()
        segment_start = start

        if terminator == ';':
            i += 1
            if keep_rule(prelude, None):
                out.append(css_text[segment_start:i])
            else:
                removed += 1
            continue

        # '{': find the matching '}'.
        block_start = i
        depth = 0
        while i < n:
            ch = css_text[i]
            if ch in ('"', "'"):
                i = skip_string(i)
                continue
            if css_text.startswith('/*', i):
                i = skip_comment(i)
                continue
            if ch == '{':
                depth += 1
            elif ch == '}':
                depth -= 1
                if depth == 0:
                    i += 1
                    break
            i += 1
        else:
            return css_text, 0
        if keep_rule(prelude, css_text[block_start:i]):
            out.append(css_text[segment_start:i])
        else:
            removed += 1

    return ''.join(out), removed


def remove_unused_css(css_text: str, used_classes: set, used_ids: set, used_elements: set) -> tuple[str, int]:
    """
    Remove CSS rules that don't match any elements in the EPUB content.
    Returns (cleaned CSS text, count of removed rules).
    Top-level style rules only; at-rules are kept verbatim (Inky parity).
    """
    def keep(prelude, block):
        if block is None or prelude.startswith('@'):
            return True
        return _selector_matches_used(prelude, used_classes, used_ids, used_elements)

    return _filter_top_level_rules(css_text, keep)


def _selector_matches_used(selector_text: str, used_classes: set, used_ids: set, used_elements: set) -> bool:
    """Check if a CSS selector potentially matches any used classes, IDs, or elements."""
    # Always keep broad document selectors.
    if selector_text.strip() in ('*', 'html', 'body'):
        return True

    selectors = re.split(r'\s*,\s*', selector_text)

    for sel in selectors:
        classes = re.findall(r'\.([a-zA-Z_][\w-]*)', sel)
        ids = re.findall(r'#([a-zA-Z_][\w-]*)', sel)

        if classes or ids:
            classes_match = all(c in used_classes for c in classes)
            ids_match = all(i in used_ids for i in ids)
            if classes_match and ids_match:
                return True
            continue

        # Keep pseudo-class/element rules and attribute selectors when there is
        # no class/id anchor to prove them dead.
        if '::' in sel or ':' in sel or '[' in sel:
            return True

        elements = re.findall(r'(?:^|[\s>+~])([a-zA-Z][\w-]*)', sel.strip())
        if elements and any(e.lower() in used_elements for e in elements):
            return True

    return False


def collect_stylesheet_links(xhtml_bytes: bytes) -> list[str]:
    """Return stylesheet hrefs referenced by XHTML <link> elements."""
    try:
        parser = etree.HTMLParser(recover=True)
        tree = etree.fromstring(xhtml_bytes, parser)
    except Exception:
        return []

    links = []
    for el in tree.iter():
        tag = el.tag
        if not isinstance(tag, str):
            continue
        tag = tag.split('}')[-1] if '}' in tag else tag
        if tag.lower() != 'link':
            continue

        href = el.get('href', '')
        rel = el.get('rel', '').lower().split()
        link_type = el.get('type', '').lower()
        if href and ('stylesheet' in rel or link_type == 'text/css'):
            links.append(href)

    return links


def remove_stylesheet_links(xhtml_bytes: bytes, hrefs_to_remove: set[str]) -> tuple[bytes, int]:
    """Remove XHTML stylesheet links whose raw href is in hrefs_to_remove."""
    if not hrefs_to_remove:
        return xhtml_bytes, 0

    try:
        parser = etree.HTMLParser(recover=True)
        tree = etree.fromstring(xhtml_bytes, parser)
    except Exception:
        return xhtml_bytes, 0

    removed = 0
    for el in list(tree.iter()):
        tag = el.tag
        if not isinstance(tag, str):
            continue
        tag = tag.split('}')[-1] if '}' in tag else tag
        if tag.lower() != 'link':
            continue

        href = el.get('href', '')
        rel = el.get('rel', '').lower().split()
        link_type = el.get('type', '').lower()
        if href in hrefs_to_remove and ('stylesheet' in rel or link_type == 'text/css'):
            parent = el.getparent()
            if parent is not None:
                parent.remove(el)
                removed += 1

    if removed == 0:
        return xhtml_bytes, 0

    result = etree.tostring(tree, encoding='unicode', pretty_print=True, method='html')
    return result.encode('utf-8'), removed


def collect_used_selectors(xhtml_bytes: bytes) -> tuple[set, set, set]:
    """
    Parse XHTML and collect all used CSS classes, IDs, and element names.
    Returns (classes, ids, elements).
    """
    classes = set()
    ids = set()
    elements = set()

    try:
        parser = etree.HTMLParser(recover=True)
        tree = etree.fromstring(xhtml_bytes, parser)
    except Exception:
        return classes, ids, elements

    for el in tree.iter():
        # Element name (strip namespace)
        tag = el.tag
        if isinstance(tag, str):
            tag = tag.split('}')[-1] if '}' in tag else tag
            elements.add(tag.lower())

        # Classes
        class_attr = el.get('class', '')
        if class_attr:
            for cls in class_attr.split():
                classes.add(cls)

        # IDs
        id_attr = el.get('id', '')
        if id_attr:
            ids.add(id_attr)

    return classes, ids, elements


def remove_embedded_fonts_from_css(css_text: str) -> tuple[str, int]:
    """
    Remove @font-face rules from CSS.
    Returns (cleaned CSS, count of removed @font-face rules).
    """
    def keep(prelude, block):
        return not (block is not None and prelude.lower().startswith('@font-face'))

    return _filter_top_level_rules(css_text, keep)


def find_font_files(file_list: list[str]) -> list[str]:
    """Find all font files in the EPUB by extension and media type."""
    fonts = []
    for filepath in file_list:
        ext = Path(filepath).suffix.lower()
        if ext in FONT_EXTENSIONS:
            fonts.append(filepath)
    return fonts


def is_font_media_type(media_type: str) -> bool:
    """Check if a media type string indicates a font file."""
    return media_type.lower() in FONT_MEDIA_TYPES


def _has_text_content(text: Optional[str]) -> bool:
    """
    Treat visible text as content, and also preserve pure horizontal whitespace.

    This keeps markup like <span>          </span> intact while still allowing
    newline-only formatting whitespace to count as empty.
    """
    if not text:
        return False

    if text.strip():
        return True

    return all(ch in HORIZONTAL_WHITESPACE for ch in text)


def normalize_whitespace(xhtml_bytes: bytes) -> tuple[bytes, int]:
    """
    Strip excessive blank paragraphs and empty divs from XHTML content.
    Returns (cleaned bytes, count of removed elements).
    """
    try:
        tree = etree.fromstring(xhtml_bytes)
    except etree.XMLSyntaxError:
        parser = etree.HTMLParser(recover=True)
        tree = etree.fromstring(xhtml_bytes, parser)
        if tree is None:
            return xhtml_bytes, 0

    removed = 0
    ns = XHTML_NS

    # Find consecutive empty paragraphs (more than 2 in a row)
    empty_streak = []
    for el in tree.iter():
        tag = el.tag.split('}')[-1] if '}' in str(el.tag) else str(el.tag)

        if tag in ('p', 'div'):
            has_text_content = _has_text_content(el.text)
            has_children = len(el) > 0

            # Check if truly empty (no direct text, no child elements)
            if not has_text_content and not has_children:
                empty_streak.append(el)
            else:
                # Reset streak, remove excess empties (keep max 1)
                if len(empty_streak) > 1:
                    for empty_el in empty_streak[1:]:
                        parent = empty_el.getparent()
                        if parent is not None:
                            # Preserve tail text
                            if empty_el.tail:
                                prev = empty_el.getprevious()
                                if prev is not None:
                                    prev.tail = (prev.tail or '') + empty_el.tail
                                else:
                                    parent.text = (parent.text or '') + empty_el.tail
                            parent.remove(empty_el)
                            removed += 1
                empty_streak = []

    # Handle remaining streak
    if len(empty_streak) > 1:
        for empty_el in empty_streak[1:]:
            parent = empty_el.getparent()
            if parent is not None:
                if empty_el.tail:
                    prev = empty_el.getprevious()
                    if prev is not None:
                        prev.tail = (prev.tail or '') + empty_el.tail
                    else:
                        parent.text = (parent.text or '') + empty_el.tail
                parent.remove(empty_el)
                removed += 1

    result = etree.tostring(tree, encoding='unicode', pretty_print=True)
    return result.encode('utf-8'), removed


# Attributes to keep during stripping (essential for EPUB rendering)
KEEP_ATTRS = frozenset({
    'class', 'id', 'href', 'src', 'style', 'alt', 'title',
    'type', 'name', 'content', 'charset', 'http-equiv',
    'xmlns', 'version', 'media-type', 'properties',
    'rel', 'media', 'width', 'height', 'colspan', 'rowspan',
    'scope', 'headers', 'border', 'cellpadding', 'cellspacing',
})

# Attribute prefixes to always strip
STRIP_ATTR_PREFIXES = ('data-', 'aria-', 'epub:')


def strip_unnecessary_attributes(xhtml_bytes: bytes) -> tuple[bytes, int]:
    """
    Strip decorative/accessibility attributes that e-ink readers ignore.
    Reduces file size and parsing overhead for the 380KB-RAM ESP32-C3.

    Keeps: class, id, href, src, style, alt, title, xmlns, and other
    essential XHTML/EPUB attributes.

    Returns (cleaned bytes, count of removed attributes).
    """
    try:
        tree = etree.fromstring(xhtml_bytes)
    except etree.XMLSyntaxError:
        parser = etree.HTMLParser(recover=True)
        tree = etree.fromstring(xhtml_bytes, parser)
        if tree is None:
            return xhtml_bytes, 0

    removed = 0

    for el in tree.iter():
        if not isinstance(el.tag, str):
            continue

        is_pagebreak_marker = _is_pagebreak_marker(el)
        attrs_to_remove = []
        for attr in el.attrib:
            # Get local attribute name (strip namespace)
            attr_local = attr.split('}')[-1] if '}' in attr else attr
            attr_name = attr_local.lower()

            # Skip namespace declarations
            if attr.startswith('{') and attr_local in ('xmlns',):
                continue

            if is_pagebreak_marker and attr_name in ('aria-label', 'role', 'epub:type'):
                continue

            # Check if it's a kept attribute
            if attr_name in KEEP_ATTRS:
                continue

            # Check for namespace-prefixed essential attrs (xlink:href etc)
            if attr_local in ('href', 'src', 'type', 'lang'):
                continue

            # Strip known-useless prefixes
            if any(attr_name.startswith(p) for p in STRIP_ATTR_PREFIXES):
                attrs_to_remove.append(attr)
                continue

            # Strip other non-essential attributes
            if attr_name in ('role', 'tabindex', 'accesskey', 'draggable',
                             'contenteditable', 'spellcheck', 'autocorrect',
                             'autocapitalize', 'autofocus', 'dir',
                             'translate', 'inputmode', 'enterkeyhint',
                             'hidden', 'inert', 'popover'):
                attrs_to_remove.append(attr)

        for attr in attrs_to_remove:
            del el.attrib[attr]
            removed += 1

    if removed > 0:
        result = etree.tostring(tree, encoding='unicode', pretty_print=True)
        return result.encode('utf-8'), removed

    return xhtml_bytes, removed


def _is_pagebreak_marker(el) -> bool:
    role = el.get('role') or ''
    if _contains_token(role, 'doc-pagebreak'):
        return True

    for attr, value in el.attrib.items():
        attr_local = attr.split('}')[-1] if '}' in attr else attr
        if attr_local.lower() in ('type', 'epub:type') and _contains_token(value, 'pagebreak'):
            return True

    return False


def _contains_token(value: str, token: str) -> bool:
    return token in value.split()


def add_chapter_page_breaks(xhtml_bytes: bytes) -> bytes:
    """
    Add CSS page-break-before to chapter headings (h1, h2) if not already present.
    This ensures proper chapter separation on e-readers.
    """
    try:
        tree = etree.fromstring(xhtml_bytes)
    except etree.XMLSyntaxError:
        return xhtml_bytes

    # Find <head> to inject CSS if needed
    head = tree.find('.//{http://www.w3.org/1999/xhtml}head')
    if head is None:
        head = tree.find('.//head')
    if head is None:
        return xhtml_bytes

    # Check if page-break CSS already exists
    existing_styles = head.findall('.//{http://www.w3.org/1999/xhtml}style')
    if not existing_styles:
        existing_styles = head.findall('.//style')

    has_page_break = False
    for style in existing_styles:
        if style.text and 'page-break-before' in style.text:
            has_page_break = True
            break

    if not has_page_break:
        # Add page-break style
        ns = tree.tag.split('}')[0] + '}' if '}' in tree.tag else ''
        style_el = etree.SubElement(head, f'{ns}style', type='text/css')
        style_el.text = '\nh1, h2 { page-break-before: always; }\n'

    return etree.tostring(tree, encoding='unicode', pretty_print=True).encode('utf-8')
