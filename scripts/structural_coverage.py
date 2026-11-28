"""Compare source coverage without claiming improvement from lost evidence."""

from collections import Counter, defaultdict
from dataclasses import dataclass
import re


PARSE_RANGE = re.compile(r'parse_error:([0-9]+)\.\.([0-9]+)')


@dataclass(frozen=True)
class CoverageRow:
    """Store the coverage levels and limitations of one source region."""

    status: int
    effective: int
    limitations: frozenset[str]
    error_ranges: frozenset[tuple[int, int]]

    @property
    def error_widths(self) -> list[int]:
        """Order error widths from largest to smallest for comparison across edits."""
        return sorted((end - start for start, end in self.error_ranges), reverse=True)

    def change_to(self, after: CoverageRow) -> str:
        """Distinguish lost coverage from errors whose source location may have moved."""
        if (after.status < self.status or after.effective < self.effective
                or after.limitations - self.limitations):
            return 'lost'
        if after.error_ranges <= self.error_ranges:
            return 'same'
        if len(after.error_ranges) > len(self.error_ranges) or any(
            new > old for new, old in zip(after.error_widths, self.error_widths)
        ):
            return 'lost'
        return 'uncertain'


type CoverageKey = tuple[str, str, str | int | None]


def coverage_groups(rows: list[dict[str, object]]) -> dict[CoverageKey, Counter[CoverageRow]]:
    """Count every row per file, language, and optional context identifier."""
    rank = {'complete': 2, 'partial': 1, 'unavailable': 0, 'inapplicable': 0}
    groups: defaultdict[CoverageKey, Counter[CoverageRow]] = defaultdict(Counter)
    for item in rows:
        key = item['path'], item['language'], item.get('context')
        status = item['status']
        limitations = frozenset(item['limitations'])
        errors = {code: (int(match[1]), int(match[2])) for code in limitations
                  if (match := PARSE_RANGE.fullmatch(code))}
        if any(end < start for start, end in errors.values()):
            raise ValueError('invalid parse error range')
        row = CoverageRow(rank[status], rank[item.get('effective', status)],
                          limitations.difference(errors), frozenset(errors.values()))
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
        matches: Counter[str] = Counter()
        for new, total in current.items():
            matches[old.change_to(new)] += total
        if matches['same'] + matches['uncertain'] < count:
            return 'lost'
        # Distinct old rows can compete for the same remaining matches.
        if matches['same'] < required:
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

