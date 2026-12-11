'Command line entry point for timerforge.'

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .core import SpecError, parse_spec, record_manifest, write_units


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog='timerforge',
        description='Render systemd service and timer units from an INI job spec.',
    )
    parser.add_argument('spec', type=Path, help='path to the INI job spec')
    parser.add_argument(
        '--out',
        type=Path,
        default=Path('units'),
        help='directory that receives the units (default: units)',
    )
    parser.add_argument('--manifest', type=Path, default=None, help='optional sqlite file recording rendered units')
    parser.add_argument('--dry-run', action='store_true', help='print unit paths without writing files')
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        spec = parse_spec(args.spec.read_text(encoding='utf-8'))
    except OSError as exc:
        print(f'timerforge: cannot read spec: {exc}', file=sys.stderr)
        return 2
    except SpecError as exc:
        print(f'timerforge: invalid spec: {exc}', file=sys.stderr)
        return 2

    for path in write_units(spec, args.out, dry_run=args.dry_run):
        print(path)
    if args.manifest is not None and not args.dry_run:
        record_manifest(args.manifest, spec)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
