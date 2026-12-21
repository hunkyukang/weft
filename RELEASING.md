# Releasing Weft

This checklist takes a release of Weft from its scope to an installation from its assets. The Versioning section of [CONTRIBUTING.md](CONTRIBUTING.md) states what the version and the release jobs are, and `.github/workflows/ci.yml` defines the jobs. The commands use the version `0.0.5` and a checkout whose remote `origin` is zwelz3/weft.

A statement marked "observed" describes what GitHub did in the releases 0.0.3 and 0.0.4 or in a pull request of this repository. GitHub's documentation was not found to state it.

## Before the tag

1. Decide the release's scope, and record it in the status issue, [zwelz3/weft#32](https://github.com/zwelz3/weft/issues/32). The record lists the pull requests the release waits for. A change that is not on the list goes to the next release unless the maintainer adds it.
2. After the last pull request of the scope merges, write the release commit on a branch from `main`. It changes these together (AGENTS.md rules 10 and 16):
   - `__version__` in `src/weft/__init__.py`.
   - `version:` in the front matter of `docs/SPEC.md`.
   - `CHANGELOG.md`, with the heading `## [0.0.5] - YYYY-MM-DD` below `## [Unreleased]` and above the previous release. The date is the date of the release commit. The entry is written now, from what merged since the previous tag.
   - Each sentence of `README.md` and `docs/` that the release makes false.
3. Have the release commit reviewed by sessions or people with no part in it. Give each reviewer a question of its own, such as whether each changelog statement is true of the code, whether the entry omits a merged change, and whether `docs/installation.md` works as written.
4. Open the release pull request, and merge it as AGENTS.md rule 19 states.
5. Wait until the pull request is merged. Until then `main` holds the previous version, and a tag for the new version is on the wrong commit.
6. Find the merge commit. The command prints nothing while the pull request is not merged:

   ```sh
   gh api repos/zwelz3/weft/pulls/<N> --jq 'select(.merged) | .merge_commit_sha'
   ```

## The tag

1. Check the tag against the merge commit before creating it. The script fetches `main` and makes the checks of the `release-tag` job:

   ```sh
   git fetch origin main
   python scripts/check_release_tag.py v0.0.5 <merge commit>
   ```

2. Create the tag on that commit by its hash, and push it. The `v` is lowercase:

   ```sh
   git tag v0.0.5 <merge commit>
   git push origin v0.0.5
   ```

   The workflow runs for tags that match `v*`. The tag `V0.0.3` started no run (observed).

3. Do not create or publish the release by hand before the run finishes. Publishing a release for a tag that does not exist makes GitHub create the tag, by default on the head of the default branch, whatever that commit is. The release is then public without its assets until the run ends.

## The tag's run

Open the run from the repository's Actions page, or with `gh run list --repo zwelz3/weft --branch v0.0.5` and `gh run watch <run id> --repo zwelz3/weft`.

The `release-tag` job (Release tag) reports first. It fails when the tag is not `v` followed by `__version__`, when the newest released heading of `CHANGELOG.md` is another version, or when the commit is not on `main`. The run's other jobs do not wait on it and go on after it fails, so a failure there is followed by "The tag is on the wrong commit" below.

