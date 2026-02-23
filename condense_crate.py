#!/usr/bin/env python3
"""
condense_crate.py -- RO-Crate Graph Condensation for Interpretation

Reads an RO-Crate's ro-crate-metadata.json and produces a condensed version
that collapses repetitive provenance chains. Datasets that went through the
same software pipeline are grouped into DatasetGroup summary nodes, with one
representative kept for full provenance tracing.

Similarity is determined by structure and software, not by data content.

Usage:
    python condense_crate.py <crate_dir> [--threshold 5] [--output condensed-metadata.json]
"""

import json
import argparse
from pathlib import Path
from collections import defaultdict
from datetime import date


# ---------------------------------------------------------------------------
# Type detection helpers (operate on raw JSON dicts)
# ---------------------------------------------------------------------------

EVI_TYPES = {
    "Dataset", "Software", "MLModel", "Computation", "Annotation",
    "Experiment", "ROCrate", "CreativeWork", "Schema",
}


def get_evi_type(node: dict) -> str | None:
    """Extract the primary EVI type from a node's @type field."""
    raw = node.get("@type", [])
    if isinstance(raw, str):
        raw = [raw]
    for t in raw:
        short = t.split("#")[-1] if "#" in t else t.split(":")[-1] if ":" in t else t
        if short in EVI_TYPES:
            return short
    return None


def is_dataset(node: dict) -> bool:
    return get_evi_type(node) == "Dataset"


def is_computation(node: dict) -> bool:
    return get_evi_type(node) == "Computation"


def is_software(node: dict) -> bool:
    return get_evi_type(node) == "Software"


def is_rocrate_root(node: dict) -> bool:
    return get_evi_type(node) == "ROCrate"


# ---------------------------------------------------------------------------
# Reference helpers
# ---------------------------------------------------------------------------

def get_id_list(node: dict, *fields) -> list[str]:
    """Extract a list of @id strings from one or more reference fields."""
    ids = []
    for field in fields:
        val = node.get(field, [])
        if val is None:
            continue
        if isinstance(val, dict):
            val = [val]
        if isinstance(val, list):
            for item in val:
                if isinstance(item, dict) and "@id" in item:
                    ids.append(item["@id"])
                elif isinstance(item, str):
                    ids.append(item)
    return ids


def get_generatedby_ids(dataset: dict) -> list[str]:
    """Get the @ids of computations that generated this dataset."""
    return get_id_list(dataset, "generatedBy", "prov:wasGeneratedBy")


def make_id_ref(entity_id: str) -> dict:
    """Create a {"@id": ...} reference."""
    return {"@id": entity_id}


# ---------------------------------------------------------------------------
# Provenance Signature
# ---------------------------------------------------------------------------

def compute_provenance_signature(
    dataset_id: str,
    index: dict[str, dict],
    cache: dict[str, tuple],
) -> tuple:
    """
    Compute a hashable signature for a dataset's provenance structure.

    Two datasets with the same signature went through identical software
    pipelines, regardless of which specific data/computation instances
    were involved.

    The signature is a recursive tuple:
        (format, ((software_ids, (input_signatures, ...)), ...))

    Leaf nodes (no generatedBy) produce: (format, None)
    """
    if dataset_id in cache:
        return cache[dataset_id]

    dataset = index.get(dataset_id)
    if dataset is None:
        sig = ("unknown", None)
        cache[dataset_id] = sig
        return sig

    fmt = dataset.get("format", "unknown")

    gen_comp_ids = get_generatedby_ids(dataset)

    if not gen_comp_ids:
        sig = (fmt, None)
    else:
        comp_sigs = []
        for comp_id in sorted(gen_comp_ids):
            comp = index.get(comp_id)
            if comp is None:
                comp_sigs.append(((), ()))
                continue

            # Software @ids define structural identity
            sw_ids = tuple(sorted(get_id_list(comp, "usedSoftware")))

            # Recursively signature the input datasets
            input_dataset_ids = get_id_list(comp, "usedDataset")
            input_sigs = tuple(sorted(
                compute_provenance_signature(ds_id, index, cache)
                for ds_id in input_dataset_ids
            ))

            comp_sigs.append((sw_ids, input_sigs))

        sig = (fmt, tuple(sorted(comp_sigs)))

    cache[dataset_id] = sig
    return sig


# ---------------------------------------------------------------------------
# Grouping
# ---------------------------------------------------------------------------

