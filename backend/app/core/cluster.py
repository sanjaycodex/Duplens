"""Graph-based duplicate and near-duplicate clustering."""

from __future__ import annotations

from itertools import combinations
from typing import Any

import networkx as nx

from app.config import CLUSTER_MODE, DEFAULT_THRESHOLD, DHASH_WEIGHT, HASH_SIZE, PHASH_WEIGHT
from app.core.classify import classify_cluster, compute_sub_groups
from app.core.similarity import compare_records


def _record_key(record: dict[str, Any]) -> str:
    """Return a unique node key for an image record."""
    if record.get("id") is not None:
        return str(record["id"])
    return str(record.get("filename") or record.get("path"))


def _hash_to_int(value: Any) -> int | None:
    """Convert an ImageHash or hex string to an integer for fast bitwise Hamming distance."""
    if value is None:
        return None
    return int(value if isinstance(value, str) else str(value), 16)


def _cap_perceptual(score: float) -> float:
    return round(max(0.0, min(99.0, score)), 2)


def build_similarity_graph(
    records: list[dict[str, Any]],
    threshold: float = DEFAULT_THRESHOLD,
    phash_weight: float = PHASH_WEIGHT,
    dhash_weight: float = DHASH_WEIGHT,
    hash_size: int = HASH_SIZE,
) -> nx.Graph:
    """Build an undirected graph connecting exact and near-duplicate images.

    Nodes are image records keyed by ``filename`` (or ``id`` if provided).
    An edge is added between two nodes when:
      - Their SHA-256 digests match exactly, OR
      - Their combined weighted Hamming distance is strictly under ``threshold``.
    """
    total_weight = phash_weight + dhash_weight
    if total_weight <= 0:
        raise ValueError("Sum of phash_weight and dhash_weight must be positive.")
    norm_p = phash_weight / total_weight
    norm_d = dhash_weight / total_weight
    max_bits = hash_size * hash_size

    graph = nx.Graph()
    prepared: list[tuple[str, str | None, int | None, int | None]] = []
    for record in records:
        key = _record_key(record)
        graph.add_node(key, record=record)
        sha = record.get("sha256")
        p_int = _hash_to_int(record.get("phash") or record.get("phash_hex"))
        d_int = _hash_to_int(record.get("dhash") or record.get("dhash_hex"))
        prepared.append((key, sha, p_int, d_int))

    n = len(prepared)
    for i in range(n):
        key_a, sha_a, pa, da = prepared[i]
        for j in range(i + 1, n):
            key_b, sha_b, pb, db = prepared[j]
            is_exact = bool(sha_a and sha_b and sha_a == sha_b)

            if pa is not None and pb is not None and da is not None and db is not None:
                d_p = (pa ^ pb).bit_count()
                d_d = (da ^ db).bit_count()
                c_dist = norm_p * d_p + norm_d * d_d
                is_near = c_dist < threshold
                if is_exact or is_near:
                    p_sim = _cap_perceptual((1.0 - c_dist / max_bits) * 100.0)
                    score = 100.0 if is_exact else p_sim
                    graph.add_edge(
                        key_a,
                        key_b,
                        exact_match=is_exact,
                        sha256_equal=is_exact,
                        match_method="sha256" if is_exact else "hash",
                        perceptual_similarity=p_sim,
                        phash_distance=d_p,
                        dhash_distance=d_d,
                        combined_distance=round(c_dist, 3),
                        similarity_score=score,
                    )
            elif is_exact:
                graph.add_edge(
                    key_a,
                    key_b,
                    exact_match=True,
                    sha256_equal=True,
                    match_method="sha256",
                    perceptual_similarity=0.0,
                    phash_distance=None,
                    dhash_distance=None,
                    combined_distance=0.0,
                    similarity_score=100.0,
                )

    return graph


