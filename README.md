# timerforge-cli

Render a systemd `.service` and `.timer` pair from one small INI file, so a
cron job can move to systemd without hand-writing unit files.

## Quick start

```
python -m timerforge job.ini --out units/
```

The spec:

```ini
[job]
name = nightly-backup
description = Nightly database backup
command = /usr/local/bin/backup.sh --full
on_calendar = *-*-* 02:30:00
working_directory = /srv/backup
persistent = true
randomized_delay = 5m
```

Output:

```
units/nightly-backup.service
units/nightly-backup.timer
```

## Flags

| Flag | Default | Meaning |
| --- | --- | --- |
| `spec` | required | INI file describing the job |
| `--out` | `units` | directory receiving the rendered units |
| `--manifest` | none | sqlite file that records each render |
| `--dry-run` | off | print target paths without touching disk |

Spec keys: `name`, `command` (required), `on_calendar` (required),
`description`, `user`, `working_directory`, `persistent`,
`randomized_delay`.

## Sample output

```
$ python -m timerforge job.ini --out units/
units/nightly-backup.service
units/nightly-backup.timer
```

## Exit codes

| Code | Meaning |
| --- | --- |
| 0 | units written, or paths printed in dry-run mode |
| 2 | spec missing, unreadable, or invalid |

## Installing the timer

```
sudo cp units/*.service units/*.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now nightly-backup.timer
```

The manifest is optional; pass `--manifest units.db` to keep a sqlite record of
every rendered unit and the timestamp of the last render.

## Tests

```
python -m unittest discover -s tests
```
