from calibre.utils.config import JSONConfig
from qt.core import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QSlider,
    QSpinBox,
    QTabWidget,
    Qt,
    QVBoxLayout,
    QWidget,
)

from .log import get_log_text


PREFS = JSONConfig('plugins/crossink_calibre_plugin')
# Package was named crossink_reader in v0.1.0-v0.2.1; carry its settings
# over once so the rename doesn't reset user preferences.
_OLD_PREFS = JSONConfig('plugins/crossink_reader')
PREFS.defaults['host'] = '192.168.4.1'
PREFS.defaults['port'] = 81
PREFS.defaults['path'] = '/'
PREFS.defaults['chunk_size'] = 2048
PREFS.defaults['debug'] = False
PREFS.defaults['fetch_metadata'] = False
PREFS.defaults['send_to_root'] = False
PREFS.defaults['overwrite_existing'] = False
PREFS.defaults['upload_template'] = ''
PREFS.defaults['upload_retries'] = 3
PREFS.defaults['retry_delay'] = 2
PREFS.defaults['book_cooldown'] = 1
PREFS.defaults['socket_timeout'] = 30
# Optimizer settings (defaults mirror Inky's frontend
# defaultOptimizerSettings in inky-self-hosted: frontend/src/appConstants.ts).
PREFS.defaults['optimize'] = True
PREFS.defaults['optimize_show_log'] = False
PREFS.defaults['optimize_use_original_filename'] = True
PREFS.defaults['optimize_filename_render_first'] = 'Book Title'
PREFS.defaults['optimize_filename_render_second'] = 'Author'
PREFS.defaults['optimize_grayscale'] = True
PREFS.defaults['optimize_quality'] = 70
PREFS.defaults['optimize_contrast_boost'] = True
PREFS.defaults['optimize_contrast_factor'] = 1.2
PREFS.defaults['optimize_eink_quantize'] = True
PREFS.defaults['optimize_preserve_cover_color'] = False
PREFS.defaults['optimize_light_novel'] = False
PREFS.defaults['optimize_remove_fonts'] = True
# No UI in Inky for these two; kept as prefs (default on, Inky behavior).
PREFS.defaults['optimize_remove_css'] = True
PREFS.defaults['optimize_text_cleanup'] = True
PREFS.defaults['optimize_split'] = True
PREFS.defaults['optimize_crossink_sidecars'] = True
PREFS.defaults['optimize_chars_per_ref_page'] = 1500
PREFS.defaults['device_target'] = 'auto'  # 'auto' | any DEVICE_PROFILES key
PREFS.defaults['_contrast_factor_1_2_migration'] = False
PREFS.defaults['_pref_key_migration'] = False
PREFS.defaults['_optimize_default_migration'] = False

if not PREFS['_pref_key_migration']:
    for _key in list(PREFS.defaults):
        if _key.startswith('_'):
            continue
        try:
            PREFS[_key] = _OLD_PREFS[_key]
        except Exception:
            pass
    PREFS['_pref_key_migration'] = True
del _OLD_PREFS

# One-time migration: v0.1.0 shipped Inky's backend default (1.5); Inky's
# frontend/UI default is 1.2. Align existing installs once.
if not PREFS['_contrast_factor_1_2_migration']:
    PREFS['optimize_contrast_factor'] = 1.2
    PREFS['_contrast_factor_1_2_migration'] = True

# One-time migration: optimization is now on by default (existing installs
# have a stored False that would otherwise shadow the new default).
if not PREFS['_optimize_default_migration']:
    PREFS['optimize'] = True
    PREFS['_optimize_default_migration'] = True