The run then builds the bindings wheels without the cache, runs every check, and gathers the assets in the `release-assets` job, which repeats the comparison with the version and `main`. The `release` job (Attach the assets to the tag's release) runs last. The successful runs of `v0.0.3` and `v0.0.4` took 56 and 53 minutes, and the assets were attached in the last minute of each.

What the `release` job does depends on whether `gh release view` finds a release for the tag:

- When it finds none, the job creates a draft with the tag as its title and empty notes, and uploads the assets to it.
- When it finds one, the job uploads the assets to it and replaces an asset of the same name. It does not change the release's title or notes, or whether it is a draft. A release that is already public gains its assets at that moment.

When any check fails or is cancelled, `release-assets` and `release` are skipped, and the run neither creates nor changes a release.

## Publishing the release

1. Wait until the `release` job has succeeded.
2. Check that the release holds these five assets, where `<label>` is `BINDINGS_LOCAL_VERSION` and `<glibc>` is `BINDINGS_MANYLINUX` in `.github/workflows/ci.yml`:

   | Asset | Contents |
   |---|---|
   | `mdd_weft-0.0.5-py3-none-any.whl` | Weft's wheel |
   | `mdd_weft-0.0.5.tar.gz` | Weft's source distribution |
   | `sysmlv2-<toolkit version>+<label>-cp39-abi3-manylinux_<glibc>_x86_64.whl` | The bindings for Linux |
   | `sysmlv2-<toolkit version>+<label>-cp39-abi3-win_amd64.whl` | The bindings for Windows |
   | `sysmlv2-<toolkit version>+<label>-cp39-abi3-macosx_<n>_arm64.whl` | The bindings for macOS |

   ```sh
   gh release view v0.0.5 --repo zwelz3/weft --json isDraft,assets --jq '.isDraft, .assets[].name'
   ```

   The two "Source code" archives on a release's page are not among them. GitHub adds those links to every release, including one with no assets, so their presence does not show that the run finished.

3. Add the notes, and publish the draft:

   ```sh
   gh release edit v0.0.5 --repo zwelz3/weft --notes-file <notes file>
   gh release edit v0.0.5 --repo zwelz3/weft --draft=false
   ```

## After publishing

1. Install the Linux bindings wheel and Weft's wheel from the published release into a fresh virtual environment, on Linux on x86-64, in an empty directory outside the checkout:

   ```sh
   gh release download v0.0.5 --repo zwelz3/weft --pattern "sysmlv2-*manylinux*.whl" --pattern "mdd_weft-*.whl"
   python -m venv .venv
   . .venv/bin/activate
   pip install sysmlv2-*.whl
   pip install "mdd_weft-0.0.5-py3-none-any.whl[mcp]"
   python -c "import sysmlv2, weft; print(sysmlv2.__version__, weft.__version__)"
   weft library install
   ```

2. In that environment, with `PYTHONPATH` and `WEFT_SYSML_LIBRARY` unset, run `weft check` in `models/profile-corpus` of a checkout at the tag. It exits with 0 and writes no finding.
3. Update the status issue, zwelz3/weft#32.

## When something goes wrong

### The tag is on the wrong commit

These steps apply while the tag's release holds no assets.

1. Cancel the tag's run if it is still going: `gh run cancel <run id> --repo zwelz3/weft`.
2. Remove the tag from GitHub. Which command does so depends on whether a release exists for the tag:
   - When a release exists, copy its notes if they are to be kept, then delete the release and its tag together. Deleting both leaves no release for the next run to find, so that run creates a draft:

     ```sh
     gh release delete v0.0.5 --repo zwelz3/weft --cleanup-tag
     ```

   - When none exists, delete the tag alone:

     ```sh
     git push origin --delete v0.0.5
     ```

3. Delete the local tag with `git tag --delete v0.0.5`, when it exists.
4. Follow "The tag" above from its first step, with the right commit.

A release that is kept is found by the next run, which uploads the assets to it as described above. If it is public, it has no assets until that run ends.

When the tagged commit itself needs a fix, the fix is merged to `main` first, and the tag goes on the merge commit of the fix. The version stays the same. `v0.0.3` was moved this way after the Lint job of its first run failed.

### A job fails or is cancelled

A re-run uses the commit and the tag of the original run, so it serves a failure whose cause is outside the commit. It runs the failed jobs again and the jobs that depend on them, `release-assets` and `release` among them:

```sh
gh run rerun <run id> --repo zwelz3/weft --failed
```

The macOS wheel job can end cancelled without having been given a runner (observed in zwelz3/weft#228, on two attempts). Re-run the failed jobs once. If the job is cancelled again, the release waits: leave the tag in place, record the run in the status issue, and re-run it later. GitHub permits a re-run up to 30 days after the initial run. Do not publish a release without the macOS wheel, because the `release-assets` job requires it.
