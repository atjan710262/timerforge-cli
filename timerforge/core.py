'Render a systemd service and timer pair from a small INI spec.'

from __future__ import annotations

import configparser
import re
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

NAME_RE = re.compile(r'^[a-z0-9][a-z0-9_.-]{0,63}$')
TRUE_WORDS = {'1', 'true', 'yes', 'on'}
FALSE_WORDS = {'0', 'false', 'no', 'off'}
MANIFEST_SCHEMA = '''
CREATE TABLE IF NOT EXISTS renders (
    unit TEXT PRIMARY KEY,
    on_calendar TEXT NOT NULL,
    command TEXT NOT NULL,
    rendered_at TEXT NOT NULL
)
'''


class SpecError(ValueError):
    'Raised when a job spec is malformed or incomplete.'


@dataclass(frozen=True)
class JobSpec:
    'Validated description of one scheduled job.'

    name: str
    command: str
    on_calendar: str
    description: str = ''
    user: str = ''
    working_directory: str = ''
    persistent: bool = True
    randomized_delay: str = ''

    @property
    def service_name(self) -> str:
        return f'{self.name}.service'

    @property
    def timer_name(self) -> str:
        return f'{self.name}.timer'


def _parse_bool(raw: str, default: bool) -> bool:
    text = raw.strip().lower()
    if not text:
        return default
    if text in TRUE_WORDS:
        return True
    if text in FALSE_WORDS:
        return False
    raise SpecError(f'expected a boolean, got {raw!r}')


def _single_line(value: str, field: str) -> str:
    text = value.strip()
    if '\n' in text:
        raise SpecError(f'{field} must fit on one line')
    return text


def parse_spec(text: str) -> JobSpec:
    'Parse INI text into a JobSpec, raising SpecError on bad input.'
    parser = configparser.ConfigParser(interpolation=None)
    try:
        parser.read_string(text)
    except configparser.Error as exc:
        raise SpecError(str(exc)) from exc
    if not parser.has_section('job'):
        raise SpecError('spec needs a [job] section')
    section = parser['job']

    command = _single_line(section.get('command', ''), 'command')
    on_calendar = _single_line(section.get('on_calendar', ''), 'on_calendar')
    if not command:
        raise SpecError('command is required')
    if not on_calendar:
        raise SpecError('on_calendar is required')

    name = _single_line(section.get('name', ''), 'name') or 'timerforge-job'
    name = name.lower().replace(' ', '-')
    if not NAME_RE.match(name):
        raise SpecError(f'invalid unit name: {name!r}')

    return JobSpec(
        name=name,
        command=command,
        on_calendar=on_calendar,
        description=_single_line(section.get('description', ''), 'description'),
        user=_single_line(section.get('user', ''), 'user'),
        working_directory=_single_line(section.get('working_directory', ''), 'working_directory'),
        persistent=_parse_bool(section.get('persistent', ''), True),
        randomized_delay=_single_line(section.get('randomized_delay', ''), 'randomized_delay'),
    )


def render_service(spec: JobSpec) -> str:
    'Return the text of the .service unit for a job spec.'
    lines = [
        '[Unit]',
        f'Description={spec.description or spec.name}',
        '',
        '[Service]',
        'Type=oneshot',
        f'ExecStart={spec.command}',
    ]
    if spec.user:
        lines.append(f'User={spec.user}')
    if spec.working_directory:
        lines.append(f'WorkingDirectory={spec.working_directory}')
    lines += ['', '[Install]', 'WantedBy=multi-user.target', '']
    return '\n'.join(lines)


def render_timer(spec: JobSpec) -> str:
    'Return the text of the .timer unit for a job spec.'
    lines = [
        '[Unit]',
        f'Description=Timer for {spec.name}',
        '',
        '[Timer]',
        f'OnCalendar={spec.on_calendar}',
        f'Unit={spec.service_name}',
    ]
    if spec.persistent:
        lines.append('Persistent=true')
    if spec.randomized_delay:
        lines.append(f'RandomizedDelaySec={spec.randomized_delay}')
    lines += ['', '[Install]', 'WantedBy=timers.target', '']
    return '\n'.join(lines)


def write_units(spec: JobSpec, out_dir, dry_run: bool = False) -> list[Path]:
    'Write both units into out_dir and return their paths.'
    target = Path(out_dir)
    bodies = {
        spec.service_name: render_service(spec),
        spec.timer_name: render_timer(spec),
    }
    if dry_run:
        return [target / name for name in bodies]
    target.mkdir(parents=True, exist_ok=True)
    written = []
    for name, body in bodies.items():
        path = target / name
        path.write_text(body, encoding='utf-8')
        written.append(path)
    return written


def record_manifest(db_path, spec: JobSpec, when=None) -> str:
    'Upsert one row per rendered unit and return the timestamp used.'
    stamp = (when or datetime.now(timezone.utc)).replace(microsecond=0).isoformat()
    path = Path(db_path)
    if path.parent != Path(''):
        path.parent.mkdir(parents=True, exist_ok=True)
    rows = [
        (spec.service_name, spec.on_calendar, spec.command, stamp),
        (spec.timer_name, spec.on_calendar, spec.command, stamp),
    ]
    with sqlite3.connect(path) as conn:
        conn.execute(MANIFEST_SCHEMA)
        conn.executemany(
            'INSERT INTO renders (unit, on_calendar, command, rendered_at) VALUES (?, ?, ?, ?) '
            'ON CONFLICT(unit) DO UPDATE SET on_calendar = excluded.on_calendar, '
            'command = excluded.command, rendered_at = excluded.rendered_at',
            rows,
        )
    return stamp