class CrossInkConfigWidget(QWidget):
    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        # Tabbed layout: Connection / Upload / Optimizer / Log. Widget
        # attribute names and PREFS keys are unchanged by the regrouping.
        self.tabs = QTabWidget(self)
        layout.addWidget(self.tabs)
        self.host = QLineEdit(self)
        self.port = QSpinBox(self)
        self.port.setRange(1, 65535)
        self.path = QLineEdit(self)
        self.upload_template = QLineEdit(self)
        self.chunk_size = QSpinBox(self)
        self.chunk_size.setRange(512, 65536)
        self.upload_retries = QSpinBox(self)
        self.upload_retries.setRange(0, 10)
        self.retry_delay = QSpinBox(self)
        self.retry_delay.setRange(0, 60)
        self.retry_delay.setSuffix(' s')
        self.book_cooldown = QSpinBox(self)
        self.book_cooldown.setRange(0, 60)
        self.book_cooldown.setSuffix(' s')
        self.socket_timeout = QSpinBox(self)
        self.socket_timeout.setRange(5, 300)
        self.socket_timeout.setSuffix(' s')
        self.debug = QCheckBox('Enable debug logging', self)
        self.fetch_metadata = QCheckBox('Fetch metadata for side-loaded books (downloads each once on connect)', self)
        self.send_to_root = QCheckBox('Send to root (ignore any template)', self)
        self.overwrite_existing = QCheckBox('Overwrite file if it already exists on the device', self)

        # Optimizer controls (mirrors Inky's OptimizerSettingsModal).
        self.optimize = QCheckBox('Optimize EPUBs before transfer', self)
        self.optimize_show_log = QCheckBox(
            'Show optimizer log window during transfer', self)
        self.optimize_use_original_filename = QCheckBox(
            'Use Original Filename', self)
        self.optimize_filename_render_first = QLineEdit(self)
        self.optimize_filename_render_second = QLineEdit(self)
        self.optimize_filename_swap = QPushButton('Swap', self)
        self.optimize_filename_swap.clicked.connect(self._swap_filename_render)
        self.optimize_grayscale = QCheckBox('Convert images to grayscale', self)
        self.optimize_preserve_cover_color = QCheckBox(
            'Keep cover image in color', self)
        self.optimize_contrast_boost = QCheckBox('Boost image contrast', self)
        self.optimize_eink_quantize = QCheckBox(
            'Use 4-level e-ink grayscale', self)
        self.optimize_light_novel = QCheckBox(
            'Rotate and split landscape images', self)
        self.optimize_remove_fonts = QCheckBox('Remove Embedded Fonts', self)
        self.optimize_split = QCheckBox('Split long EPUB sections', self)
        self.optimize_crossink_sidecars = QCheckBox(
            'Embed CrossInk sidecars (stable pages + image caches)', self)

        self.optimize_quality = QSpinBox(self)
        self.optimize_quality.setRange(1, 100)
        self.optimize_quality_slider = QSlider(Qt.Orientation.Horizontal, self)
        self.optimize_quality_slider.setRange(1, 100)
        self.optimize_quality_slider.valueChanged.connect(
            self.optimize_quality.setValue)
        self.optimize_quality.valueChanged.connect(
            self.optimize_quality_slider.setValue)
        quality_row = QWidget(self)
        quality_layout = QHBoxLayout(quality_row)
        quality_layout.setContentsMargins(0, 0, 0, 0)
        quality_layout.addWidget(self.optimize_quality_slider, 1)
        quality_layout.addWidget(self.optimize_quality)
        self.optimize_quality_row = quality_row

        self.optimize_contrast_factor = QDoubleSpinBox(self)
        self.optimize_contrast_factor.setRange(0.5, 3.0)
        self.optimize_contrast_factor.setSingleStep(0.1)
        self.optimize_contrast_factor.setDecimals(1)
        self.optimize_contrast_slider = QSlider(Qt.Orientation.Horizontal, self)
        self.optimize_contrast_slider.setRange(5, 30)  # value = factor x10
        self.optimize_contrast_slider.valueChanged.connect(
            lambda v: self.optimize_contrast_factor.setValue(v / 10.0))
        self.optimize_contrast_factor.valueChanged.connect(
            lambda v: self.optimize_contrast_slider.setValue(int(round(v * 10))))
        contrast_row = QWidget(self)
        contrast_layout = QHBoxLayout(contrast_row)
        contrast_layout.setContentsMargins(0, 0, 0, 0)
        contrast_layout.addWidget(self.optimize_contrast_slider, 1)
        contrast_layout.addWidget(self.optimize_contrast_factor)
        self.optimize_contrast_row = contrast_row

        self.optimize_chars_per_ref_page = QSpinBox(self)
        self.optimize_chars_per_ref_page.setRange(1, 10000)

        self.device_target = QComboBox(self)
        self.device_target.addItem('Auto-detect', 'auto')
        from .optimizer import DEVICE_PROFILES, DEVICE_PROFILE_ORDER
        for key in DEVICE_PROFILE_ORDER:
            profile = DEVICE_PROFILES[key]
            self.device_target.addItem(
                '%s (%dx%d)' % (profile['label'], profile['width'],
                                 profile['height']), key)

        filename_row = QWidget(self)
        filename_layout = QHBoxLayout(filename_row)
        filename_layout.setContentsMargins(0, 0, 0, 0)
        filename_layout.addWidget(self.optimize_filename_render_first, 1)
        filename_layout.addWidget(self.optimize_filename_swap)
        filename_layout.addWidget(self.optimize_filename_render_second, 1)
        self.optimize_filename_row = filename_row

        self.optimize_reset = QPushButton('Reset Defaults', self)
        self.optimize_reset.clicked.connect(self._reset_optimizer_defaults)

        self.host.setText(PREFS['host'])
        self.port.setValue(PREFS['port'])
        self.path.setText(PREFS['path'])
        self.upload_template.setText(PREFS['upload_template'])
        self.upload_template.setPlaceholderText("Leave blank to use Calibre's send-to-device template")
        self.chunk_size.setValue(PREFS['chunk_size'])
        self.upload_retries.setValue(PREFS['upload_retries'])
        self.retry_delay.setValue(PREFS['retry_delay'])
        self.book_cooldown.setValue(PREFS['book_cooldown'])
        self.socket_timeout.setValue(PREFS['socket_timeout'])
        self.debug.setChecked(PREFS['debug'])
        self.fetch_metadata.setChecked(PREFS['fetch_metadata'])
        self.send_to_root.setChecked(PREFS['send_to_root'])
        self.overwrite_existing.setChecked(PREFS['overwrite_existing'])
        self.optimize.setChecked(PREFS['optimize'])
        self.optimize_show_log.setChecked(PREFS['optimize_show_log'])
        self.optimize_use_original_filename.setChecked(
            PREFS['optimize_use_original_filename'])
        self.optimize_filename_render_first.setText(
            PREFS['optimize_filename_render_first'])
        self.optimize_filename_render_second.setText(
            PREFS['optimize_filename_render_second'])
        self.optimize_grayscale.setChecked(PREFS['optimize_grayscale'])
        self.optimize_contrast_boost.setChecked(PREFS['optimize_contrast_boost'])
        self.optimize_contrast_factor.setValue(PREFS['optimize_contrast_factor'])
        self.optimize_eink_quantize.setChecked(PREFS['optimize_eink_quantize'])
        self.optimize_preserve_cover_color.setChecked(PREFS['optimize_preserve_cover_color'])
        self.optimize_light_novel.setChecked(PREFS['optimize_light_novel'])
        self.optimize_remove_fonts.setChecked(PREFS['optimize_remove_fonts'])
        self.optimize_split.setChecked(PREFS['optimize_split'])
        self.optimize_crossink_sidecars.setChecked(
            PREFS['optimize_crossink_sidecars'])
        self.optimize_quality.setValue(PREFS['optimize_quality'])
        self.optimize_chars_per_ref_page.setValue(PREFS['optimize_chars_per_ref_page'])
        idx = self.device_target.findData(PREFS['device_target'])
        self.device_target.setCurrentIndex(idx if idx >= 0 else 0)

        def form_tab():
            page = QWidget(self.tabs)
            page_layout = QVBoxLayout(page)
            form = QFormLayout()
            form.setFieldGrowthPolicy(
                QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)
            page_layout.addLayout(form)
            page_layout.addStretch(1)
            return page, form

        def note(text):
            label = QLabel(text)
            label.setWordWrap(True)
            label.setStyleSheet('color: gray; font-style: italic;')
            return label

        # --- Connection tab ---
        connection_tab, connection_form = form_tab()
        connection_form.addRow('Host', self.host)
        connection_form.addRow('Port', self.port)
        connection_form.addRow('', note(
            'Host/port are fallback values, used only when the device is '
            'not auto-discoverable by UDP broadcast.'))
        connection_form.addRow('Chunk size', self.chunk_size)
        self.tabs.addTab(connection_tab, 'Connection')

        # --- Upload tab ---
        upload_tab, upload_form = form_tab()
        upload_form.addRow('Upload path', self.path)
        upload_form.addRow('Upload template', self.upload_template)
        upload_form.addRow('', self.send_to_root)
        upload_form.addRow('', self.fetch_metadata)
        upload_form.addRow('', self.overwrite_existing)

        reliability = QGroupBox('Upload reliability', upload_tab)
        reliability_form = QFormLayout(reliability)
        reliability_form.setFieldGrowthPolicy(
            QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)
        reliability_form.addRow('', note(
            'Retries resend the current book from the beginning after '
            'transient WebSocket failures.'))
        reliability_form.addRow('Upload retries', self.upload_retries)
        reliability_form.addRow('Retry delay', self.retry_delay)
        reliability_form.addRow('Delay between books', self.book_cooldown)
        reliability_form.addRow('Socket timeout', self.socket_timeout)
        upload_form.addRow('', reliability)
        self.tabs.addTab(upload_tab, 'Upload')

        # --- Optimizer tab (opens here; mirrors Inky's settings modal) ---
        optimizer_tab, optimizer_form = form_tab()
        optimizer_form.addRow('', note(
            "Applies Inky's CrossInk optimizer before transfer "
            '(settings/defaults match Inky).'))
        optimizer_form.addRow('', self.optimize)
        optimizer_form.addRow('', self.optimize_show_log)
        optimizer_form.addRow('Optimize for', self.device_target)
        optimizer_form.addRow('', self.optimize_use_original_filename)
        optimizer_form.addRow('Filename render', self.optimize_filename_row)
        optimizer_form.addRow('JPEG quality', self.optimize_quality_row)
        optimizer_form.addRow('Contrast multiplier', self.optimize_contrast_row)
        optimizer_form.addRow('', self.optimize_grayscale)
        optimizer_form.addRow('', self.optimize_preserve_cover_color)
        optimizer_form.addRow('', self.optimize_contrast_boost)
        optimizer_form.addRow('', self.optimize_eink_quantize)
        optimizer_form.addRow('', self.optimize_light_novel)
        optimizer_form.addRow('', self.optimize_remove_fonts)
        optimizer_form.addRow('', self.optimize_split)
        optimizer_form.addRow('', self.optimize_crossink_sidecars)
        optimizer_form.addRow('Stable Page Numbers: Characters per page',
                              self.optimize_chars_per_ref_page)
        optimizer_form.addRow('', self.optimize_reset)
        self.tabs.addTab(optimizer_tab, 'Optimizer')

        self.optimize.toggled.connect(self._sync_optimizer_enabled)
        self.optimize_grayscale.toggled.connect(
            lambda _checked=False: self._sync_optimizer_enabled(self.optimize.isChecked()))
        self.optimize_contrast_boost.toggled.connect(
            lambda _checked=False: self._sync_optimizer_enabled(self.optimize.isChecked()))
        self.optimize_use_original_filename.toggled.connect(
            lambda _checked=False: self._sync_optimizer_enabled(self.optimize.isChecked()))
        self._sync_optimizer_enabled(self.optimize.isChecked())

        # --- Log tab ---
        log_tab = QWidget(self.tabs)
        log_page_layout = QVBoxLayout(log_tab)
        log_page_layout.addWidget(self.debug)
        self.log_view = QPlainTextEdit(log_tab)
        self.log_view.setReadOnly(True)
        self.log_view.setMinimumHeight(140)
        self.log_view.setPlaceholderText(
            'Discovery log will appear here when debug is enabled.')
        log_page_layout.addWidget(self.log_view, 1)
        refresh_btn = QPushButton('Refresh Log', log_tab)
        refresh_btn.clicked.connect(self._refresh_logs)
        log_button_row = QHBoxLayout()
        log_button_row.addWidget(refresh_btn)
        log_button_row.addStretch(1)
        log_page_layout.addLayout(log_button_row)
        self._refresh_logs()
        self.tabs.addTab(log_tab, 'Log')

        # Optimizer is the most-used tab: put it first and open on it.
        self.tabs.insertTab(0, optimizer_tab, 'Optimizer')
        self.tabs.currentChanged.connect(self._on_tab_changed)
        self.tabs.setCurrentIndex(0)  # Optimizer

    def save(self):
        PREFS['host'] = self.host.text().strip() or PREFS.defaults['host']
        PREFS['port'] = int(self.port.value())
        PREFS['path'] = self.path.text().strip() or PREFS.defaults['path']
        PREFS['upload_template'] = self.upload_template.text().strip()
        PREFS['chunk_size'] = int(self.chunk_size.value())
        PREFS['upload_retries'] = int(self.upload_retries.value())
        PREFS['retry_delay'] = int(self.retry_delay.value())
        PREFS['book_cooldown'] = int(self.book_cooldown.value())
        PREFS['socket_timeout'] = int(self.socket_timeout.value())
        PREFS['debug'] = bool(self.debug.isChecked())
        PREFS['fetch_metadata'] = bool(self.fetch_metadata.isChecked())
        PREFS['send_to_root'] = bool(self.send_to_root.isChecked())
        PREFS['overwrite_existing'] = bool(self.overwrite_existing.isChecked())
        PREFS['optimize'] = bool(self.optimize.isChecked())
        PREFS['optimize_show_log'] = bool(self.optimize_show_log.isChecked())
        PREFS['optimize_use_original_filename'] = bool(
            self.optimize_use_original_filename.isChecked())
        PREFS['optimize_filename_render_first'] = (
            self.optimize_filename_render_first.text().strip()
            or PREFS.defaults['optimize_filename_render_first'])
        PREFS['optimize_filename_render_second'] = (
            self.optimize_filename_render_second.text().strip()
            or PREFS.defaults['optimize_filename_render_second'])
        PREFS['optimize_grayscale'] = bool(self.optimize_grayscale.isChecked())
        PREFS['optimize_contrast_boost'] = bool(self.optimize_contrast_boost.isChecked())
        PREFS['optimize_contrast_factor'] = float(self.optimize_contrast_factor.value())
        PREFS['optimize_eink_quantize'] = bool(self.optimize_eink_quantize.isChecked())
        PREFS['optimize_preserve_cover_color'] = bool(self.optimize_preserve_cover_color.isChecked())
        PREFS['optimize_light_novel'] = bool(self.optimize_light_novel.isChecked())
        PREFS['optimize_remove_fonts'] = bool(self.optimize_remove_fonts.isChecked())
        # optimize_remove_css / optimize_text_cleanup have no Inky UI;
        # their stored prefs (default on) are left untouched here.
        PREFS['optimize_split'] = bool(self.optimize_split.isChecked())
        PREFS['optimize_crossink_sidecars'] = bool(
            self.optimize_crossink_sidecars.isChecked())
        PREFS['optimize_quality'] = int(self.optimize_quality.value())
        PREFS['optimize_chars_per_ref_page'] = int(self.optimize_chars_per_ref_page.value())
        PREFS['device_target'] = self.device_target.currentData()

    def _swap_filename_render(self):
        first = self.optimize_filename_render_first.text()
        self.optimize_filename_render_first.setText(
            self.optimize_filename_render_second.text())
        self.optimize_filename_render_second.setText(first)

    def _reset_optimizer_defaults(self):
        # Inky frontend defaultOptimizerSettings (appConstants.ts).
        self.optimize_use_original_filename.setChecked(True)
        self.optimize_filename_render_first.setText('Book Title')
        self.optimize_filename_render_second.setText('Author')
        self.optimize_quality.setValue(70)
        self.optimize_grayscale.setChecked(True)
        self.optimize_preserve_cover_color.setChecked(False)
        self.optimize_contrast_boost.setChecked(True)
        self.optimize_contrast_factor.setValue(1.2)
        self.optimize_eink_quantize.setChecked(True)
        self.optimize_light_novel.setChecked(False)
        self.optimize_remove_fonts.setChecked(True)
        self.optimize_split.setChecked(True)
        self.optimize_crossink_sidecars.setChecked(True)
        self.optimize_chars_per_ref_page.setValue(1500)
        self._sync_optimizer_enabled(self.optimize.isChecked())

    def _sync_optimizer_enabled(self, enabled):
        for w in (self.optimize_show_log,
                  self.optimize_use_original_filename,
                  self.optimize_grayscale, self.optimize_contrast_boost,
                  self.optimize_contrast_factor, self.optimize_contrast_slider,
                  self.optimize_eink_quantize,
                  self.optimize_preserve_cover_color, self.optimize_light_novel,
                  self.optimize_remove_fonts,
                  self.optimize_split, self.optimize_crossink_sidecars,
                  self.optimize_quality, self.optimize_quality_slider,
                  self.optimize_chars_per_ref_page,
                  self.optimize_reset,
                  self.device_target):
            w.setEnabled(enabled)
        render_enabled = enabled and not self.optimize_use_original_filename.isChecked()
        self.optimize_filename_render_first.setEnabled(render_enabled)
        self.optimize_filename_render_second.setEnabled(render_enabled)
        self.optimize_filename_swap.setEnabled(render_enabled)
        self.optimize_eink_quantize.setEnabled(
            enabled and self.optimize_grayscale.isChecked())
        contrast_enabled = enabled and self.optimize_contrast_boost.isChecked()
        self.optimize_contrast_factor.setEnabled(contrast_enabled)
        self.optimize_contrast_slider.setEnabled(contrast_enabled)

    def _on_tab_changed(self, index):
        if self.tabs.tabText(index) == 'Log':
            self._refresh_logs()

    def _refresh_logs(self):
        self.log_view.setPlainText(get_log_text())

    def validate(self):
        return True


class CrossInkConfigDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle('CrossInk Calibre')
        self.resize(680, 620)
        self.widget = CrossInkConfigWidget()
        layout = QVBoxLayout(self)
        layout.addWidget(self.widget)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok |
                                   QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
