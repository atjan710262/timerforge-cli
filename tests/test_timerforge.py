import tempfile
import unittest
from pathlib import Path

from timerforge.cli import main
from timerforge.core import SpecError, parse_spec, render_service, render_timer, write_units

SPEC = '''[job]
name = nightly-backup
description = Nightly database backup
command = /usr/local/bin/backup.sh --full
on_calendar = *-*-* 02:30:00
working_directory = /srv/backup
persistent = true
randomized_delay = 5m
'''


class ParseSpecTest(unittest.TestCase):
    def test_reads_all_fields(self):
        spec = parse_spec(SPEC)
        self.assertEqual(spec.name, 'nightly-backup')
        self.assertEqual(spec.on_calendar, '*-*-* 02:30:00')
        self.assertTrue(spec.persistent)
        self.assertEqual(spec.randomized_delay, '5m')

    def test_requires_job_section(self):
        with self.assertRaises(SpecError):
            parse_spec('[other]\ncommand = true\n')

    def test_requires_command(self):
        with self.assertRaises(SpecError):
            parse_spec('[job]\non_calendar = daily\n')

    def test_rejects_bad_boolean(self):
        with self.assertRaises(SpecError):
            parse_spec(SPEC.replace('persistent = true', 'persistent = maybe'))

    def test_normalises_name(self):
        spec = parse_spec(SPEC.replace('nightly-backup', 'Nightly Backup'))
        self.assertEqual(spec.name, 'nightly-backup')


class RenderTest(unittest.TestCase):
    def setUp(self):
        self.spec = parse_spec(SPEC)

    def test_service_contains_exec_start(self):
        body = render_service(self.spec)
        self.assertIn('ExecStart=/usr/local/bin/backup.sh --full', body)
        self.assertIn('WorkingDirectory=/srv/backup', body)

    def test_timer_points_at_service(self):
        body = render_timer(self.spec)
        self.assertIn('OnCalendar=*-*-* 02:30:00', body)
        self.assertIn('Unit=nightly-backup.service', body)
        self.assertIn('Persistent=true', body)

    def test_timer_skips_optional_delay(self):
        spec = parse_spec(SPEC.replace('randomized_delay = 5m', ''))
        self.assertNotIn('RandomizedDelaySec', render_timer(spec))


class WriteUnitsTest(unittest.TestCase):
    def test_writes_both_units(self):
        spec = parse_spec(SPEC)
        with tempfile.TemporaryDirectory() as tmp:
            paths = write_units(spec, tmp)
            names = sorted(path.name for path in paths)
            self.assertEqual(names, ['nightly-backup.service', 'nightly-backup.timer'])
            self.assertTrue(all(path.exists() for path in paths))

    def test_dry_run_writes_nothing(self):
        spec = parse_spec(SPEC)
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / 'units'
            paths = write_units(spec, target, dry_run=True)
            self.assertEqual(len(paths), 2)
            self.assertFalse(target.exists())


class CliTest(unittest.TestCase):
    def test_renders_into_out_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            spec_path = Path(tmp) / 'job.ini'
            spec_path.write_text(SPEC, encoding='utf-8')
            out = Path(tmp) / 'units'
            self.assertEqual(main([str(spec_path), '--out', str(out)]), 0)
            self.assertTrue((out / 'nightly-backup.timer').exists())

    def test_missing_spec_exits_two(self):
        self.assertEqual(main(['/nonexistent/job.ini']), 2)

    def test_invalid_spec_exits_two(self):
        with tempfile.TemporaryDirectory() as tmp:
            spec_path = Path(tmp) / 'job.ini'
            spec_path.write_text('[job]\ncommand = true\n', encoding='utf-8')
            self.assertEqual(main([str(spec_path)]), 2)
