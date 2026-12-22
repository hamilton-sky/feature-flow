"""Test-only entry for the internal run loop: `drive_entry.py <feature> [--launcher NAME] [--depth TEXT]...
[--exit-codes] [--start | --from-state]`. The product has no such command; `skywrights run` is the only caller."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from skywrights.commands import run_loop  # noqa: E402


def parse(argv):
    feature, name, depths, flags, args = None, None, [], set(), list(argv)
    while args:
        arg = args.pop(0)
        if arg == "--launcher":
            name = args.pop(0)
        elif arg == "--depth":
            depths.append(args.pop(0))
        elif arg in ("--exit-codes", "--start", "--from-state"):
            flags.add(arg)
        else:
            feature = arg
    return feature, name, dict(depths=depths, exit_codes="--exit-codes" in flags, start="--start" in flags,
                              from_state="--from-state" in flags)


if __name__ == "__main__":
    feature, name, options = parse(sys.argv[1:])
    sys.exit(run_loop.main(feature, name, **options))