def find_groups(
    index: dict[str, dict],
    threshold: int,
) -> list[dict]:
    """
    Find groups of sibling datasets that share provenance signatures.

    Returns a list of group descriptors:
    {
        "consuming_comp_id": str,      # the computation that uses these datasets
        "signature": tuple,            # the shared provenance signature
        "member_ids": [str, ...],      # @ids of grouped datasets
        "representative_id": str,      # the one we keep
    }
    """
    sig_cache: dict[str, tuple] = {}
    groups = []

    for node_id, node in index.items():
        if not is_computation(node):
            continue

        input_ids = get_id_list(node, "usedDataset")
        if len(input_ids) <= threshold:
            continue

        # Group inputs by signature
        sig_to_ids: dict[tuple, list[str]] = defaultdict(list)
        for ds_id in input_ids:
            sig = compute_provenance_signature(ds_id, index, sig_cache)
            sig_to_ids[sig].append(ds_id)

        for sig, member_ids in sig_to_ids.items():
            if len(member_ids) > threshold:
                representative = sorted(member_ids)[0]
                groups.append({
                    "consuming_comp_id": node_id,
                    "signature": sig,
                    "member_ids": member_ids,
                    "representative_id": representative,
                })

    return groups


# ---------------------------------------------------------------------------
# Collect entities to remove
# ---------------------------------------------------------------------------

def collect_backward_chain_ids(dataset_id: str, index: dict[str, dict]) -> set[str]:
    """
    Collect all entity @ids in the backward provenance chain of a dataset.

    Follows all provenance relationships backwards:
    - Dataset → generatedBy → Computation/Experiment
    - Computation → usedDataset, usedSoftware, usedMLModel
    - Experiment → usedSample, usedInstrument, usedTreatment, usedStain
    - Recursively follows input datasets' chains
    """
    visited = set()
    stack = [dataset_id]

    while stack:
        current_id = stack.pop()
        if current_id in visited:
            continue
        visited.add(current_id)

        node = index.get(current_id)
        if node is None:
            continue

        if is_dataset(node):
            for comp_id in get_generatedby_ids(node):
                stack.append(comp_id)
            # Follow schema references
            for schema_id in get_id_list(node, "evi:Schema"):
                stack.append(schema_id)

        if is_computation(node):
            for ref_id in get_id_list(node, "usedDataset", "usedSoftware",
                                      "usedMLModel"):
                stack.append(ref_id)

        # Experiments also generate datasets and reference samples/instruments
        if get_evi_type(node) == "Experiment":
            for ref_id in get_id_list(node, "usedSample", "usedInstrument",
                                      "usedTreatment", "usedStain"):
                stack.append(ref_id)

    return visited


def find_entities_to_remove(
    groups: list[dict],
    index: dict[str, dict],
) -> set[str]:
    """
    Determine which entities should be removed from the graph.

    Strategy: keep ONLY what is in the representative's provenance path
    (plus the consuming computation, structural nodes like the root/descriptor,
    and software). Everything else is removed.
    """
    # Collect everything we must keep:
    keep_ids: set[str] = set()

    # 1. Representative backward chains
    for group in groups:
        chain = collect_backward_chain_ids(group["representative_id"], index)
        keep_ids.update(chain)
        # Keep the consuming computation itself
        keep_ids.add(group["consuming_comp_id"])

    # 2. The consuming computation's outputs (the final datasets it generated)
    for group in groups:
        comp = index.get(group["consuming_comp_id"])
        if comp:
            for out_id in get_id_list(comp, "generated"):
                keep_ids.add(out_id)
                # Also keep schemas referenced by output datasets
                out_node = index.get(out_id)
                if out_node:
                    for schema_id in get_id_list(out_node, "evi:Schema"):
                        keep_ids.add(schema_id)

    # 3. All software (shared across pipelines)
    for nid, n in index.items():
        if is_software(n):
            keep_ids.add(nid)

    # 4. Structural nodes: root crate, file descriptor (ro-crate-metadata.json)
    for nid, n in index.items():
        if is_rocrate_root(n):
            keep_ids.add(nid)
        if nid == "ro-crate-metadata.json":
            keep_ids.add(nid)

    # Everything not in keep_ids gets removed
    to_remove = set()
    for nid in index:
        if nid not in keep_ids:
            to_remove.add(nid)

    return to_remove


# ---------------------------------------------------------------------------
# Build condensed graph
# ---------------------------------------------------------------------------

