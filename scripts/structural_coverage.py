"""Compare source coverage without claiming improvement from lost evidence."""

from collections import Counter, defaultdict
from dataclasses import dataclass


@dataclass(frozen=True)
class CoverageRow:
    """Store the coverage levels and limitations of one source region."""

    status: int
    effective: int
    limitations: frozenset[str]

    def change_to(self, after: CoverageRow) -> str:
        """Report a loss if either coverage level falls or a new limitation appears."""
        if (after.status < self.status or after.effective < self.effective
                or after.limitations - self.limitations):
            return 'lost'
        return 'same'


type CoverageKey = tuple[str, str, str | int | None]


def coverage_groups(rows: list[dict[str, object]]) -> dict[CoverageKey, Counter[CoverageRow]]:
    """Count every row per file, language, and optional context identifier."""
    rank = {'complete': 2, 'partial': 1, 'unavailable': 0, 'inapplicable': 0}
    groups: defaultdict[CoverageKey, Counter[CoverageRow]] = defaultdict(Counter)
    for item in rows:
        key = item['path'], item['language'], item.get('context')
        status = item['status']
        row = CoverageRow(rank[status], rank[item.get('effective', status)], frozenset(item['limitations']))
        groups[key][row] += 1
    return groups


def group_change(before: Counter[CoverageRow], after: Counter[CoverageRow]) -> str:
    """Match identical rows first. Flag anonymous rows whose matches are uncertain."""
    previous, current = before - after, after - before
    required = previous.total()
    if required > current.total():
        return 'lost'
    result = 'same'
    for old, count in previous.items():
        available = sum(total for new, total in current.items() if old.change_to(new) == 'same')
        if available < count:
            return 'lost'
        # Distinct old rows can compete for the same remaining matches.
        if available < required:
            result = 'uncertain'
    return result


def coverage_changes(before: dict[str, object], after: dict[str, object]) -> tuple[list[str], list[str]]:
    """Return paths with lost or uncertain coverage. Exclude explicit candidate deletions."""
    previous, current = coverage_groups(before['coverage']), coverage_groups(after['coverage'])
    removed = set(after.get('removed_paths', []))
    paths: dict[str, set[str]] = {'lost': set(), 'uncertain': set()}
    for key, rows in previous.items():
        if key[0] not in removed:
            change = group_change(rows, current.get(key, Counter()))
            if change in paths:
                paths[change].add(key[0])
    lost = paths['lost']
    previous_uncertain, current_uncertain = uncertain(before), uncertain(after)
    lost.update(path for path, count in current_uncertain.items() if count > previous_uncertain[path])
    old_resolved = support(before, 'resolved')
    lost.update(key[0] for key in (old_resolved & support(after, 'external')) - support(after, 'resolved'))
    return sorted(lost), sorted(paths['uncertain'] - lost)

def uncertain(state: dict[str, object]) -> Counter[str]:
    """Count unresolved source evidence so lost resolution cannot show improvement."""
    result = Counter()
    for edge in state.get('relationships', []):
        if edge['resolution'] in {'unresolved', 'ambiguous'}:
            evidence = edge.get('evidence', [])
            result[edge['source']] += max(len(evidence), 1)
    return result

def support(state: dict[str, object], status: str) -> set[tuple[str, str, str, str]]:
    """Identify unchanged written references without comparing byte offsets.

    A known internal reference that becomes external loses project evidence.
    Generic relation markers and resource URL markers cannot identify a
    written reference. Other support keys do not use byte offsets.
    """
    return {(edge['source'], edge['kind'], evidence['owner'], evidence['detail'])
            for edge in state.get('relationships', [])
            if edge['resolution'] == status
            for evidence in edge.get('evidence', [])
            if evidence['detail'] not in {'relation', 'embed_ptr'}
            and not (edge.get('kind') == 'resource' and evidence['detail'] == 'url')}

