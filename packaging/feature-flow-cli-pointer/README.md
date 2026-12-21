# feature-flow-cli has been renamed to Skywrights

Feature Flow is now **Skywrights**. This release only points to the new package, which it depends on.

```bash
pip install skywrights
```

The command is `skywrights`, the Claude Code skill is `/skywrights` and the state folder is `.skywrights/`. To move an existing install and paused runs over, run `skywrights migrate --dry-run` and then `skywrights migrate`. See https://github.com/hamilton-sky/skywrights.
