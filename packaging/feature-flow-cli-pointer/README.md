# feature-flow-cli has been renamed to Skywrights

Feature Flow is now **Skywrights**. This release only points to the new package, which it depends on.

```bash
pip install skywrights
```

The command is `skywrights`, the Claude Code skill is `/skywrights` and the state folder is `.skywrights/`. To move over, run `skywrights install --user`, delete `~/.feature-flow` and a repo's `.feature-flow/` by hand, and start a paused run again from its plan. See https://github.com/hamilton-sky/skywrights.
