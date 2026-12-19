"""Run the plugin test suite under Calibre's bundled Python:

    calibre-debug tests/run_tests.py

(The vendored Inky pipeline needs Calibre's Pillow/lxml; system Python
usually lacks them.)
"""

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for path in (ROOT, os.path.join(ROOT, 'crossink_calibre_plugin', 'epubkit_pipeline')):
    if path not in sys.path:
        sys.path.insert(0, path)
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

loader = unittest.TestLoader()
suite = loader.discover(HERE, pattern='test_*.py', top_level_dir=HERE)
result = unittest.TextTestRunner(verbosity=2).run(suite)
sys.exit(0 if result.wasSuccessful() else 1)