def create_dataset_group_node(
    group: dict,
    index: dict[str, dict],
) -> dict:
    """Create a DatasetGroup summary node for a group of similar datasets."""
    representative = index[group["representative_id"]]
    member_ids = group["member_ids"]
    count = len(member_ids)
    sig = group["signature"]

    # Extract common software from the signature
    common_sw_ids = []
    if sig[1]:  # has computation signatures
        for comp_sig in sig[1]:
            sw_ids, _ = comp_sig
            common_sw_ids.extend(sw_ids)
    common_sw_ids = sorted(set(common_sw_ids))

    fmt = sig[0]

    # Generate a group @id based on the consuming computation
    consuming_comp = index.get(group["consuming_comp_id"], {})
    comp_name = consuming_comp.get("name", "unknown").lower().replace(" ", "-")
    group_id = f"ark:group/{comp_name}-{fmt.lstrip('.')}-inputs"

    # Build software name list for description
    sw_names = []
    for sw_id in common_sw_ids:
        sw = index.get(sw_id, {})
        sw_names.append(sw.get("name", sw_id))

    description = (
        f"{count} {fmt} files with identical provenance structure."
    )
    if sw_names:
        description += f" All processed by {', '.join(sw_names)}."

    return {
        "@id": group_id,
        "@type": ["prov:Entity", "https://w3id.org/EVI#DatasetGroup"],
        "name": f"{representative.get('name', fmt + ' files')} (and {count - 1} similar)",
        "description": description,
        "format": fmt,
        "evi:memberCount": count,
        "evi:representativeDataset": make_id_ref(group["representative_id"]),
        "evi:commonFormat": fmt,
        "evi:commonSoftware": [make_id_ref(sw_id) for sw_id in common_sw_ids],
        "evi:provenanceSignature": str(sig),
        "evi:memberIds": sorted(member_ids),
    }


def condense_graph(
    graph: list[dict],
    threshold: int,
) -> tuple[list[dict], dict]:
    """
    Condense an RO-Crate @graph by collapsing repetitive provenance.

    Returns (condensed_graph, stats).
    """
    # Build index
    index: dict[str, dict] = {}
    for node in graph:
        node_id = node.get("@id")
        if node_id:
            index[node_id] = node

    original_count = len(graph)

    # Find groups
    groups = find_groups(index, threshold)

    if not groups:
        # Nothing to condense
        stats = {
            "condensed": False,
            "originalEntityCount": original_count,
            "condensedEntityCount": original_count,
            "datasetGroupCount": 0,
            "note": "No repetitive provenance found above threshold.",
        }
        return graph, stats

    # Determine entities to remove
    to_remove = find_entities_to_remove(groups, index)

    # Create group nodes
    group_nodes = []
    # Track which consuming computations need reference updates
    comp_updates: dict[str, list[tuple[list[str], str]]] = defaultdict(list)

    for group in groups:
        group_node = create_dataset_group_node(group, index)
        group_nodes.append(group_node)

        # Record: for this computation, replace these member_ids with group_node @id
        comp_updates[group["consuming_comp_id"]].append(
            (group["member_ids"], group_node["@id"])
        )

    # Build new graph
    new_graph = []
    for node in graph:
        node_id = node.get("@id")

        if node_id in to_remove:
            continue

        # Update consuming computation references
        if node_id in comp_updates:
            node = dict(node)  # shallow copy to avoid mutating original
            for member_ids, group_id in comp_updates[node_id]:
                member_set = set(member_ids)

                # Update usedDataset
                if "usedDataset" in node and node["usedDataset"]:
                    kept = [ref for ref in node["usedDataset"]
                            if ref.get("@id") not in member_set]
                    kept.append(make_id_ref(group_id))
                    node["usedDataset"] = kept

                # Update prov:used
                if "prov:used" in node and node["prov:used"]:
                    kept = [ref for ref in node["prov:used"]
                            if ref.get("@id") not in member_set]
                    kept.append(make_id_ref(group_id))
                    node["prov:used"] = kept

        # Add condensation metadata to root
        if is_rocrate_root(node):
            node = dict(node)
            node["evi:condensed"] = True
            node["evi:condensationThreshold"] = threshold
            node["evi:condensationDate"] = str(date.today())
            node["evi:originalEntityCount"] = original_count
            node["evi:condensedEntityCount"] = (
                original_count - len(to_remove) + len(group_nodes)
            )
            node["evi:datasetGroupCount"] = len(group_nodes)

            total_collapsed = sum(len(g["member_ids"]) - 1 for g in groups)
            node["evi:condensationNote"] = (
                f"Condensed from {original_count} entities to "
                f"{node['evi:condensedEntityCount']}. "
                f"{len(group_nodes)} dataset group(s) created by collapsing "
                f"{total_collapsed} datasets with identical provenance signatures "
                f"(same software chain). Full member lists preserved in evi:memberIds."
            )

            # Update hasPart to remove collapsed and add groups
            if "hasPart" in node and node["hasPart"]:
                kept = [ref for ref in node["hasPart"]
                        if ref.get("@id") not in to_remove]
                for gn in group_nodes:
                    kept.append(make_id_ref(gn["@id"]))
                node["hasPart"] = kept

        new_graph.append(node)

    # Add group nodes
    new_graph.extend(group_nodes)

    condensed_count = len(new_graph)
    stats = {
        "condensed": True,
        "originalEntityCount": original_count,
        "condensedEntityCount": condensed_count,
        "datasetGroupCount": len(group_nodes),
        "entitiesRemoved": len(to_remove),
        "groups": [
            {
                "consumingComputation": g["consuming_comp_id"],
                "memberCount": len(g["member_ids"]),
                "representative": g["representative_id"],
                "format": g["signature"][0],
            }
            for g in groups
        ],
    }

    return new_graph, stats


