# kdeps registry

The list of packages that `kdeps install <name>` knows. Each file in [`formulas/`](formulas) is one package: a small YAML file that says where to download it and how to check the download.

You do not need to clone this repository to use it. [kdeps](https://github.com/kdeps/kdeps) reads it for you, and [kdeps.io](https://kdeps.io) shows the same list in a browser.

## Install a package

```bash
kdeps search chat                 # find a package by a word
kdeps install chatgpt-clone       # install it by name
kdeps run chatgpt-clone --dev     # run it, then open http://localhost:16395
```

If kdeps finds no package with that name, run `kdeps upgrade --check` to get the newest list, then install again. The [registry guide](https://kdeps.com/registry/) has the other commands.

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

The whole way, from a new project to this list, is on [kdeps.io/publish](https://kdeps.io/publish). In short:

1. Put the project in a public GitHub repository and tag a release: `git tag v1.0.0`, then `git push origin HEAD v1.0.0`.
2. Run `kdeps publish` in the project folder (with kdeps 3.48.0 or older: `kdeps publish <owner>/<repo>@v1.0.0`). It downloads the release, calculates the SHA256, and prints the formula and the address of a GitHub page to add it.
3. Propose the formula there as `formulas/<name>.yaml`, in a pull request. Use one file for each package. A new version replaces the contents of the same file.

After the merge, `kdeps install <name>` works for everyone, and the package shows on kdeps.io.

Before you publish, `kdeps verify` checks the project for secrets and for a missing name or version.

The check "Formulas" runs on each pull request. It fails, and says what to do, when:

- a field is missing, or the file does not have the name of the package;
- the `tarball:` is not a tag or a release file of the repository in `github:`, or it cannot be downloaded;
- the checksum is not the one of the release, or the version is older than the one in the registry;
- the name belongs to the package of another repository, or someone else than its owner removes it;
- the file is a `base-` formula, and the pull request is not from kdeps;
- the file uses YAML that the check cannot read for sure: write each field as `key: value` on one line, with no quotes around the key.

## Sell your package

A package with a price needs no pull request. Sign in one time with `kdeps store seller login`, then run `kdeps publish <file> --monthly 15` (or `--one-time 49`). kdeps.io checks the upload and puts the package on sale. Then the workflow "Paid listings" copies its formula into `formulas/`: at the next change of this repository, or at its next timed run, which GitHub can start some hours late. After that, `kdeps store buy <name>` and `kdeps install <name>` find it. Do not change such a file by hand: the next copy from kdeps.io replaces it. With kdeps 3.49.0 or older, add the formula that `kdeps publish` prints in a pull request.

## What is in `formulas/`

| Files | What they are | Who writes them |
|---|---|---|
| `<name>.yaml` with `type: workflow`, `component` or `agency` | Packages that you install by name. The ready-made [examples](https://kdeps.io/examples) are here too | You, with a pull request. CI of kdeps/kdeps writes the examples |
| `<name>.yaml` with `pricing:` | Packages that are sold on kdeps.io | The workflow "Paid listings", from kdeps.io |
| `base-<type>-<name>.yaml` | The assets of kdeps itself: tools, events, components, templates and more. `kdeps upgrade` installs them | CI of kdeps/kdeps. Do not change them by hand |
| `base-resource-<name>.yaml` | The built-in step types (`chat:`, `httpClient:`, ...). They are part of the kdeps binary and are listed here only so that you can browse them | CI of kdeps/kdeps. Do not change them by hand |

The files that the formulas point to are in [kdeps/packages](https://github.com/kdeps/packages).

## Checks of the whole registry

The workflow "Registry" checks each formula on each change, and that the packages it depends on are here. One time a day it also downloads each free release and compares its checksum. To run the same on your computer, with Python 3.9 or newer and no package:

```bash
python3 -m unittest discover -s .github/scripts/tests       # test the scripts
python3 .github/scripts/check_registry.py --download        # check each formula and release
```

Did you find a package that is harmful, or a way around these checks? Report it in private, as the [security policy of kdeps](https://github.com/kdeps/kdeps/security/policy) says.

## Related

- [kdeps](https://github.com/kdeps/kdeps) - the open-source runtime for AI workflows in YAML, and the `kdeps` command
- [kdeps.com](https://kdeps.com) - the documentation
- [kdeps.io](https://kdeps.io) - browse this registry

## Paid formulas

A formula with a `pricing:` key is a paid package. Do not write it by hand: `kdeps publish FILE --monthly N` (or `--one-time N`) uploads the archive to kdeps.io, and the formula comes here by itself (see "Sell your package"). With kdeps 3.49.0 or older the command only prints the formula: add it in a pull request from the GitHub account that is the `seller:`. The checks below are for such a pull request.

The check "Paid formulas" runs on each pull request that changes a formula. It fails when:

- the `seller:` of a paid formula is not the account that opened the pull request;
- an account that is not the seller changes or removes a formula that is for sale;
- the `tarball:` is not `https://kdeps.io/api/v1/download/<name>/<version>`, or `name:` is not the name of the file;
- a field is missing, or the name is the one of a free package of another account.

For the seller `kdeps`, the repository variable `KDEPS_SELLER_ACCOUNTS` lists the accounts that may publish, separated by commas. When it is not set, that is `jjuliano`. kdeps.io has a variable of the same name for the accounts whose uploads are stored as `kdeps`: keep the two the same.

kdeps.io checks again when it reads the registry: it lists a paid formula only when its seller uploaded the archive of that version.
