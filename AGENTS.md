# Working rules

Invariants for any session on this repository. Read the project status issue, [zwelz3/weft#32](https://github.com/zwelz3/weft/issues/32), first for the current state and open work, then [README.md](README.md), the records in [docs/decisions/](docs/decisions/), and [docs/OPEN-QUESTIONS.md](docs/OPEN-QUESTIONS.md) before proposing a design change. The SysML v2 model in [models/weft/](models/weft/README.md) states what Weft builds as requirements with acceptance criteria, and its architecture (decision 0023); a build issue cites the requirements it implements, and the pull request that implements one updates its implementation status and its tests in the model, as that README describes. [docs/SPEC.md](docs/SPEC.md) is deprecated, and a change to the model's requirements is repeated in it while it remains. [CONTRIBUTING.md](CONTRIBUTING.md) describes the development environment and the checks a change passes.

## Invariants

1. **Git is the record.** Decision 0001 places the authoritative model in git and makes Flexo MMS an optional one-way mirror. Every core feature works on a git checkout without network access. A feature that requires a server is an addition at tier 1 and is labeled as one.

2. **Natural language is not stored as specification.** Prompts that produce or edit the model are not records. The reasons behind a modeling choice go into a decision record linked to the elements it concerns, because the prompt that carried them is not kept.

3. **The graph contract is a migration surface.** The IRIs Weft mints, the triples it emits, and each property's range are a data migration for every user when they change, independent of the version number. A change to emitted triples is not an ordinary change even though the version is pre-1.0. The contract's own version states compatibility: a change that is not additive increments its minor version, and an additive change its patch version (decision 0020).

4. **IRIs are minted only into namespaces their owner controls.** A project's elements are minted under that project's namespace, and a library's classes under that library's namespace. Weft never invents a base on a user's behalf, and thread links never point at an identifier minted into a shared namespace, such as `urn:sysmlv2:element:`.

5. **Object properties are never emitted as literals.** Decide a property's range before emitting it. A link emitted as a string reduces traceability to string matching and contradicts any ontology that declares the property an object property.

6. **Metamodel well-formedness belongs to the SysML toolkit.** The SysML v2 specification states its well-formedness constraints in OCL, and sysml-toolkit implements and tests them. Weft runs the toolkit's checks on textual notation and does not reimplement those constraints in SHACL. Weft's SHACL covers project policy, profile rules, and instance data. The set of constraints the toolkit implements changes between releases, so this rule holds relative to the release pinned in decision 0002.

7. **A Violation-severity shape must be satisfiable through the primary authoring path.** Every property a shape requires at Violation severity is producible from SysML textual notation through Weft's derivation. Assert this in the test suite.

8. **Dogfood every item class.** Each element kind, stereotype, and link type Weft supports is exercised by a model in this repository, and a test asserts that the corpus uses each one.

9. **No network access at validation time.** Shapes, vocabularies, and libraries resolve from the installed package or the checkout.

10. **A record written before the work is a plan.** Changelog entries are written at release time, from what shipped.

11. **Retired.**

12. **Dependencies off PyPI are pinned by commit.** Every dependency resolved from source (sysml-toolkit and its vendored standard library) is pinned by commit hash in the repository, and every row of the versions table in [docs/VERSIONS.md](docs/VERSIONS.md) records the hash it was reviewed at. A test compares the pins across decision 0002, `toolkit/pins.toml`, and that table.

13. **The repository is licensed under Apache-2.0.** Every dependency that ships in the package is checked for compatibility before packaging.

14. **Comments state what the code cannot.** A comment is written only where the logic, or a decision the code embodies, cannot be recovered from the code's structure, names, and types. The first reader is an agent and the second a person, so the test is whether an agent reading the code without the comment would misread it. Comments that justify a choice, record its history, restate what the code does, or answer an anticipated objection are not written, because the reasons for a decision belong in a decision record (rule 2) and its history in the commit message. Code that would need such a comment to be understood is restructured, renamed, or split until it does not. A docstring states a public interface's contract (inputs, outputs, errors) and not the reasons behind it.

15. **Unattended automation works through its own pull requests.** An automation that runs without a person directing the session proposes changes as pull requests of its own, which follow these rules. It does not commit to another contributor's branch, and it adds no process artifacts (prompts, plans, briefs, run logs) to the repository.

16. **The version changes only in a release commit.** The package version in `src/weft/__init__.py` changes in the commit that releases that version, together with its changelog entry (rule 10), and in no other commit.

17. **An orchestrating session keeps the handoff current.** A session that drives work across branches or pull requests records, in the Notes section of `.claude/handoff.md`, each branch and pull request it drives, what each waits on, the next action and the condition for it, and each instruction from the person directing the work that is not yet a rule here. The notes are rewritten whenever that state changes, because compaction can start at any point and no agent turn runs before it. The hooks in `.claude/settings.json` run `.claude/hooks/handoff.py`, which replaces the file's generated Repository state block from git before every compaction and at the start of the context that follows a compaction or `/clear`, keeps every other line, and returns the file to the new context. Claude Code reads those hooks from the session's project directory, so a session started in a parent of the checkout, or run by another harness, restores the file as the Agent sessions section of [README.md](README.md) describes. The file is not committed. An instruction that should outlast the session is added to these rules, not kept in the notes.

18. **Project status lives in the status issue.** [zwelz3/weft#32](https://github.com/zwelz3/weft/issues/32) records the phase, the blockers, and the open work until another project can carry project status; no file in the repository does, because every pull request that edited one conflicted with every other. The orchestrating session edits the issue's body when work merges or its state changes. A session working one issue reports in its pull request and leaves the status issue to the orchestrator. A default that a pull request takes on an open question is listed in the status issue's open decisions, marked as an agent default until the maintainer confirms it, before the pull request merges.

19. **Pull requests are reviewed, then merged.** Work reaches `main` through a pull request on a branch of this repository, stacked on another when it depends on it. Its description is drafted with the `better-language-skill` skill (or the Style section below). A pull request merges with a merge commit pinned to its head (`gh api -X PUT repos/zwelz3/weft/pulls/N/merge -f merge_method=merge -f sha=<head>`), only when CI is green on that head and the pull request is mergeable, and either the maintainer has asked for the merge or all of the following hold (standing authorization, maintainer, 2026-12-07):
    - An agent session with no part in the work posted a `COMMENT` review that reports no blocking finding.
    - The review states the objective and the decision records the change serves and reports every departure from them, as well as the change's correctness.
    - Every finding the review raised is addressed in a commit or answered on the pull request.
    - When a commit made after the review changes code (anything outside documentation), an agent session with no part in the work verifies the commits since the reviewed head and posts a `COMMENT` review pinned to the head that merges. A commit that changes only documentation is verified by the author.
    - The pull request changes no decision text of a decision record (a pin row is not decision text), no requirement text in `models/weft/` or `docs/SPEC.md` (an item's annotations, metadata, and claims are not requirement text), no existing term of the graph contract (an additive increment is allowed), and none of these rules. Such a pull request merges only on the maintainer's request.
    - It was not opened by unattended automation (rule 15).

20. **Changes Weft needs in a dependency go to the dependency.** A change to holonic is a pull request on [zwelz3/holonic](https://github.com/zwelz3/holonic) for the maintainer's review; Weft works around the gap only until that pull request merges and the pin moves. A change to sysml-toolkit is a patch in `toolkit/patches/` (decision 0011), and the series is not submitted upstream until the maintainer decides to.

21. **A shortcut is provisional and has an issue that removes it.** A change that departs from a decision record, a SPEC item, or the graph contract, and that its pull request says is to be removed later (a shortcut for the workshop demonstration, for example), states the departure with the word Provisional and the number of the issue that removes it. The statement is placed where the departure lives: the decision record's text, or the configuration, query, model, or code that carries it. In code it is a comment, because the provisional status cannot be read from the code (rule 14). The issue carries the `provisional` label, and the status issue lists every open one.

22. **Issues follow the issue forms.** An issue fits one of the forms in `.github/ISSUE_TEMPLATE/` (build item, decision for the maintainer, defect), or is the status issue, a spike, or a data request. An issue filed through the API, where the forms do not apply, uses the headings of the form it fits. An issue names the model elements it concerns by short name or qualified name, for the reader; the record of which elements an issue concerns is the model's trace metadata (`trackedBy`, decision 0013), and the issue is not checked against it.

23. **A small defect is fixed when it is found.** A defect or friction found while using, modeling with, or reviewing Weft is fixed ahead of other open work when its fix is small. A fix is small when it is a local change with one correct behavior and it changes no decision text, no requirement text, no existing term of the graph contract, and none of these rules. The fix is a pull request of its own, or a commit of its own in a pull request that collects such fixes, with a test that fails before it, and it merges as rule 19 states. A finding that is not small is filed as an issue that fits a form (rule 22) and states what makes it not small.

## Findings that are easy to rediscover

- The toolkit's Python package is named `sysmlv2`, and that name on PyPI belongs to an unrelated placeholder project. The bindings are built from source (decision 0002).
- Flexo's per-ref SPARQL endpoints choose the dataset only for queries that name no graphs, and holonic's layer reads use `GRAPH` patterns ([zwelz3/holonic#53](https://github.com/zwelz3/holonic/issues/53)).
- holonic validates the union of a holon's interior graphs, so two model versions cannot share a holon (OQ3).
- Claude Code reads `AGENTS.md` when no `CLAUDE.md` exists in the working directory or above it (v2.1.277 or later). Adding a `CLAUDE.md` to this repository stops that unless the new file imports `@AGENTS.md`.

## Style

Draft documents with the `better-language-skill` skill. The skill is not vendored in this repository, so the following rules stand in for it when it is unavailable. American English spelling. Section headings are sentences or noun phrases. No em-dashes for sentence flow. State material impersonally in documentation. Do not estimate work in calendar time. One claim per sentence. No hedging, filler, or rhetorical questions. Name the concrete thing (a file, a commit, an issue) rather than the category it belongs to. Lists only for parallel items; argument stays in prose.
