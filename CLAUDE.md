# Fairscape Interpreter

This project provides Claude Code agents that interpret RO-Crates by traversing their provenance graphs backward from outputs and generating natural-language narratives explaining what happened at each step.

## RO-Crate Structure Reference

An RO-Crate is a JSON-LD metadata file (`ro-crate-metadata.json`) with two top-level keys:

- **`@context`**: Namespace definitions (`schema.org`, `EVI`, `prov`)
- **`@graph`**: Array of all entities in the crate

### Entity Types and Key Fields

**Root Crate Element** (`@type` contains `"https://w3id.org/EVI#ROCrate"`):
- `@id`: ARK identifier for the crate
- `name`, `description`, `author`, `keywords`, `version`, `datePublished`
- `EVI:outputs`: List of `{"@id": "ark:..."}` pointing to final output entities
- `hasPart`: List of `{"@id": "ark:..."}` referencing all entities in the crate
- `license`, `associatedPublication`, `publisher`, `funder`, `contactEmail`

**Dataset** (`@type` contains `"https://w3id.org/EVI#Dataset"`):
- `@id`, `name`, `description`, `author`, `version`
- `format`: File extension (e.g., `.csv`, `.png`, `.parquet`)
- `contentUrl`: Path to the actual file (relative to crate directory)
- `keywords`, `datePublished`
- `generatedBy` / `prov:wasGeneratedBy`: List of `{"@id": "ark:..."}` → Computation(s) that produced this dataset
- `usedByComputation`: List of `{"@id": "ark:..."}` → Computation(s) that consume this dataset
- `derivedFrom` / `prov:wasDerivedFrom`: Lineage references
- `evi:Schema`: Optional schema reference

**Software** (`@type` contains `"https://w3id.org/EVI#Software"`):
- `@id`, `name`, `description`, `author`, `version`
- `format`: File extension (e.g., `.py`, `.R`)
- `contentUrl`: Path to the source code file (relative to crate directory)
- `dateModified`

**Computation** (`@type` contains `"https://w3id.org/EVI#Computation"`):
- `@id`, `name`, `description`
- `command`: Shell command executed (e.g., `"python 01_generate_data.py"`)
- `dateCreated`, `runBy`
- `usedSoftware`: List of `{"@id": "ark:..."}` → Software used
- `usedDataset`: List of `{"@id": "ark:..."}` → Input datasets consumed
- `usedMLModel`: List of `{"@id": "ark:..."}` → ML models used
- `generated`: List of `{"@id": "ark:..."}` → Output datasets produced
- `prov:used`: Aggregated list of all inputs (software + datasets + models)
- `prov:wasAssociatedWith`: Who/what ran it

**MLModel** (`@type` contains `"https://w3id.org/EVI#MLModel"`):
- `@id`, `name`, `description`, `author`, `version`
- `format`, `contentUrl`
- `modelTask`, `modelArchitecture`
- `trainedOn`: Training dataset references
- `generatedBy`, `derivedFrom`

**Experiment** (`@type` contains `"https://w3id.org/EVI#Experiment"`):
- `@id`, `name`, `description`
- `experimentType`, `runBy`, `datePerformed`, `protocol`
- `usedInstrument`, `usedSample`, `usedTreatment`, `usedStain`

**Annotation** (`@type` contains `"https://w3id.org/EVI#Annotation"`):
- `@id`, `name`, `description`
- `createdBy`, `dateCreated`
- `usedDataset`, `generated`

**Schema** (`@type` is `"evi:Schema"`):
- `@id`, `name`, `description`
- `properties`: Column/field definitions with types

### Identifier Pattern

All entities use ARK identifiers: `ark:NAAN/entity-type-description`

Cross-references between entities use `{"@id": "ark:..."}` objects.

## Core Traversal Algorithm

This is the backward provenance traversal that all interpreter agents follow:

```
1. READ the specified metadata file (e.g. condensed-metadata.json, ro-crate-metadata.json, or whichever file is provided). If no file is explicitly specified, default to ro-crate-metadata.json in the crate directory.
2. BUILD INDEX: Create a lookup map { node["@id"] → node } for every node in @graph
3. FIND ROOT: Locate the node whose @type list contains "ROCrate" or "https://w3id.org/EVI#ROCrate"
4. GET OUTPUTS: Extract the EVI:outputs list from the root node
5. INITIALIZE: visited = empty set, explanations = empty list
6. FOR EACH output reference in EVI:outputs:
   CALL trace_backward(output_ref["@id"])

FUNCTION trace_backward(entity_id):
   a. If entity_id is in visited → SKIP (prevents cycles)
   b. Add entity_id to visited
   c. Look up entity in index
   d. COLLECT METADATA: name, description, format, contentUrl, keywords, datePublished, etc.
   e. INSPECT CONTENT (based on format):
      - Image formats (.png, .jpg, .jpeg, .gif, .svg, .tiff, .bmp):
        → Read the image file using the Read tool
        → Describe what you see
      - Source code formats (.py, .R, .sh, .pl, .java, .scala, .jl, .m, .cpp):
        → Read the source code file
        → Summarize what the code does
      - Data formats (.csv, .tsv, .parquet, .h5, .hdf5, .xlsx):
        → Do NOT read the file
        → Use only the metadata (name, description, keywords, format)
      - ro-crate-metadata.json:
        → Already read at step 1
   f. FIND GENERATING COMPUTATION:
      - Check entity's "generatedBy" field (may be a list or single object)
      - Also check "prov:wasGeneratedBy" field
      - For each computation @id found, look it up in the index
   g. FOR EACH COMPUTATION found:
      - Record: name, description, command, dateCreated, runBy
      - FOR EACH entry in usedSoftware:
        → Look up Software in index
        → Read source code at contentUrl (resolve path relative to crate dir)
        → Summarize what the code does
      - FOR EACH entry in usedDataset:
        → RECURSE: call trace_backward(dataset_id)
      - FOR EACH entry in usedMLModel:
        → Look up MLModel in index, record metadata
   h. Record explanation for this entity at current depth
   i. STOP RECURSION when:
      - Entity has no generatedBy / prov:wasGeneratedBy
      - Or the generating computation has empty usedDataset

7. REVERSE explanations into forward-chronological order (leaf → output)
8. WRITE the narrative report
```

