# Commands and rules of this repo

Agents read this before they plan or build. `skywrights check` reads the lines that start with a name and a colon.

Test: {test}
Test workflow: {workflow}
Test file: <one test file, such as npx vitest run {file}>
Protected: <folders and files that need your yes, such as migrations/, src/auth/>
Reviewer: claude
Mode: report

- **Test** runs all tests from the top of the repo.
- **Test file** runs one test file. `{file}` stands for its name. Optional.
- **Test workflow** is the file in `.github/workflows/` that runs them on every pull request.
- **Protected** files change only when an approved plan names them.
- **Reviewer** is `claude` or `codex`, and a model after it if you like.
- **Mode** is `report`, which blocks nothing, or `block`.