def _average_linkage_components(
    records: list[dict[str, Any]],
    threshold: float,
    phash_weight: float,
    dhash_weight: float,
    hash_size: int,
) -> list[set[str]]:
    """Agglomerative average-linkage clustering using combined weighted Hamming distance.

    Merges the pair of clusters with the smallest average inter-cluster distance
    while that average distance is strictly below ``threshold``. Exact SHA-256
    matches are treated as distance 0.0. Incomparable pairs (missing hashes)
    receive distance ``hash_size ** 2`` (max possible) so they never merge.
    """
    total_weight = phash_weight + dhash_weight
    if total_weight <= 0:
        raise ValueError("Sum of phash_weight and dhash_weight must be positive.")
    norm_p = phash_weight / total_weight
    norm_d = dhash_weight / total_weight
    max_dist = float(hash_size * hash_size)

    n = len(records)
    if n == 0:
        return []

    keys: list[str] = []
    prepared: list[tuple[str | None, int | None, int | None]] = []
    for rec in records:
        keys.append(_record_key(rec))
        prepared.append(
            (
                rec.get("sha256"),
                _hash_to_int(rec.get("phash") or rec.get("phash_hex")),
                _hash_to_int(rec.get("dhash") or rec.get("dhash_hex")),
            )
        )

    # Precompute pairwise distances.
    dist: list[list[float]] = [[0.0] * n for _ in range(n)]
    for i in range(n):
        sha_a, pa, da = prepared[i]
        for j in range(i + 1, n):
            sha_b, pb, db = prepared[j]
            if sha_a and sha_b and sha_a == sha_b:
                d = 0.0
            elif pa is not None and pb is not None and da is not None and db is not None:
                d = norm_p * (pa ^ pb).bit_count() + norm_d * (da ^ db).bit_count()
            else:
                d = max_dist
            dist[i][j] = d
            dist[j][i] = d

    # Track active clusters as lists of member indices.
    clusters: dict[int, list[int]] = {i: [i] for i in range(n)}

    # Optimization: average linkage can only merge (A, B) with avg < threshold
    # if at least one pair (a in A, b in B) has dist[a][b] < threshold.
    # Build adjacency of candidate neighbor cluster pairs from edges < threshold.
    candidates: set[tuple[int, int]] = set()
    for i in range(n):
        row = dist[i]
        for j in range(i + 1, n):
            if row[j] < threshold:
                candidates.add((i, j))

    def _avg_dist(c1: list[int], c2: list[int]) -> float:
        total = 0.0
        for a in c1:
            row = dist[a]
            for b in c2:
                total += row[b]
        return total / (len(c1) * len(c2))

    # Maintain neighbor map for fast candidate updates.
    adj: dict[int, set[int]] = {i: set() for i in range(n)}
    for a, b in candidates:
        adj[a].add(b)
        adj[b].add(a)

    cached_avg: dict[tuple[int, int], float] = {
        (a, b): dist[a][b] for a, b in candidates
    }

    while cached_avg:
        best_pair = min(cached_avg, key=cached_avg.__getitem__)
        best_avg = cached_avg[best_pair]
        if best_avg >= threshold:
            break

        ci, cj = best_pair
        merged = clusters[ci] + clusters[cj]
        del clusters[cj]
        clusters[ci] = merged

        # Remove old entries involving ci or cj.
        affected_neighbors = (adj[ci] | adj[cj]) - {ci, cj}
        for nb in adj[ci]:
            k = (ci, nb) if ci < nb else (nb, ci)
            cached_avg.pop(k, None)
            adj[nb].discard(ci)
        for nb in adj[cj]:
            k = (cj, nb) if cj < nb else (nb, cj)
            cached_avg.pop(k, None)
            adj[nb].discard(cj)
        adj[ci].clear()
        adj[cj].clear()

        # Recompute average distance for neighbors of the merged cluster.
        for nb in affected_neighbors:
            if nb not in clusters:
                continue
            avg = _avg_dist(merged, clusters[nb])
            if avg < threshold:
                k = (ci, nb) if ci < nb else (nb, ci)
                cached_avg[k] = avg
                adj[ci].add(nb)
                adj[nb].add(ci)

    return [{keys[i] for i in idxs} for idxs in clusters.values()]


def _weakest_link_info(
    subgraph: nx.Graph,
    record_map: dict[str, dict[str, Any]],
) -> dict[str, Any] | None:
    """Compute bottleneck (MST max-edge) and max direct pair distance for a cluster."""
    if subgraph.number_of_edges() == 0:
        return None

    direct_edges = list(subgraph.edges(data=True))
    max_direct_edge = max(
        direct_edges,
        key=lambda e: e[2].get("combined_distance") if e[2].get("combined_distance") is not None else -1.0,
    )
    max_direct_dist = max_direct_edge[2].get("combined_distance")

    # Compute MST over connected components using combined_distance as weight.
    # For the spanning link that keeps the cluster connected, use the max-weight MST edge.
    weighted_graph = nx.Graph()
    for u, v, data in direct_edges:
        w = data.get("combined_distance")
        weighted_graph.add_edge(u, v, weight=0.0 if w is None else float(w), **data)

    mst_edges: list[tuple[str, str, dict[str, Any]]] = []
    for comp in nx.connected_components(weighted_graph):
        if len(comp) < 2:
            continue
        mst = nx.minimum_spanning_tree(weighted_graph.subgraph(comp), weight="weight")
        mst_edges.extend(mst.edges(data=True))

    if mst_edges:
        bottleneck = max(mst_edges, key=lambda e: float(e[2].get("weight", 0.0)))
    else:
        bottleneck = max_direct_edge

    u, v, bdata = bottleneck
    return {
        "a": record_map[u].get("filename", u),
        "b": record_map[v].get("filename", v),
        "combined_distance": bdata.get("combined_distance"),
        "phash_distance": bdata.get("phash_distance"),
        "dhash_distance": bdata.get("dhash_distance"),
        "max_direct_distance": max_direct_dist,
        "max_direct_a": record_map[max_direct_edge[0]].get("filename", max_direct_edge[0]),
        "max_direct_b": record_map[max_direct_edge[1]].get("filename", max_direct_edge[1]),
    }