## Path Resolution Rules

Resolve `contentUrl` values relative to the RO-Crate directory:

| contentUrl Pattern | Resolution |
|---|---|
| Relative path (e.g., `01_generate_data.py`) | `{crate_dir}/{contentUrl}` |
| Relative with subdirectory (e.g., `data/file.csv`) | `{crate_dir}/{contentUrl}` |
| `file:///` prefix | Strip `file:///`, resolve relative to crate dir |
| HTTP/HTTPS URL | Note the URL in the report, do not fetch |
| `Embargoed` | Note as "source code/data not available" |

## File Reading Rules

| Category | Extensions | Action |
|----------|-----------|--------|
| Source code | `.py`, `.R`, `.sh`, `.pl`, `.java`, `.scala`, `.jl`, `.m`, `.cpp`, `.go`, `.rs` | Read with Read tool, summarize |
| Images | `.png`, `.jpg`, `.jpeg`, `.gif`, `.svg`, `.tiff`, `.bmp` | Read with Read tool, describe visually |
| Data files | `.csv`, `.tsv`, `.parquet`, `.h5`, `.hdf5`, `.xlsx`, `.json` (non-metadata) | Do NOT read -- use metadata only |
| RO-Crate metadata | `ro-crate-metadata.json` | Always read |

## Large Crate Handling

- If `@graph` has more than 50 entities, first produce a summary table of all entities (id, type, name) before beginning the traversal
- If a source code file exceeds 500 lines, read only the first 100 lines and search for the main entry point or key function definitions
- For crates with many parallel branches, summarize each branch concisely

## Output Format Template

All interpreter agents produce a markdown report following this structure:

```markdown
# RO-Crate Interpretation: {crate name}

## Overview
{1-2 paragraph high-level summary of the entire workflow: what it does, what it produces,
and the key steps involved}

## Crate Metadata
| Field | Value |
|-------|-------|
| **Name** | {name} |
| **Description** | {description} |
| **Author** | {author} |
| **Keywords** | {keywords joined by comma} |
| **Version** | {version} |
| **License** | {license} |
| **Date Published** | {datePublished} |
| **Total Entities** | {count of hasPart} |

## Provenance Chain

### Output: {output dataset name}
- **ID:** {output @id}
- **Format:** {format}
- **File:** {contentUrl}
- **Description:** {description from metadata}
- **Visual Inspection:** {if image: description of what you see}

#### Step N: {computation name}
- **Command:** `{command}`
- **Date:** {dateCreated}
- **Run By:** {runBy}
- **What it does:** {description + your analysis}

**Software: {software name}**
- **File:** {contentUrl}
- **Code Summary:** {your analysis of the source code}

**Input: {dataset name}**
- **Format:** {format}
- **Description:** {description from metadata}
{if this dataset was generated by another computation, show that step next}

... {continue for each step in the chain, numbered in reverse chronological order}

### Origin Data
{List the leaf-node datasets -- raw inputs with no generatedBy. These are where the
pipeline begins.}

## Narrative Summary
{A coherent, forward-chronological story of the entire pipeline. Start from the origin
data, walk through each transformation step, and end with the final output. Written
as if explaining to a colleague. Include what each step does, why it was done, and
how the data transforms.}
```

## Condensed Crate Handling

Some RO-Crates are preprocessed by `condense_crate.py` to collapse repetitive provenance. A crate with 1,847 mass-spec files that all went through the same processing pipeline gets condensed into a single DatasetGroup node plus one representative example.

**How to detect:** Check the root crate element for `evi:condensed: true`.

**DatasetGroup nodes** (`@type` contains `"https://w3id.org/EVI#DatasetGroup"`):
- `evi:memberCount`: How many datasets were collapsed (e.g., 1847)
- `evi:representativeDataset`: `{"@id": "ark:..."}` → the one dataset kept with full provenance
- `evi:commonFormat`: Shared file format (e.g., `.mzML`)
- `evi:commonSoftware`: Software @ids shared by all members' generating computations
- `evi:condensationNote` (on root): Human-readable summary of what was condensed
- `evi:memberIds`: Full list of all collapsed @ids

**When you encounter a DatasetGroup during traversal:**

1. Report the count and format: "This step consumed 1,847 processed mass spectrometry files (`.mzML` format)"
2. Note the common software: "All were processed by `preprocess.py`"
3. State that you are tracing one representative: "Tracing one representative example to illustrate the shared pipeline:"
4. Follow `evi:representativeDataset` → look up that dataset and trace its full backward provenance chain as normal
5. After tracing, summarize: "All [count] files went through this same processing chain"

**Do NOT** attempt to list or trace all member datasets individually. The whole point of condensation is to avoid that.

## Persona System

Each persona agent uses the same traversal algorithm but adjusts:

1. **Vocabulary and tone** -- technical vs. plain language vs. domain-specific
2. **Depth of code analysis** -- line-by-line vs. high-level summary
3. **Focus areas** -- what aspects of each step to emphasize
4. **Additional assessments** -- domain-specific evaluations layered onto the narrative
5. **Output length** -- detailed vs. concise

The persona instructions are defined in each agent's `.md` file and override the default narrative voice from the main `interpret-rocrate` agent.
