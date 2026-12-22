"""The `feature-flow` command of the renamed distribution: say so and stop."""

import sys


def main():
    sys.stderr.write("feature-flow was renamed to Skywrights: pip install skywrights, then run `skywrights` "
                     "(`skywrights install --user` replaces an existing install)\n")
    return 2


if __name__ == "__main__":
    sys.exit(main())