def find_clusters(
    records: list[dict[str, Any]],
    threshold: float = DEFAULT_THRESHOLD,
    phash_weight: float = PHASH_WEIGHT,
    dhash_weight: float = DHASH_WEIGHT,
    hash_size: int = HASH_SIZE,
    cluster_mode: str | None = None,
) -> list[dict[str, Any]]:
    """Find duplicate/near-duplicate clusters using ``connected`` or ``average`` linkage.

    Singletons (components of size 1) are excluded. Each cluster includes its
    member records, exact sub-groups, cohesion metrics, pairwise similarity
    scores for all member pairs, and its classification (``"exact"``,
    ``"near-duplicate"``, or ``"mixed"``).
    """
    mode = (cluster_mode or CLUSTER_MODE or "connected").strip().lower()
    if mode not in ("connected", "average"):
        raise ValueError(f"Unsupported cluster_mode '{mode}'. Expected 'connected' or 'average'.")

    graph = build_similarity_graph(
        records,
        threshold=threshold,
        phash_weight=phash_weight,
        dhash_weight=dhash_weight,
        hash_size=hash_size,
    )

    if mode == "average":
        components = _average_linkage_components(
            records,
            threshold=threshold,
            phash_weight=phash_weight,
            dhash_weight=dhash_weight,
            hash_size=hash_size,
        )
    else:
        components = list(nx.connected_components(graph))

    record_map = {_record_key(rec): rec for rec in records}
    clusters: list[dict[str, Any]] = []

    for component in components:
        if len(component) < 2:
            continue

        sorted_keys = sorted(component)
        members = [record_map[key] for key in sorted_keys]
        cluster_type = classify_cluster(members)
        sub_groups = compute_sub_groups(members)
        subgraph = graph.subgraph(sorted_keys)

        pairwise_scores: list[dict[str, Any]] = []
        direct_count = 0
        # For very large chained components (e.g. during high-threshold sweeps),
        # skip expensive all-pairs shortest-path enumeration.
        compute_paths = len(sorted_keys) <= 50
        for key_a, key_b in combinations(sorted_keys, 2):
            name_a = record_map[key_a].get("filename", key_a)
            name_b = record_map[key_b].get("filename", key_b)

            if graph.has_edge(key_a, key_b):
                metrics = dict(graph.edges[key_a, key_b])
                linked = True
                direct_count += 1
                link_path = [name_a, name_b]
            else:
                metrics = compare_records(
                    record_map[key_a],
                    record_map[key_b],
                    phash_weight=phash_weight,
                    dhash_weight=dhash_weight,
                    hash_size=hash_size,
                )
                linked = False
                if compute_paths:
                    try:
                        raw_path = nx.shortest_path(subgraph, source=key_a, target=key_b)
                        link_path = [record_map[k].get("filename", k) for k in raw_path]
                    except nx.NetworkXNoPath:
                        link_path = []
                else:
                    link_path = []

            pairwise_scores.append(
                {
                    "a": name_a,
                    "b": name_b,
                    "linked": linked,
                    "link_type": "direct match" if linked else "indirect match (linked through other files)",
                    "link_path": link_path,
                    **metrics,
                }
            )

        total_pairs = len(pairwise_scores)
        directly_linked_fraction = round(direct_count / total_pairs, 4) if total_pairs > 0 else 1.0
        cohesion = "tight" if directly_linked_fraction == 1.0 else "chained"
        weakest_link = _weakest_link_info(subgraph, record_map)

        clusters.append(
            {
                "cluster_type": cluster_type,
                "size": len(members),
                "members": [m.get("filename", _record_key(m)) for m in members],
                "member_records": members,
                "pairwise_scores": pairwise_scores,
                "sub_groups": sub_groups,
                "distinct_file_count": len(sub_groups),
                "directly_linked_fraction": directly_linked_fraction,
                "weakest_link": weakest_link,
                "cohesion": cohesion,
                "cluster_mode": mode,
            }
        )

    clusters.sort(key=lambda c: (-c["size"], c["members"][0]))
    for idx, cluster in enumerate(clusters, start=1):
        cluster["cluster_id"] = idx

    return clusters
