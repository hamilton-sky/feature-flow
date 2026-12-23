# Set up GitHub

`skywrights init` writes the job. These steps are yours, because an agent shouldn't be able to do them.

## 1. The reviewer's key

1. In the repo, open **Settings, Environments** and make one called `skywrights`.
2. Under **Deployment branches and tags**, allow only the main branch. A pull request can't use the key then.
3. Add one secret:
   - `CLAUDE_CODE_OAUTH_TOKEN` to use your Claude subscription. `claude setup-token` makes one.
   - or `ANTHROPIC_API_KEY` for a Claude API key.
   - or `CODEX_API_KEY`, with `Reviewer: codex` in `skywrights/commands.md`. Then run `skywrights init` again.

Without a key everything else works, and the review says "needs you". One review may cost up to 5 dollars with a Claude API
key. Then it stops.

## 2. The two test comparisons

In the job that runs your tests, get the whole history and add a last step:

```yaml
      - uses: actions/checkout@v7
        with:
          fetch-depth: 0
      # your own steps: install, test
      - run: pipx run skywrights==1.0.0 check --tests
        if: github.event_name == 'pull_request'
```

Your test workflow has to run on every pull request, without a `paths` filter. The deciding job starts when it ends.

## 3. An account for the agent

Give the agent its own GitHub account, or its own token, that can push branches but **can't change workflows and isn't an
admin**. With your login:

- GitHub can't tell your yes from the agent's.
- An agent that may change workflow files can write a workflow that sets the status `skywrights` itself.

## 4. When the answers are right: let it block

1. In `skywrights/commands.md`, set `Mode: block`.
2. Under **Settings, Rules**, make a rule for the main branch. Require a pull request, require the status `skywrights` from
   **GitHub Actions**, and require branches to be up to date.
3. Don't give yourself a bypass, or use it knowingly.

In a private repo, required checks need GitHub Pro or higher. Without it, the status and the comment still show up.
