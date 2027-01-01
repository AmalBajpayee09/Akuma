"""Project the bounded import graph onto workspace packages without reading disk."""

from collections import defaultdict, deque


def owner(path):
    parts = path.split("/")[:-1]
    if path.endswith(".go"):
        return "/".join(parts) or "."
    if not parts:
        return "."
    if parts[0] in {"packages", "apps", "libs", "services", "src"}:
        return "/".join(parts[:2])
    return parts[0]


def impact(sources, tests, changed, reverse, *, owners=None):
    if owners is None:
        owners = {path: owner(path) for path in sources}
    consumers = defaultdict(set)
    for dependency, users in reverse.items():
        for user in users:
            if owners[user] != owners[dependency]:
                consumers[owners[dependency]].add(owners[user])
    roots = sorted({owners[path] for path in changed if path in owners})
    queue = deque(roots)
    reached = set(roots)
    while queue:
        for user in sorted(consumers.get(queue.popleft(), ())):
            if user not in reached:
                reached.add(user)
                queue.append(user)
    return {
        "packages": sorted(set(owners.values())),
        "consumers": {k: sorted(v) for k, v in sorted(consumers.items())},
        "changed": roots,
        "affected": sorted(reached),
        "tests": sorted(t for t in tests if owners[t] in reached),
    }