# ---------------------------------------------------------------------------
# Multi-crate merge
# ---------------------------------------------------------------------------

def merge_additional_crates(
    primary_graph: list[dict],
    additional_paths: list[Path],
) -> list[dict]:
    """
    Merge entities from additional RO-Crates into the primary graph.

    Rules:
    - The primary crate's root node (ROCrate type) is kept as-is.
    - Each additional crate contributes its non-root, non-descriptor entities.
    - Primary wins on any @id collision (additional entities are skipped if
      the @id already exists in the primary graph).
    - The ``ro-crate-metadata.json`` file descriptor from each additional
      crate is always skipped.
    """
    # Build a fast lookup of @ids already present in the primary graph
    primary_ids: set[str] = {node["@id"] for node in primary_graph if "@id" in node}

    merged = list(primary_graph)

    for crate_path in additional_paths:
        metadata_path = crate_path / "ro-crate-metadata.json"
        if not metadata_path.exists():
            print(f"Warning: {metadata_path} not found, skipping")
            continue

        with open(metadata_path) as f:
            crate = json.load(f)

        additional_graph = crate.get("@graph", [])
        added = 0

        for node in additional_graph:
            node_id = node.get("@id")
            if not node_id:
                continue
            # Skip the file descriptor
            if node_id == "ro-crate-metadata.json":
                continue
            # Skip the crate root from the additional crate
            if is_rocrate_root(node):
                continue
            # Skip if already present in primary (primary wins)
            if node_id in primary_ids:
                continue

            merged.append(node)
            primary_ids.add(node_id)
            added += 1

        print(f"  Merged {added} entities from {metadata_path}")

    return merged


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="Condense an RO-Crate by collapsing repetitive provenance chains.",
    )
    parser.add_argument(
        "crate_dir",
        type=Path,
        help="Path to the primary RO-Crate directory containing ro-crate-metadata.json",
    )
    parser.add_argument(
        "--additional-crates",
        nargs="+",
        type=Path,
        metavar="CRATE_DIR",
        default=[],
        help="Additional RO-Crate directories whose entities are merged into the "
             "primary graph before condensation. The primary crate's root stays as "
             "the root; additional roots are skipped.",
    )
    parser.add_argument(
        "--threshold",
        type=int,
        default=5,
        help="Minimum group size to trigger condensation (default: 5)",
    )
    parser.add_argument(
        "--output",
        type=str,
        default="condensed-metadata.json",
        help="Output filename (default: condensed-metadata.json)",
    )
    args = parser.parse_args()

    crate_dir = args.crate_dir.resolve()
    metadata_path = crate_dir / "ro-crate-metadata.json"

    if not metadata_path.exists():
        print(f"Error: {metadata_path} not found")
        return 1

    with open(metadata_path) as f:
        crate = json.load(f)

    context = crate.get("@context", {})
    graph = crate.get("@graph", [])

    print(f"Loaded {len(graph)} entities from {metadata_path}")

    # Merge additional crates if provided
    if args.additional_crates:
        resolved = [p.resolve() for p in args.additional_crates]
        print(f"Merging {len(resolved)} additional crate(s)...")
        graph = merge_additional_crates(graph, resolved)
        print(f"Combined graph: {len(graph)} entities")

    condensed_graph, stats = condense_graph(graph, args.threshold)

    if not stats["condensed"]:
        print(f"Nothing to condense (no groups above threshold of {args.threshold})")
        return 0

    # Write condensed crate
    output_path = crate_dir / args.output
    condensed_crate = {
        "@context": context,
        "@graph": condensed_graph,
    }
    with open(output_path, "w") as f:
        json.dump(condensed_crate, f, indent=2)

    # Report
    print(f"\nCondensation complete:")
    print(f"  Original entities:  {stats['originalEntityCount']}")
    print(f"  Condensed entities: {stats['condensedEntityCount']}")
    print(f"  Entities removed:   {stats['entitiesRemoved']}")
    print(f"  Dataset groups:     {stats['datasetGroupCount']}")
    for g in stats["groups"]:
        print(f"    - {g['memberCount']} {g['format']} files → 1 representative"
              f" (consumed by {g['consumingComputation']})")
    print(f"\nWritten to {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
