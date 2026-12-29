# kdeps registry

The list of packages that `kdeps install <name>` knows. Each file in [`formulas/`](formulas) is one package: a small YAML file that says where to download it and how to check the download.

You do not need to clone this repository to use it. [kdeps](https://github.com/kdeps/kdeps) reads it for you, and [kdeps.io](https://kdeps.io) shows the same list in a browser.

## Install a package

```bash
kdeps search chat                 # find a package by a word
kdeps install chatgpt-clone       # install it by name
kdeps exec chatgpt-clone --dev    # run it, then open http://localhost:16395
```

If kdeps finds no package with that name, run `kdeps update` to get the newest list, then install again. The [registry guide](https://kdeps.com/registry/) has the other commands.

## What a formula looks like

```yaml
# formulas/chatgpt-clone.yaml
name: chatgpt-clone
version: 1.0.1
type: workflow                     # workflow (an agent), component or agency
github: kdeps/packages             # the repository that has the release
tarball: https://raw.githubusercontent.com/kdeps/packages/main/examples/chatgpt-clone/1.0.1.tar.gz
sha256: 95db8a61...                # kdeps refuses a download that does not match
description: A private chat page in your browser, like ChatGPT, with models on your computer
tags: [llm, ui, chatbot]
license: Apache-2.0
```

The [formula specification](https://kdeps.com/reference/registry/formula-spec) explains each field.

## Publish your package

1. Tag a release in your repository: `git tag v1.0.0 && git push --tags`.
2. Run `kdeps create <owner>/<repo>@v1.0.0`. It downloads the release, calculates the SHA256 and prints the formula.
3. Save that output as `formulas/<name>.yaml` and open a pull request here. Use one file for each package. A new version replaces the contents of the same file.

After the merge, `kdeps install <name>` works for everyone, and the package shows on kdeps.io.

Before you publish, `kdeps verify` checks the project for secrets and for a missing name or version.

## What is in `formulas/`

| Files | What they are | Who writes them |
|---|---|---|
| `<name>.yaml` with `type: workflow`, `component` or `agency` | Packages that you install by name. The ready-made [examples](https://kdeps.io/examples) are here too | You, with a pull request. CI of kdeps/kdeps writes the examples |
| `base-<type>-<name>.yaml` | The assets of kdeps itself: tools, events, components, templates and more. `kdeps upgrade` installs them | CI of kdeps/kdeps. Do not change them by hand |
| `base-resource-<name>.yaml` | The built-in step types (`chat:`, `httpClient:`, ...). They are part of the kdeps binary and are listed here only so that you can browse them | CI of kdeps/kdeps. Do not change them by hand |

The files that the formulas point to are in [kdeps/packages](https://github.com/kdeps/packages).

## Related

- [kdeps](https://github.com/kdeps/kdeps) - the framework and the `kdeps` command
- [kdeps.com](https://kdeps.com) - the documentation
- [kdeps.io](https://kdeps.io) - browse this registry
