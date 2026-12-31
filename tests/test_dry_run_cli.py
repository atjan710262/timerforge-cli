import tempfile
import unittest
from pathlib import Path

from timerforge.cli import main

SPEC = '[job]\nname = hourly-sync\ncommand = /usr/bin/true\non_calendar = hourly\n'


class DryRunCliTest(unittest.TestCase):
    def test_dry_run_leaves_out_dir_absent(self):
        with tempfile.TemporaryDirectory() as tmp:
            spec_path = Path(tmp) / 'job.ini'
            spec_path.write_text(SPEC, encoding='utf-8')
            out = Path(tmp) / 'units'
            self.assertEqual(main([str(spec_path), '--out', str(out), '--dry-run']), 0)
            self.assertFalse(out.exists())
