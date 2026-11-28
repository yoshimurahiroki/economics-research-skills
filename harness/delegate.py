#!/usr/bin/env python3
"""Manage delegation series, briefs, execution, integration and status.

`run` takes PKG or PKG:TASK_TYPE, sets effort and a time cap by task type
and supports --dry-run; see delegate_run.py.
"""

import argparse
import csv
import importlib
from pathlib import Path
import sys

sys.dont_write_bytecode = True
if __package__:
    from . import delegate_ticket as ticket
else:
    import delegate_ticket as ticket


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    command = argv[0] if argv else None
    if command in ('run', 'wait', 'gate'):
        module = 'delegate_gate' if command == 'gate' else 'delegate_run'
        # Each handler owns its command parser; keep the subcommand for run/wait.
        if command in ('run', 'gate') and len(argv) > 1 and not argv[1].startswith('-'):
            try:
                ticket.load_packages(argv[1])
            except (OSError, ValueError, csv.Error) as error:
                print(error, file=sys.stderr)
                return 1
        handler = importlib.import_module(f'{__package__}.{module}' if __package__ else module)
        return handler.main(argv if command != 'gate' else argv[1:])
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    child = sub.add_parser('new')
    child.add_argument('directory', type=Path)
    child = sub.add_parser('brief')
    child.add_argument('directory_or_package')
    child.add_argument('package', nargs='?')
    child.add_argument('--repo', type=Path)
    child = sub.add_parser('status')
    child.add_argument('directory', nargs='?', type=Path, default=Path.cwd())
    for name in ('run', 'wait', 'gate'):
        sub.add_parser(name)
    args = parser.parse_args(argv)
    try:
        if args.command == 'new':
            print(ticket.new_series(args.directory))
        elif args.command == 'brief':
            directory, package = (Path(args.directory_or_package), args.package) if args.package else (
                Path.cwd(), args.directory_or_package)
            return ticket.brief(directory, package, args.repo)
        elif args.command == 'status':
            ticket.status(args.directory)
    except (OSError, ValueError, KeyError, csv.Error) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
