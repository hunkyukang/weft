# Publishing model documentation

A project that keeps a model with Weft can publish the model's documentation with its own site, on GitHub Pages or Read the Docs. `weft docs` writes the pages, and the project's site builder includes them as it includes any Markdown page.

## The command

```console
$ weft docs main --output site/model
wrote 6 pages of refs/heads/main to site/model
```

`weft docs REF --output DIR` takes a recorded ref and the project options `weft report` takes. It writes `index.md`, `traceability.md`, `views.md`, and one page for each package under `packages/`, as [Committing and reporting](reporting.md) lists them. A named element that no package owns is listed on `unpackaged.md`. It reads the ref at its commit, so the model is committed first. The pages hold no date of the run and no hash of the commit they document, and every table is sorted, so a run on an unchanged model changes no file, whether or not a commit was made between the runs. The file `.weft-docs` in the output directory lists the pages the run wrote. A page that file lists from an earlier run and this run does not write is removed, so the page of a deleted package does not stay. No other file of the directory is removed. A run writes no file through a symbolic link: when the path of a page or of `.weft-docs`, or a directory on the way to it below the output directory, is a symbolic link, the run stops and names the link. The file is committed with the pages when they are committed. When it is deleted, the next run removes no page, and a page of a package the model no longer holds is then removed by hand.

The pages name the ref and the repository and no commit. A reader of committed pages finds the commit in the history of the page's file. A reader of a published page of a branch cannot tell from the page which commit it documents, unless the site states the commit it was built from.

## Where the pages go

The output directory is a directory of the site's sources, such as `docs/model/` for a Sphinx site whose sources are in `docs/`. `index.md` links to the other pages with relative Markdown links, which GitHub, MkDocs, and Sphinx with MyST each follow.

A Sphinx site with MyST adds the pages to a toctree, so that Sphinx does not report them as outside every toctree:

````markdown
```{toctree}
:maxdepth: 1
:glob:

model/index
model/traceability
model/views
model/packages/*
```
````

A model with named elements outside every package also has `model/unpackaged`, which is added to the list.

`views.md` holds PlantUML text in code blocks marked `plantuml`, and no image. It has one section for each of sysml-toolkit's tree, interconnection, state, action, sequence, and case views that the model has content for, and names the views it has none for. Sphinx renders such a block as text once `conf.py` registers the language, as `docs/conf.py` of zwelz3/weft does with `app.add_lexer("plantuml", TextLexer)`. A reader sees a diagram by giving a block's text to PlantUML, and a site shows diagrams when it runs a PlantUML extension over the blocks. Weft runs no renderer and makes no network request.

## What the build environment needs

`weft docs` needs what every derivation needs:

- the distribution `mdd-weft`;
- the sysml-toolkit bindings, the Python package `sysmlv2`;
- the SysML v2 standard library, in the directory `weft library install` fills or the one `WEFT_SYSML_LIBRARY` names;
- git, and the commit of every ref `weft.toml` records. A shallow clone that lacks the commit of a recorded tag is deepened with `git fetch --unshallow`.

Neither `mdd-weft` nor the bindings is on PyPI. A build service that installs a project's dependencies by name from PyPI, as a Read the Docs build does, does not get them. A release's assets hold the bindings wheels and the wheel of `mdd-weft`, which a build installs by their URLs ([Installing from a release](../installation.md#installing-from-a-release)); the Linux wheel installs where glibc is 2.28 or later. A build on a platform without a bindings wheel builds the bindings from a checkout, which needs a Rust toolchain and maturin.

Another route is to generate the pages where the bindings are installed and to publish the generated Markdown:

1. Run `weft docs` on a developer's machine, or in a CI job that installs the bindings as the `test` job of `.github/workflows/ci.yml` in zwelz3/weft does.
2. Commit the output directory, or publish it from the CI job.
3. Build the site from the committed pages. Read the Docs and GitHub Pages then build plain Markdown and need neither Weft nor the bindings.

Committed pages stay equal to the model, because the pages hold no hash of the commit they document:

```console
$ weft docs main --output docs/model
wrote 6 pages of refs/heads/main to docs/model
$ git add docs/model
$ git commit -m "Add the model documentation"
$ weft docs main --output docs/model
wrote 6 pages of refs/heads/main to docs/model
$ git diff --exit-code docs/model
```

`git diff --exit-code` writes nothing and exits with status 0 when the committed pages are those of the committed model. A CI job that runs the last two commands fails when a model change was committed without its pages.

## How this repository publishes its models

`scripts/build_docs_pages.py` runs `weft docs` for each directory of `models/` that holds a `weft.toml`, and writes the pages under `docs/models/`, which git does not track. The `docs` job of `.github/workflows/ci.yml` installs the bindings wheel and the standard library first, and the site is published to GitHub Pages from `main`. Without the bindings or the library, the script writes a note in place of the pages and the rest of the documentation builds.
