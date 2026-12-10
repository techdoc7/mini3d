"""Aggregate object inspection without treating an assembly as a boolean union."""

import math


def inspection_totals(reports: dict[str, dict]) -> dict:
    """Combine mesh reports in scene units. E.g. ``inspection_totals({})['bbox'] is None``."""
    objects = [{'name': name, **data} for name, data in reports.items()]
    boxes = [data['bbox'] for data in objects if data['bbox'] is not None]
    bbox = [[min(b[0][i] for b in boxes) for i in range(3)],
            [max(b[1][i] for b in boxes) for i in range(3)]] if boxes else None
    closed = bool(objects) and all(data['watertight'] for data in objects)
    volumes = [data['volume'] for data in objects]
    volume = math.fsum(volumes) if objects and all(v is not None for v in volumes) else None
    count = sum(issue['count'] for data in objects for issue in data['issues'])
    return {'objects': objects, 'bbox': bbox, 'watertight': closed, 'issue_count': count,
            'vertices': sum(data['vertices'] for data in objects), 'faces': sum(data['faces'] for data in objects),
            'surface_area': math.fsum(data['surface_area'] for data in objects), 'volume': volume}


def inspection_warnings(reports: dict[str, dict]) -> list[str]:
    """Summarize issues and explicitly identify capped spatial checks. E.g. ``inspection_warnings({}) == []``."""
    warnings = []
    for name, report in reports.items():
        notes = [f"{issue['code']} ({issue['count']})" for issue in report['issues']]
        checks = report['checks']
        if checks and not checks['self_intersections']['complete']:
            notes.append('intersection search capped; unchecked pairs remain')
        if checks.get('thin_walls', {}).get('capped'):
            notes.append('wall-thickness search capped')
        if notes:
            warnings.append(f'{name!r}: ' + ', '.join(notes) + '.')
    return warnings if len(warnings) <= 8 else [*warnings[:8], f'{len(warnings) - 8} more objects have findings.']
