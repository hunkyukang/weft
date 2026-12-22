# Holons and intents

This page explains how Weft organizes the graphs it derives from a repository, and how an intent collects from them the facts that one task needs. It is written for a reader who models in SysML v2, has read a little RDF and SHACL, and will write an intent for a project of their own. It assumes no knowledge of [holonic](https://github.com/zwelz3/holonic), the Python package Weft builds holons with.

The page describes Weft 0.0.5 with holonic 0.9.0. The graphs and outputs it quotes up to [Project intents](#project-intents) come from runs of Weft 0.0.4 at commit `5de388c`, with one exception: the output of `run_intent` under [A run that passes returns the facts](#a-run-that-passes-returns-the-facts) comes from a run of Weft at commit `cb3dd4c`, because it holds the field `origin`. The runs were made before the release of 0.0.5, so the versions they state are `0.0.4`. Weft 0.0.4 does not have the command `weft intent run`, the field `origin` in the outputs of `list_intents` and `run_intent`, or project intents.

## A task needs facts from several places

The model in `models/fprime-comccsds/` restates part of F Prime, NASA's flight software framework. One of its requirements says that a queue component reports the messages it drops:

```sysml
requirement <'SVC-COMQUEUE-013'> reportDropCounts {
	doc /* `Svc::ComQueue` shall report cumulative, per-port message drops caused by async ingress and managed queue overflow separately, including both overflow policies and disabled queues. */
	subject queue : ComQueue;
	@Rationale { text = "Provide observability without generating additional messages during ingress saturation."; }
	@VerificationMethod { kind = VerificationMethodKind::test; }
}
satisfy reportDropCounts by ComCcsds::comQueue;
```

An agent asked to write the tests for SVC-COMQUEUE-013 needs five things:

- the requirement's text;
- its verification method;
- the component that satisfies it;
- the telemetry channels, events, and commands that component defines;
- the tests the component already has.

The first three are in the SysML model. The channels are in a CSV extract of the F Prime dictionary. The tests are in the model as identifiers and in a second CSV file as records with names. Each file also has several states, because the repository tags several versions of the model and holds extracts made at different F Prime commits.

Collecting these facts by hand invites two errors. The agent can combine the model of one version with the dictionary of another, and it can start work without noticing that something is missing. Weft addresses the first with holons, which keep each version and each source apart and record which belong together. It addresses the second with intents, which state what a task needs in a form a program can check.

The rest of this page follows SVC-COMQUEUE-013.

## A holon is a named thing with its own graphs

RDF states facts as triples (a subject, a property, and an object), and a set of triples is a graph. A store can hold many graphs at once, each under an IRI of its own. Such a graph is a named graph, and its name lets a query read one graph and not another.

A **holon** is an IRI together with the named graphs that belong to it. The IRI identifies one unit, such as one version of a model. The graphs hold what is known about that unit. holonic keeps the list of which graphs belong to which holon in one more named graph, the **registry** (`urn:holarchy:registry`). The registry says this about the tag `fprime-capture`:

```turtle
@base <https://example.org/weft/fprime-comccsds/> .
@prefix cga: <urn:holonic:ontology:> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .

<holon/tag/fprime-capture> a cga:DataHolon, cga:Holon ;
    rdfs:label "refs/tags/fprime-capture" ;
    cga:hasInterior   <holon/tag/fprime-capture/interior> ;
    cga:hasBoundary   <holon/boundary/policy> ;
    cga:hasProjection <holon/tag/fprime-capture/projection> ,
                      <holon/tag/fprime-capture/projection/report> ;
    cga:hasContext    <holon/tag/fprime-capture/context> ;
    cga:memberOf      <holon/model> .
```

The prefix `cga:` names holonic's vocabulary. The `@base` line lets the example shorten every IRI that begins with the project's base, and the Turtle on this page uses the same base throughout. An ellipsis (`…`) marks text left out of an excerpt.

### The four layers say what each graph is for

holonic sorts a holon's graphs into four roles, called layers. A holon can have any number of graphs in a layer, including none.

| Layer | What it holds in holonic | What Weft puts there, and what reads it |
|---|---|---|
| **Interior** | The facts the holon asserts | The derived model, or the records of a data file. Validation and an intent's queries on a source read it |
| **Boundary** | The rules the interior is checked against, as SHACL shapes, and the holon's declared connections to other holons | The project's policy shapes, or the connections and queries intents use. Validation and an intent's run read it |
| **Projection** | The same facts restated for readers outside the holon | The model in Weft's short vocabulary. Reports and an intent's queries on a version read it |
| **Context** | Where the holon's content came from | The commit, the configuration, and the Weft version. A person or a report reads it to learn what was derived and with which settings |

A holon with an empty layer is valid. Most of the source holons below have only an interior.

### The membrane is the boundary's shapes applied to the interior

A SHACL shape names some nodes of a graph (its targets) and states what must be true of each. holonic calls a holon's shapes, taken as a check on its content, its **membrane**. Validating the membrane means joining the holon's interior graphs into one graph, joining its boundary graphs into another, and running SHACL with the second over the first. The method is `HolonicDataset.validate_membrane`.

The outcome is a health value that depends on the most severe result:

| Health | Meaning |
|---|---|
| `intact` | No result at Violation or Warning severity |
| `weakened` | At least one Warning and no Violation |
| `compromised` | At least one Violation |

The command `weft validate REF` runs this check on the version holon of one ref. For `fprime-capture` its output begins as follows, with 19 more Warnings of the same kind for the other requirements:

```text
fprime-capture at ddb32e50a9eb3e6d3bdd36fbb1250ba5d5bd2e5c: passed (health weakened, conforms false)
Warning (20)
  …
  SVC-COMQUEUE-013: No verification case verifies the requirement.
    shape: https://example.org/weft/shapes#RequirementVerificationCaseShape
```

The two verdicts differ. `conforms` is the verdict of the SHACL run, and one Warning is enough to make it false. Weft passes a validation that has no Violation, so a Warning does not fail the check. A validation reports, and it does not repair or remove anything.

### Portals, templates, and membership connect holons

Weft connects holons in three ways: icon portals, portal templates, and membership. A **portal** is a declaration, stored in a holon's boundary, that connects that holon to one other holon. The icon portal is the only kind of portal Weft builds.

An **icon portal** (`cga:IconPortal`) says that the other holon exists and gives its IRI. It carries no query, so following it moves no data. Weft uses icon portals as the table of contents of a project:

```turtle
<holon/model/portal/tag/fprime-capture> a cga:IconPortal ;
    rdfs:label "refs/tags/fprime-capture" ;
    cga:sourceHolon <holon/model> ;
    cga:targetHolon <holon/tag/fprime-capture> .
```

A **portal template** (`cga:PortalTemplate`) is stored in a boundary as well. It names the holon to read and carries a SPARQL CONSTRUCT query, which reads one graph and writes another. It leaves the destination open, and each use names one, so holonic does not count it as a portal. Running the query and adding its result to the destination's interior is called **traversing** the template. Weft offers one template for each input of an intent, and [the section on intents](#the-model-holon-offers-one-template-per-input) shows one.

**Membership** (`cga:memberOf`) places a holon under a parent holon. Weft uses it to say that a version belongs to a model.

### The parts of holonic Weft leaves unused

holonic's documentation describes more than an author of intents needs. Weft builds no portal with a query and a fixed destination (`cga:TransformPortal`) and no sealed portal (`cga:SealedPortal`), and it does not search for paths across portals. It fills the projection layer with its own derivation and not with holonic's projection pipelines. It does not use the holon types for agents, governance, and vocabulary alignment, the Fuseki backend, the console, or the visualizations.

## The holons Weft builds from a repository

Weft builds three kinds of holon from the project's `weft.toml` and the commits it names.

- A **version holon** holds one recorded ref, which is a branch or tag listed in `weft.toml`, as the model stood at the commit the ref resolves to.
- A **source holon** holds the records of one data file named by a `[source.<name>]` table.
- The **model holon** holds no model content. It describes the project, points at every version and source holon, and offers the project's intents.

Weft reads `weft.toml` in two places. The recorded refs, the offered intents, the `closed` keys, and the sources with no `ref` key come from the file in the working tree. A source paired with a ref comes from the file at that ref's commit. A new `[source.<name>]` table for a branch therefore takes effect when it is committed on that branch, and a table added later for an existing tag is not read. Weft gives no message in either case. When a ref's commit holds no `weft.toml`, Weft uses the working tree's file for that ref.

The F Prime configuration records five refs and names eight sources, so Weft builds fourteen holons. These are the entries for the tag `fprime-capture` and the intent used below:

```toml
[tag.fprime-capture]
commit = "ddb32e50a9eb3e6d3bdd36fbb1250ba5d5bd2e5c"

[source.dictionary-fa2fe56]
adapter = "dictionary"
path = "data/fprime-comccsds/at/fa2fe56/instance/comccsds-dictionary.csv"
ref = "fprime-capture"
at = "94234847af70b7c414e083cb8ff85dd139d48e5a"

[source.test-inventory-fbdc473-fprime-capture]
adapter = "test-inventory"
path = "data/fprime-comccsds/at/fbdc473/trace/tests.csv"
ref = "fprime-capture"
at = "94234847af70b7c414e083cb8ff85dd139d48e5a"

[intent.verification-task]
```

An **adapter** is the part of Weft that reads one kind of file into a graph. The `ref` key pairs the file with a version. The pairing matters because the adapter looks up names from the file in that version of the model.

The diagram shows six of the fourteen holons. The number in parentheses is the count of triples in a graph. The line down the left edge stands for the model holon's icon portals, and the shorter line inside it, ending in an arrow, stands for `mdl:resolvedAgainst`, which records that a source is paired with a version.

```text
MODEL HOLON  holon/model
|  interior     (60)   the project's description and the intents it offers
|  boundary    (124)   13 icon portals and 12 portal templates
|
|  icon portals lead to every holon below
|
+--> VERSION HOLON  holon/tag/fprime-capture                    [member of the model holon]
|      interior            (78,907)
|      projection             (158)
|      projection/report      (252)
|      context                  (5)
|      boundary               (192)   the shared graph holon/boundary/policy
|        ^
|        |  mdl:resolvedAgainst (paired with this version)
|        |
+--------+-- SOURCE HOLON  holon/source/dictionary-fa2fe56
|        |     interior         (140)
|        |
+--------+-- SOURCE HOLON  holon/source/test-inventory-fbdc473-fprime-capture
|              interior          (52)
|
+--> VERSION HOLON  holon/branch/main                           [member of the model holon]
|      interior            (79,632)                             [current ref]
|      projection             (158)
|      projection/report      (257)
|      context                  (5)
|      boundary               (192)   the same shared graph holon/boundary/policy
|
+--> SOURCE HOLON  holon/source/test-results-fa2fe56            [paired with no ref]
       interior                (31)
```

The eight holons left out are three more tags and the five sources paired with `main` and those tags.

### A version holon holds one ref four ways

The interior is the **normative graph**, the complete translation of the SysML model at element level. It is large and close to the SysML metamodel, so it suits validation and does not suit a short query. `ComCcsds::comQueue` and everything it owns, down to individual memberships, is in it.

The projection layer restates the parts that matter for traceability in a vocabulary of a few dozen terms, prefix `proj:`. It has two graphs. The first, the projection, holds requirements, components, and `satisfy` claims:

```turtle
<requirement/SVC-COMQUEUE-013> a proj:Requirement ;
    proj:shortName "SVC-COMQUEUE-013" .

<satisfy/…SVC-COMQUEUE-013/…> a proj:SatisfyClaim ;
    proj:requirement <requirement/SVC-COMQUEUE-013> ;
    proj:satisfiedBy <element/0b00986b-8fc4-510a-932a-812e8d4c7311> ;
    proj:verdict "undecided" .

<element/0b00986b-8fc4-510a-932a-812e8d4c7311> a proj:Component ;
    proj:shortName "ComCcsds.comQueue" .
```

The second, the report graph, adds what reports show, such as names, texts, verification methods, and the tests a verification case uses:

```turtle
<requirement/SVC-COMQUEUE-013> a proj:ThreadRequirement ;
    proj:declaredName "reportDropCounts" ;
    proj:qualifiedName "ComQueueRequirements::reportDropCounts" ;
    proj:shortName "SVC-COMQUEUE-013" ;
    proj:text "`Svc::ComQueue` shall report cumulative, per-port message drops …" ;
    proj:verificationMethod proj:test .
```

An intent's query reads the two together. [The graph contract](graph-contract.md#projection-vocabulary) lists every term, and it is the reference for writing a query. The terms of the source holons, such as `dict:` for a dictionary and `tst:` for tests, are in its section [Adapters](graph-contract.md#adapters).

The boundary is the graph of policy shapes the Weft package ships, one graph that every version holon shares. A project that selects shapes of its own with the `shapes` key adds a second boundary graph to each version holon whose configuration selects them.

The context states what was derived and how:

```turtle
<holon/tag/fprime-capture> mdl:refName "refs/tags/fprime-capture" ;
    mdl:commit "ddb32e50a9eb3e6d3bdd36fbb1250ba5d5bd2e5c" ;
    mdl:configurationCommit "ddb32e50a9eb3e6d3bdd36fbb1250ba5d5bd2e5c" ;
    mdl:weftVersion "0.0.4" ;
    mdl:profileVersion "0.0.4" .
```

### A source holon holds one data file

A source holon's interior is the graph its adapter produced. One row of the dictionary extract, a telemetry channel named `ComCcsds.comQueue.comIngressDropped`, becomes:

```turtle
<dictionary/telemetry/ComCcsds%2EcomQueue%2EcomIngressDropped> a dict:TelemetryChannel ;
    dict:definedBy <element/0b00986b-8fc4-510a-932a-812e8d4c7311> ;
    dict:identifier 33554434 ;
    dict:name "ComCcsds.comQueue.comIngressDropped" .
```

The value of `dict:definedBy` is the IRI that the version holon gives `ComCcsds.comQueue`. The adapter found it in the normative graph of `fprime-capture`, and this shared IRI is what lets a later step join the dictionary to the model.

A source holon has no boundary. It has a context only when the source is an issue snapshot, whose context records when the issues were read and from which issue system.

### The model holon describes the project and offers its intents

The model holon's IRI is always `{project base}holon/model`, so a tool can start there without knowing which refs exist. Its interior links the parts with terms of Weft's own model vocabulary, prefix `mdl:`:

```turtle
<holon/model> mdl:project <project> ;
    mdl:repository <https://github.com/zwelz3/weft> ;
    mdl:currentRef <holon/branch/main> ;
    mdl:recordedRef <holon/branch/main> , <holon/tag/fprime-base> ,
        <holon/tag/fprime-capture> , <holon/tag/fprime-measurement> ,
        <holon/tag/fprime-withheld> ;
    cga:providesCapability <holon/model/capability/verification-task> .

<holon/tag/fprime-capture> mdl:refName "refs/tags/fprime-capture" ;
    mdl:commit "ddb32e50a9eb3e6d3bdd36fbb1250ba5d5bd2e5c" .

<holon/source/dictionary-fa2fe56> mdl:adapter "dictionary" ;
    mdl:resolvedAgainst <holon/tag/fprime-capture> ;
    mdl:sourceCommit "94234847af70b7c414e083cb8ff85dd139d48e5a" ;
    mdl:sourcePath "data/fprime-comccsds/at/fa2fe56/instance/comccsds-dictionary.csv" .
```

| Term | Meaning |
|---|---|
| `mdl:recordedRef` | A version holon of the project |
| `mdl:currentRef` | The version holon of the ref `weft.toml` marks `current` |
| `mdl:resolvedAgainst` | The version holon a source holon is paired with. A test report is paired with none |
| `cga:providesCapability` | An intent the project offers. A **capability** is holonic's word for a service a holon offers |

Its boundary holds the 13 icon portals (five versions and eight sources) and the portal templates of the intents. It has no projection layer and no context layer.

### Two versions never share a holon

An element keeps one IRI in every version, so SVC-COMQUEUE-013 has the same IRI on `main` and on `fprime-capture`. holonic validates a holon's interior graphs as one joined graph. If two versions were in one holon, the requirement would have both versions' texts and both versions' methods, and a shape that permits one value would report a fault neither version has. Weft therefore mints one holon per recorded ref (OQ3 in [the open questions](OPEN-QUESTIONS.md#oq3-versions-and-holons)). The same reasoning gives each data file a source holon of its own, and it means a query must name the version it asks about.

### The holons exist only while a command runs

Git is the record. `weft report`, `weft docs`, and a run of an intent each read the commits, build the holons in memory, use them, and discard them. No database holds them, no file caches them, and there is nothing to refresh or migrate when a branch moves. `weft validate` builds only the one version holon it checks.

The cost is that the work repeats. A run of an intent derives every recorded ref of the project, whichever ref it is asked about, which took about 17 seconds on the F Prime model's five refs when decision [0017](decisions/0017-mcp-service.md) measured it.

## Intents

An **intent** states what must be known about one element before a named task can start, and where each fact comes from. It is a definition kept in files, and it can be run.

A run that passes returns the facts. A run that lacks a required fact states which one. A run that reaches an input the project closed says so. The definition does not contain the task. The intent for writing tests does not write tests; it collects what the writer needs and checks that the collection is complete.

An intent has two parts:

- A **shape**, written in SHACL, that lists the facts and marks the required ones. The element the run is about is the **focus element**, and every fact is stated as a path from it.
- One **query** per input, written as SPARQL CONSTRUCT, that takes the relevant triples out of a version holon or a source holon.

The parts are separate because they answer separate questions. A query finds nothing without complaint when the data is absent, and the shape turns that absence into a message.

### A definition is two files and its queries

Weft 0.0.5 ships one intent, `verification-task`, in the package directory `src/weft/intents/`:

```text
src/weft/intents/
  verification-task/
    intent.toml
    shape.ttl
  queries/
    requirement.rq
    dictionary.rq
    test-inventory.rq
```

The name of the directory is the name of the intent. The queries are in a directory of their own so that several intents can use one query.

#### `intent.toml` connects the parts

```toml
label = "Verification task for a requirement"
focus = "RequirementShape"
version = "requirement.rq"

[sources]
dictionary = "dictionary.rq"
test-inventory = "test-inventory.rq"
```

| Key | Meaning |
|---|---|
| `label` | A name for people |
| `focus` | The shape in `shape.ttl` that a run applies to the focus element |
| `version` | The query that reads the version holon of the selected ref |
| `[sources]` | For each adapter the intent reads, the query that reads a source holon written by that adapter. The keys are adapter names (`dictionary`, `test-inventory`, `test-results`, `issues`) and not the names of a project's sources |

Naming adapters keeps the definition independent of a project. This file does not mention `dictionary-fa2fe56`; Weft finds that source because its table says `adapter = "dictionary"`.

#### `shape.ttl` lists the facts as paths

The file declares the shape graph, one focus shape, and one property shape per fact. This is the part that concerns the dictionary, with the lines between left out:

```turtle
task:RequirementShape
    a sh:NodeShape ;
    vs:term_status "draft" ;
    sh:property
        task:RequirementTypeShape ,
        # …
        task:EntryShape ,
        task:EntryTypeShape ,
        task:EntryNameShape ,
        task:TestNameShape .

task:RequirementTypeShape
    a sh:PropertyShape ;
    vs:term_status "draft" ;
    sh:path rdf:type ;
    sh:hasValue proj:Requirement ;
    sh:message "The focus element is not a requirement." .

task:EntryShape
    a sh:PropertyShape ;
    vs:term_status "draft" ;
    sh:path ( [ sh:inversePath proj:requirement ] proj:satisfiedBy [ sh:inversePath dict:definedBy ] ) ;
    sh:minCount 1 ;
    sh:message "The satisfying component defines no dictionary entry." .

task:EntryNameShape
    a sh:PropertyShape ;
    vs:term_status "draft" ;
    sh:path ( [ sh:inversePath proj:requirement ] proj:satisfiedBy [ sh:inversePath dict:definedBy ] dict:name ) .
```

A path is read from left to right, starting at the focus element. `[ sh:inversePath … ]` follows a property backward, from its object to its subject. The path of `EntryShape` is therefore:

```text
SVC-COMQUEUE-013
   <-- proj:requirement --   the satisfy claim that names it
   -- proj:satisfiedBy -->   ComCcsds.comQueue
   <-- dict:definedBy --     each dictionary entry the component defines
```

A property shape does two jobs. Its path selects facts, and every triple along every path is part of what a passing run returns. Its constraint, when it has one, requires them. `EntryShape` has `sh:minCount 1`, so a requirement whose component has no entry fails. The count is taken over every node the path reaches, so when several components satisfy the requirement, one entry of one of them satisfies `EntryShape`. `EntryNameShape` has no constraint, so it selects the names of the entries and can never fail. The author decides for each fact whether the task can start without it.

A missing fact is a Violation unless the property shape states another severity. With `sh:severity sh:Warning`, a missing fact does not fail the run, and its message is in `findings`. With `sh:severity sh:Info`, it does not fail the run, and the run does not report it. Warning therefore suits a fact the task can do without and should know is absent. Every constraint of `verification-task` is at Violation severity.

The shape has no target, because the run supplies it. Weft accepts only this limited form of SHACL: paths made of forward and inverse steps, `sh:minCount`, `sh:hasValue` with an IRI, severities, messages, and descriptive text (`sh:name`, `sh:description`, `rdfs:label`, `rdfs:comment`, and `vs:term_status`). The descriptive text is optional, and `vs:term_status "draft"` in the excerpt marks one of Weft's own terms as a draft. Weft refuses any other SHACL construct when it reads the definition. [The graph contract](graph-contract.md#intents) states the whole grammar.

#### Each query copies the relevant triples of one input

`dictionary.rq` reads a dictionary source holon:

```sparql
PREFIX dict: <https://example.org/weft/dictionary-vocab#>

CONSTRUCT {
  ?entry a ?class ;
      dict:name ?name ;
      dict:definedBy ?element .
}
WHERE {
  VALUES ?class { dict:Command dict:Event dict:TelemetryChannel }
  ?entry a ?class ;
      dict:name ?name ;
      dict:definedBy ?element .
}
```

The query does not mention SVC-COMQUEUE-013. It copies every entry of the dictionary, and the shape's paths later pick out the ones the focus element reaches. It keeps only the properties the shape names, so `dict:identifier` is left behind.

`requirement.rq` does the same for the version holon. It copies requirements, `satisfy` claims, the elements that satisfy them, and the tests of the verification cases whose subject is such an element. It uses `OPTIONAL` for everything beyond the requirement and its short name, so a requirement without a claim is still copied and the shape can report what it lacks.

A query must produce what the shape requires. If `dictionary.rq` left out `dict:definedBy`, every run would fail, whatever the data. A test in Weft checks this for the shipped intent. The query must be a CONSTRUCT query. It holds no `#` except in the IRI of a `PREFIX` or `BASE` declaration on a line of its own. Weft therefore refuses a comment, and it refuses a full IRI with a `#` in the body of the query.

### The model holon offers one template per input

The table `[intent.verification-task]` in `weft.toml` makes the project offer the intent. When Weft builds the model holon, it writes one capability into the interior and one portal template per possible input into the boundary. This template reads the dictionary paired with `fprime-capture`:

```turtle
<holon/model/template/verification-task/source/dictionary-fa2fe56> a cga:PortalTemplate ;
    rdfs:label "verification-task from dictionary-fa2fe56" ;
    cga:servesCapability <holon/model/capability/verification-task> ;
    cga:sourceHolon <holon/source/dictionary-fa2fe56> ;
    cga:sourceLayer cga:InteriorRole ;
    cga:constructQuery """PREFIX dict: <https://example.org/weft/dictionary-vocab#>
…""" .
```

The project has twelve templates. Five read the version holons, with `requirement.rq` and `cga:sourceLayer cga:ProjectionRole`. Seven read the source holons whose adapters the intent names, three dictionaries and four test inventories. The eighth source, a test report, has no template because the intent does not read its adapter.

`list_intents`, a tool of the service `weft mcp` starts, returns the offered intents and the recorded refs. For each intent it gives every property shape, its path in SPARQL syntax, and its constraint. This is one of the 15 entries for `verification-task`:

```json
{
  "shape": "https://example.org/weft/intent/verification-task#EntryShape",
  "path": "^<https://example.org/weft/projection-vocab#requirement>/<https://example.org/weft/projection-vocab#satisfiedBy>/^<https://example.org/weft/dictionary-vocab#definedBy>",
  "min_count": 1,
  "has_value": [],
  "severity": "Violation",
  "messages": ["The satisfying component defines no dictionary entry."]
}
```

### A run fills a temporary holon and checks it

An agent runs an intent with the tool `run_intent` of the service `weft mcp` starts ([Connecting an agent](guide/agent.md)). Its input names the intent, a recorded ref, and the focus element by its short name, its qualified name, or its IRI:

```json
{"intent": "verification-task", "ref": "fprime-capture", "focus": "SVC-COMQUEUE-013"}
```

A person or a CI job makes the same run with a command, which needs no service and writes the same fields as one JSON object. The options after `--focus` are those `weft report` takes. This project needs them because its `weft.toml` is below its root and states no `[model]` table:

```sh
weft intent run verification-task fprime-capture --focus SVC-COMQUEUE-013 \
  --root . --configuration models/fprime-comccsds/weft.toml \
  --sources "models/fprime-comccsds/*.sysml" --profile
```

The run takes these steps:

1. Weft derives every recorded ref, reads every configured source, and builds all the holons. It finds the focus element in the model at the selected ref.
2. It creates an empty **working holon** for this run. The working holon's boundary is a copy of the intent's shape graph in which the focus shape targets SVC-COMQUEUE-013.
3. It picks the templates that apply to `fprime-capture`: the one that reads that ref's version holon, and those that read the source holons paired with that ref or with no ref. Three of the twelve apply. The nine others read other versions or sources paired with them, which is how the run avoids mixing versions.
4. It traverses the version's template first and the source templates after it. Each query runs on its own input, and its triples are added to the working holon's interior.
5. It validates the working holon's membrane. The joined triples are the data, and the intent's shape is the check.
6. If the report has no Violation, it collects the **content**, the triples that the shape's paths reach from the focus element.
7. It removes the working holon. The other holons are unchanged.

```text
  tag/fprime-capture                 --requirement.rq----+
  source/dictionary-fa2fe56          --dictionary.rq-----+--> WORKING HOLON
  source/test-inventory-fbdc473-     --test-inventory.rq-+      interior: joined triples
         fprime-capture                                         boundary: shape.ttl, targeted
                                                                |
                                                        validate the membrane
                                                          |              |
                                                     no Violation     Violation
                                                       content         findings
```

#### A run that passes returns the facts

The run above, made with the tool, returned this, with the two Turtle texts left out:

```json
{
  "intent": "verification-task",
  "origin": "shipped",
  "ref": "refs/tags/fprime-capture",
  "commit": "ddb32e50a9eb3e6d3bdd36fbb1250ba5d5bd2e5c",
  "focus": "https://example.org/weft/fprime-comccsds/requirement/SVC-COMQUEUE-013",
  "agent": {
    "iri": "https://example.org/weft/fprime-comccsds/agent/example-agent%2F1%2E0",
    "name": "example-agent",
    "version": "1.0"
  },
  "passed": true,
  "health": "intact",
  "findings": [],
  "content": "…",
  "provenance": "…",
  "denial": null
}
```

The content holds the requirement with its text and method, its claim, the component, the component's eleven dictionary entries, and the names of its 26 existing tests. Four of the entries are the drop counts the requirement asks for. An excerpt:

```turtle
<requirement/SVC-COMQUEUE-013> a proj:Requirement ;
    proj:shortName "SVC-COMQUEUE-013" ;
    proj:text "`Svc::ComQueue` shall report cumulative, per-port message drops …" ;
    proj:verificationMethod proj:test .

<element/0b00986b-8fc4-510a-932a-812e8d4c7311> a proj:Component ;
    proj:qualifiedName "ComCcsds::comQueue" ;
    proj:shortName "ComCcsds.comQueue" .

<dictionary/telemetry/ComCcsds%2EcomQueue%2EcomIngressDropped> a dict:TelemetryChannel ;
    dict:definedBy <element/0b00986b-8fc4-510a-932a-812e8d4c7311> ;
    dict:name "ComCcsds.comQueue.comIngressDropped" .

<test/Nominal%2EFlush> tst:name "Nominal.Flush" .
```

The dictionary of `fprime-capture` also holds entries of other components, such as `ComCcsds.apidManager.UnexpectedSequenceCount`. They were in the working holon and are not in the content, because no path reaches them from SVC-COMQUEUE-013.

The **provenance** is a record, in the W3C vocabulary PROV-O, of what the run read. It names the agent, each template used, the working holon's sources, and the commit behind each one:

```turtle
<urn:prov:traversal:925a1847ffde> a prov:Activity ;
    prov:used <holon/model/template/verification-task/source/dictionary-fa2fe56> ,
        <holon/source/dictionary-fa2fe56> ;
    prov:wasAssociatedWith <agent/example-agent%2F1%2E0> .
    # …

<holon/tag/fprime-capture> mdl:refName "refs/tags/fprime-capture" ;
    mdl:commit "ddb32e50a9eb3e6d3bdd36fbb1250ba5d5bd2e5c" .

<holon/source/dictionary-fa2fe56> mdl:sourceCommit "94234847af70b7c414e083cb8ff85dd139d48e5a" .
```

A reader who receives the content later can tell from this record which state of the repository it describes.

#### A run with a missing fact returns findings

The same intent and focus element on `main` fail. The F Prime configuration pairs no dictionary with `main`, so no dictionary template applies. `passed` is `false`, `health` is `compromised`, `content` is `null`, and `findings` has one entry:

```json
{
  "severity": "Violation",
  "shape": "https://example.org/weft/intent/verification-task#EntryShape",
  "focus_node": "https://example.org/weft/fprime-comccsds/requirement/SVC-COMQUEUE-013",
  "path": "^<https://example.org/weft/projection-vocab#requirement>/<https://example.org/weft/projection-vocab#satisfiedBy>/^<https://example.org/weft/dictionary-vocab#definedBy>",
  "message": "The satisfying component defines no dictionary entry."
}
```

The message is the `sh:message` of the property shape, word for word, so the author of an intent writes the text its users will read. The run returns no partial content. A consumer therefore cannot mistake an incomplete collection for a complete one.

#### A closed input ends the run with a denial

A project can decide that an intent must not read one of its sources:

```toml
[intent.verification-task]
closed = ["dictionary-fa2fe56"]
```

The model holon still offers the template, now marked `cga:isTraversable false`. With this setting the run on `fprime-capture` stops when it reaches that template. It validates nothing, so `health` is `null` and `findings` is empty, and it returns a **denial**:

```json
{
  "template": "https://example.org/weft/fprime-comccsds/holon/model/template/verification-task/source/dictionary-fa2fe56",
  "source": "https://example.org/weft/fprime-comccsds/holon/source/dictionary-fa2fe56"
}
```

A denial says that the project closed the input. A finding says that the data is not there. The version holon's input cannot be closed.

Closing an input is guidance and not access control. Anyone with the checkout can open the CSV file.

## What a newcomer must know about 0.0.5

- **`verification-task` needs a dictionary.** It requires an F Prime dictionary entry of the satisfying component, so it fails on every requirement of a project that has no `dictionary` source ([zwelz3/weft#237](https://github.com/zwelz3/weft/issues/237)). The finding is the one shown above for `main`. Such a project can define an intent of its own ([Project intents](#project-intents)).
- **One bad ref stops every run.** A run of an intent derives every recorded ref and is refused when any of them holds no model or does not derive, even if the run names another ref ([zwelz3/weft#232](https://github.com/zwelz3/weft/issues/232)). Removing the ref from `weft.toml`, together with each `[source.<name>]` table that names it, clears it, and so does recording a commit whose model derives.
- **The service is slower than the commands.** On a model of three packages, issue #237 reports that `validate` took about 8 seconds as a service tool and 2 as `weft validate` ([zwelz3/weft#237](https://github.com/zwelz3/weft/issues/237)). The service turns off the toolkit's cache of the standard library by default. Setting the environment variable `SYSMLV2_CACHE_DIR` to a directory when starting the service turns the cache on, and the service then writes cache files to that directory.
- **The vocabulary will move.** Every IRI under `https://example.org/weft/` is a draft until Weft's domain is chosen ([zwelz3/weft#15](https://github.com/zwelz3/weft/issues/15) and [OQ15](OPEN-QUESTIONS.md#oq15-versioning-of-the-projection-vocabulary)). A query or shape written against `proj:`, `dict:`, or `tst:` today will need its prefixes changed.

## Project intents

This section describes project intents, which Weft 0.0.5 adds. Its outputs come from runs on `models/profile-corpus/` made before that release, with the model read at commit `763718d`, so the version they state is `0.0.4`. Decision [0010](decisions/0010-model-holon.md#intents) (Intents, Project intents) and requirements R7.9 to R7.13 of [the specification](SPEC.md#r7-intents) state them. [Defining an intent](guide/project-intents.md) is a tutorial that writes one step by step.

### A project intent is an extension of Weft

A **project intent** is an intent that a project defines in its own repository. It has the definition format shown above and runs the same way. It exists because the facts a team needs are often specific to that team, and an intent about them does not belong in the Weft package.

Project intents are additional extensions of Weft for a project's own validation and not a part of core Weft. The responsibility is divided as follows:

| Weft | The project |
|---|---|
| Reads the definition, checks its form, offers it, lists it, and runs it | Writes the shape and the queries |
| Refuses a definition that breaks a rule, and names the file | Decides whether the intent collects what the task needs |
| Keeps its core commands independent of project intents | Tests the intent and updates it when Weft's vocabulary changes |

`weft check` and `weft validate` give the same result with and without project intents. `weft report` and `weft docs` do so as long as each `[intent.<name>]` table names a shipped intent or an existing directory. They read no file of a definition. A malformed project intent fails `list_intents` and its own runs, and no other run.

### Where the files live and how a project offers them

The `intents` key of the `[project]` table names a directory, as a path from the top level of the repository. The directory holds one directory per intent and one directory `queries`. The profile corpus, a small model of a pump skid in this repository, defines the intent `issue-status`:

```text
models/profile-corpus/intents/
  issue-status/
    intent.toml
    shape.ttl
  queries/
    issues.rq
    tracked-requirement.rq
```

Its `weft.toml` names the directory and offers the intent:

```toml
[project]
base = "https://example.org/weft/profile-corpus/"
repository = "https://github.com/zwelz3/weft"
intents = "models/profile-corpus/intents"

# …

[intent.issue-status]
```

An `[intent.<name>]` table offers a project intent as it does a shipped one and accepts the same `closed` key. A directory that no table names is ignored.

The files are read from the working tree, and git must track each one (`git add` is enough). One definition serves every ref. A run on an old tag applies the working tree's definition to the old model, and its provenance states the commit `HEAD` names and whether the definition's files differ from that commit.

### A worked example

`issue-status` answers a question that `verification-task` does not: what is the state of the issues that track a requirement? A model names those issues in its `TraceLinks` metadata, and an issue snapshot, a CSV file that `weft sync issues` or a project's own script writes, holds their titles and states. This is `issue-status/intent.toml`:

```toml
contract = "0.15.4"
label = "Status of the issues that track a requirement"
focus = "RequirementShape"
version = "tracked-requirement.rq"

[sources]
issues = "issues.rq"
test-inventory = { shipped = "test-inventory.rq" }
```

Two things differ from the shipped file. The `contract` key is explained below. The value `{ shipped = "test-inventory.rq" }` names a query that Weft ships, while a plain string such as `"issues.rq"` names a file in the project's own `queries` directory.

`issues.rq` reads an issue snapshot:

```sparql
PREFIX iss: <https://example.org/weft/issue-vocab#>

CONSTRUCT {
  ?issue a iss:Issue ;
      iss:state ?state ;
      iss:title ?title .
}
WHERE {
  ?issue a iss:Issue ;
      iss:state ?state .
  OPTIONAL { ?issue iss:title ?title }
}
```

`tracked-requirement.rq` reads the version holon in the same way and copies each requirement with its text, the issues its `trackedBy` names, and the tests its `validatedBy` names.

The shape's IRIs are under the project's base. This is the part of `issue-status/shape.ttl` that concerns the issues, with the empty prefix standing for `https://example.org/weft/profile-corpus/intent/issue-status/`:

```turtle
:IssueShape
    a sh:PropertyShape ;
    sh:path oslc_rm:trackedBy ;
    sh:minCount 1 ;
    sh:message "The model names no issue that tracks the requirement." .

:IssueStateShape
    a sh:PropertyShape ;
    sh:path ( oslc_rm:trackedBy iss:state ) ;
    sh:minCount 1 ;
    sh:message "No issue snapshot holds an issue the model names for the requirement." .

:IssueTitleShape
    a sh:PropertyShape ;
    sh:path ( oslc_rm:trackedBy iss:title ) .
```

The three paths start at the requirement. `IssueShape` requires that the model names an issue. `IssueStateShape` requires that a snapshot holds one. `IssueTitleShape` requires nothing and adds the titles to the content. The two required facts come from different inputs, so the messages tell a gap in the model from a gap in the snapshot.

The command runs the intent on the requirement SYS-001:

```console
$ cd models/profile-corpus
$ weft intent run issue-status main --focus SYS-001
{
  "intent": "issue-status",
  "origin": "project",
  "ref": "refs/heads/main",
  "commit": "763718d9a92fff4c6d5ba670776de5f6d3178c49",
  "focus": "https://example.org/weft/profile-corpus/requirement/SYS-001",
  "agent": {
    "iri": "https://example.org/weft/profile-corpus/agent/weft%2F0%2E0%2E4",
    "name": "weft",
    "version": "0.0.4"
  },
  "passed": true,
  "health": "intact",
  "findings": [],
  "content": "…",
  "provenance": "…",
  "denial": null
}
```

The content joins the model to the snapshot and to the test inventory:

```turtle
@base <https://example.org/weft/profile-corpus/> .

<requirement/SYS-001> a proj:Requirement ;
    oslc_rm:trackedBy <https://github.com/zwelz3/weft/issues/21> ;
    oslc_rm:validatedBy <test/pump%2Etest_mass%2Etest_dry_mass> ,
        <test/pump%2Etest_mass%2Etest_wet_mass> ;
    proj:text "The pump shall have a mass of no more than 40 kg. " .

<https://github.com/zwelz3/weft/issues/21> iss:state "closed" ;
    iss:title "Write the Weft profile package and alignment file" .

<test/pump%2Etest_mass%2Etest_dry_mass> tst:name "pump.test_mass.test_dry_mass" .

<test/pump%2Etest_mass%2Etest_wet_mass> tst:name "pump.test_mass.test_wet_mass" .
```

The provenance of a project intent's run says which definition was applied:

```turtle
<intent/issue-status> mdl:definitionHeadNamesCommit true ;
    mdl:definitionHead "…" ;
    mdl:definitionDiffersFromHead false .
```

The model names no issue for SYS-003, so a run on it has two Violations and no content. These are the two paths and messages:

| Path | Message |
|---|---|
| `<http://open-services.net/ns/rm#trackedBy>` | The model names no issue that tracks the requirement. |
| `<http://open-services.net/ns/rm#trackedBy>/<https://example.org/weft/issue-vocab#state>` | No issue snapshot holds an issue the model names for the requirement. |

### The rules a definition must meet

Weft checks these rules when it reads the definition, and refuses the intent with a message that names the file.

**Its IRIs are the project's.** The shape graph is `{project base}intent/{name}`, and every shape is under `{project base}intent/{name}/`. The project writes these IRIs in `shape.ttl`. A shipped intent uses Weft's namespace and a `#` instead. Copying a shipped `shape.ttl` therefore means changing its IRIs.

**Its name is free.** A project intent does not have the name of a shipped intent, and it is not named `queries`.

**Its form is a shipped intent's.** The grammar for shapes and the rules for query files are the ones described above.

**Its queries produce what its shape requires.** For each property shape at Violation severity, every property in its path appears in the CONSTRUCT part of one of the intent's queries. An IRI required by `sh:hasValue` appears there too, as a value of the path's last step. A variable in the property position does not count. This term check catches a query that forgot a property. It cannot prove that the triples join up, so a definition can pass it and still fail on every element.

**Its queries read only the run's inputs.** A query with a `FROM` clause, a `FROM NAMED` clause, or a `SERVICE` pattern is refused, because each makes the SPARQL engine load data from elsewhere, possibly over the network. This rule applies to shipped intents as well.

**It states the graph contract it was written for.** [The graph contract](graph-contract.md) defines every property a query can name, and it has a version of its own. The `contract` key gives the version the author wrote against. Weft reads the intent when the installed contract has the same first two numbers and the stated third number is not later than the installed one. An intent that states `0.15.4` is read under 0.15.5 and refused under 0.16.0. The rule for a contract at 1.0 or later is not set. The refusal is a prompt to read the contract's "Changes from" entries, update the files, and state the new version. A shipped intent has no such key.

A problem with a project's own intents never stops a run of an intent Weft ships, nor `weft check` or `weft validate`. `list_intents` and a run of a project intent also check `weft.toml`: they refuse an `intents` value that names no directory, a table that names no intent, and a table whose name a shipped intent and a directory of the project share. None of these refuses a run of a shipped intent, and a shared name does not refuse `weft report` or `weft docs`. These two commands do refuse a table that names neither a shipped intent nor a directory, which is how a misspelled name is found. A project without the `intents` key has no intents of its own, so there such a table refuses every run too, as in Weft 0.0.4.

### What Weft does and does not promise

Weft promises the mechanics. A well-formed definition is offered, listed, and run as a shipped one is, and the outputs of `list_intents` and of a run have a field `origin` that says `shipped` or `project`.

Weft does not promise that the definition keeps working across releases without attention, because the vocabulary its queries name is still a draft. A project with intents pins the Weft release it installs.

A project intent reads only what Weft's adapters produce. A project adds no adapter of its own.

### Testing a project intent

`weft intent run` needs no running service, so a CI job can call it. It exits with 0 when the run passes and with 1 when the run has a Violation or is denied. When the run cannot start, the command exits with 1, writes nothing to standard output, and writes the reason to standard error:

```console
$ weft intent run issue-status main --focus SYS-099
weft: 'SYS-099' is not the declared short name or qualified name of an element of refs/heads/main, nor the IRI of one
```

A test suite can make the same run from Python:

```python
from pathlib import Path

from weft.runner import run_in_checkout

run = run_in_checkout(Path("models/profile-corpus"), "issue-status", "main", "SYS-001")
assert run.content is not None, run.findings
```

Both read the model at a recorded ref and the definition from the working tree. A project that keeps a small model for this test therefore commits the model and records its ref.

Two runs test a definition better than one. An element known to have every required fact shows that the shape can be satisfied, which the term check does not. An element that lacks one shows that the message names the right gap.

## Glossary

Each term links to the section of this page that explains it. The second column names where the term is defined.

| Term | Defined in |
|---|---|
| [Adapter](#the-holons-weft-builds-from-a-repository) | [Graph contract, Adapters](graph-contract.md#adapters) |
| [Boundary](#the-four-layers-say-what-each-graph-is-for) | holonic, `cga:hasBoundary` |
| [Capability](#the-model-holon-describes-the-project-and-offers-its-intents) | holonic, `cga:Capability` |
| [Content](#a-run-fills-a-temporary-holon-and-checks-it) | [Decision 0010](decisions/0010-model-holon.md#built-and-deferred) |
| [Context](#the-four-layers-say-what-each-graph-is-for) | holonic, `cga:hasContext` |
| [Denial](#a-run-fills-a-temporary-holon-and-checks-it) | [Decision 0010](decisions/0010-model-holon.md#guidance-not-enforcement) |
| [Finding](#a-run-fills-a-temporary-holon-and-checks-it) | [Decision 0017](decisions/0017-mcp-service.md) |
| [Focus element](#intents) | [Graph contract, Intents](graph-contract.md#intents) |
| [Health](#the-membrane-is-the-boundarys-shapes-applied-to-the-interior) | holonic, `cga:MembraneHealth` |
| [Holon](#a-holon-is-a-named-thing-with-its-own-graphs) | holonic, `cga:Holon` |
| [Icon portal](#portals-templates-and-membership-connect-holons) | holonic, `cga:IconPortal` |
| [Intent](#intents) | [Decision 0010](decisions/0010-model-holon.md#intents) |
| [Interior](#the-four-layers-say-what-each-graph-is-for) | holonic, `cga:hasInterior` |
| [Membership](#portals-templates-and-membership-connect-holons) | holonic, `cga:memberOf` |
| [Membrane](#the-membrane-is-the-boundarys-shapes-applied-to-the-interior) | holonic, `cga:BoundaryRole` |
| [Model holon](#the-model-holon-describes-the-project-and-offers-its-intents) | [Decision 0010](decisions/0010-model-holon.md#the-model-and-its-holon) |
| [Normative graph](#a-version-holon-holds-one-ref-four-ways) | [Graph contract](graph-contract.md#element-mapping-from-toolkit-json) |
| [Portal template](#portals-templates-and-membership-connect-holons) | holonic, `cga:PortalTemplate` |
| [Project intent](#a-project-intent-is-an-extension-of-weft) | [Decision 0010](decisions/0010-model-holon.md#intents) |
| [Projection](#the-four-layers-say-what-each-graph-is-for) | holonic, `cga:hasProjection`; its terms in the [graph contract](graph-contract.md#projection-vocabulary) |
| [Provenance](#a-run-fills-a-temporary-holon-and-checks-it) | [Graph contract, Intents](graph-contract.md#intents) |
| [Recorded ref](#the-holons-weft-builds-from-a-repository) | [Graph contract, Configuration](graph-contract.md#configuration) |
| [Registry](#a-holon-is-a-named-thing-with-its-own-graphs) | holonic, `urn:holarchy:registry` |
| [Source holon](#a-source-holon-holds-one-data-file) | [Graph contract, Holons](graph-contract.md#holons) |
| [Traverse](#portals-templates-and-membership-connect-holons) | holonic, `traverse_template` |
| [Version holon](#a-version-holon-holds-one-ref-four-ways) | [Graph contract, Holons](graph-contract.md#holons) |
| [Working holon](#a-run-fills-a-temporary-holon-and-checks-it) | [Decision 0010](decisions/0010-model-holon.md#intents) |
