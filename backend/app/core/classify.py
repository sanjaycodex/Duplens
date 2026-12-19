"""Cluster classification and exact sub-group helpers."""

from __future__ import annotations

from collections import defaultdict
from typing import Any


def compute_sub_groups(members: list[dict[str, Any]]) -> list[list[str]]:
    """Group cluster members into lists of byte-identical files (same SHA-256).

    Members without a SHA-256 digest are placed in their own singleton group.
    Groups are ordered largest-first, then alphabetically by first filename.
    """
    by_digest: dict[str, list[str]] = defaultdict(list)
    unknown_groups: list[list[str]] = []

    for member in members:
        name = str(member.get("filename") or member.get("path") or member.get("id"))
        digest = member.get("sha256")
        if digest:
            by_digest[digest].append(name)
        else:
            unknown_groups.append([name])

    groups = [sorted(names) for names in by_digest.values()] + unknown_groups
    groups.sort(key=lambda g: (-len(g), g[0]))
    return groups


def classify_cluster(members: list[dict[str, Any]]) -> str:
    """Classify a duplicate cluster as ``"exact"``, ``"near-duplicate"``, or ``"mixed"``.

    - ``"exact"``: all members share a single non-empty SHA-256 digest.
    - ``"mixed"``: at least one byte-identical pair exists AND at least two
      distinct SHA-256 digests are present.
    - ``"near-duplicate"``: no byte-identical pairs exist inside the cluster.
    """
    if not members:
        return "near-duplicate"

    digests = [member.get("sha256") for member in members]
    all_have_digest = all(bool(d) for d in digests)
    unique_digests = {d for d in digests if d}

    if all_have_digest and len(unique_digests) == 1:
        return "exact"

    has_exact_pair = any(
        len(group) >= 2 for group in compute_sub_groups(members)
    )
    if has_exact_pair:
        return "mixed"
    return "near-duplicate"
