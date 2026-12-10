"""Render registry-backed documentation with the standard library."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .registry import HELP_TOPIC, HELP_TOPICS, MAX_BATCH, MAX_HISTORY, MAX_LOG_BYTES, REGISTRY, TOOL_REGISTRY, Schema

_TOPIC_DOCS = {'overview': 'README.md', 'workflow': 'docs/AGENT_GUIDE.md', 'recipes': 'docs/WORKFLOWS.md',
               'rendering': 'docs/RENDERING.md', 'validation': 'docs/VALIDATION.md',
               'booleans': 'docs/BOOLEANS.md', 'profiles': 'docs/PROFILES.md',
               'modifiers': 'docs/MODIFIERS.md',
               'sdf': 'docs/SDF.md', 'interchange': 'docs/INTERCHANGE.md',
               'session': 'docs/SESSION.md', 'cli': 'docs/CLI.md'}


def _schema_json(schema: Schema) -> str:
    # One property per line keeps vectors and numeric bounds readable together.
    rows = ['{']
    for key in ('type', 'required', 'additionalProperties'):
        rows.append(f'  "{key}": {json.dumps(schema[key])},')
    fields = [f'    "{key}": {json.dumps(rule)}' for key, rule in schema['properties'].items()]
    return '\n'.join([*rows, '  "properties": {', ',\n'.join(fields), '  }', '}'])


def api_reference() -> str:
    """Return Markdown for every implemented operation. E.g. ``print(api_reference())``."""
    lines = ['# Operation reference', '', '<!-- Generated from mini3d/registry.py. Do not edit. -->', '',
             'Pass a list of these JSON objects to `Session.apply_ops(ops)`. A batch commits atomically.',
             'Each `default` applies when a field is omitted. Dimensions must survive float32 storage.',
             'Examples that refer to `part` expect an existing mesh of that name. The Boolean example also needs a mesh named `tool`.',
             'Examples that refer to `outline` expect a named profile; create one with `create_polygon_profile` first.',
             'The SDF examples that refer to `body` and `lobe` expect existing fields with those names.',
             'The `import_mesh` example expects `part.stl` in the workspace. See the [interchange guide](INTERCHANGE.md).',
             'See [scene calls](#scene-calls) for rendering, inspection, and repair.']
    _sections(lines, REGISTRY, '##')
    lines.extend(['', '## Scene calls', '', 'Pass these argument objects to the corresponding `Session` methods.'])
    _sections(lines, TOOL_REGISTRY, '###')
    return '\n'.join(lines) + '\n'


def _sections(lines: list[str], specs: dict[str, Schema], heading: str) -> None:
    for name, spec in specs.items():
        lines.extend(['', f'{heading} `{name}`', '', spec['description'], '', '**Schema, defaults and limits**', '',
                      '```json', _schema_json(spec['schema']), '```'])
        lines.extend(f'- {limit}' for limit in spec['limits'])
        lines.extend(['', '**Example**', '', '```json', json.dumps(spec['example']), '```', '', '**Common errors**', ''])
        lines.extend(f'- {message}' for message in spec['errors'])


def _bundled(filename: str) -> str:
    from importlib.resources import files

    document = files('mini3d').joinpath('_docs', *filename.split('/'))
    if document.is_file():
        return document.read_text(encoding='utf-8')
    # The source checkout keeps docs at their public repository paths.
    return (Path(__file__).resolve().parents[1] / filename).read_text(encoding='utf-8')


def help_text(topic: str = HELP_TOPIC) -> str:
    """Read packaged or generated help. E.g. ``help_text('op:create_box')`` returns its schema."""
    if topic in _TOPIC_DOCS:
        return _bundled(_TOPIC_DOCS[topic])
    if topic == 'errors':
        return troubleshooting()
    if topic == 'ops':
        items = '\n'.join(f'- `{name}` — {op["description"]}' for name, op in REGISTRY.items())
        return '# Modeling operations\n\nRequest `help("op:<name>")` for the schema and example.\n\n' + items + '\n'
    if topic == 'limits':
        from .jsonio import MAX_JSON_BYTES
        from .limits import DEFAULT_BUDGET, DEFAULT_TIMEOUT

        lines = ['# Limits', '', f'- Default memory budget: {DEFAULT_BUDGET:,} bytes. Default call timeout: {DEFAULT_TIMEOUT:g} s.',
                 f'- JSON files and protocol requests: up to {MAX_JSON_BYTES:,} bytes per document (memory guard also applies).',
                 f'- Apply at most {MAX_BATCH} operations per batch; history holds {MAX_HISTORY:,} operations or {MAX_LOG_BYTES:,} bytes.',
                 '- File paths are relative to the workspace, with existing parents and no links or traversal.',
                 '- See `help("tool:<name>")` and `help("op:<name>")` for each schema and its bounds.']
        for name in ('render', 'inspect', 'repair'):
            lines.extend(f'- {name}: {limit}' for limit in TOOL_REGISTRY[name]['limits'])
        lines.extend(f'- boolean: {limit}' for limit in REGISTRY['boolean']['limits'])
        for name in ('create_polygon_profile', 'bevel', 'subdivide', 'smooth', 'simplify', 'sdf_combine', 'sdf_to_mesh', 'import_mesh'):
            lines.extend(f'- {name}: {limit}' for limit in REGISTRY[name]['limits'])
        return '\n'.join(lines) + '\n'
    kind, sep, name = topic.partition(':')
    sources = {'op': REGISTRY, 'tool': TOOL_REGISTRY}
    if sep and kind in sources and name in sources[kind]:
        lines: list[str] = []
        _sections(lines, {name: sources[kind][name]}, '#')
        return '\n'.join(lines[1:]) + '\n'
    raise ValueError(f'Unknown help topic. Choose {", ".join(HELP_TOPICS)}, op:<name>, or tool:<name>.')


def troubleshooting() -> str:
    """Return the generated error guide. E.g. ``'segments' in troubleshooting()``."""
    lines = ['# Troubleshooting', '', '<!-- Generated from mini3d/registry.py and mini3d/reference.py. -->', '',
             '| Operation | Symptom, cause and fix |', '| --- | --- |']
    for name, spec in REGISTRY.items():
        for message in spec['errors']:
            lines.append(f'| `{name}` | {message} |')
    for name, tool in TOOL_REGISTRY.items():
        if name not in REGISTRY:
            lines.extend(f'| `{name}` | {message} |' for message in tool['errors'])
    lines.extend(['', '## File and measurement issues', '',
                  '| Symptom | Cause | Fix |', '| --- | --- | --- |',
                  '| GLB needs a triangle | No faces to export | Supply a mesh with at least one triangle. |',
                  '| STL or OBJ imports at a different scale | These encoders preserve unitless numbers | Select your scene units in the receiving app. |',
                  '| GLB appears rotated if only positions are read | glTF applies a node matrix to local coordinates | Apply the node transform for Y-up metres. |',
                  '| Volume is zero on a plane | A sheet has no enclosed interior | Measure surface area, or build a closed solid. |',
                  '| Small features disappear far from the origin | float32 spacing grows with coordinate magnitude | Model closer to the origin or enlarge the feature relative to the part. |'])
    lines.extend(['', '## Scene and history', '', '| Symptom | Cause | Fix |', '| --- | --- | --- |',
                  '| `ops[i]` failed | The zero-based operation at index i was invalid | Correct that entry and retry the whole batch; the original scene and redo tail are intact. |',
                  '| Memory budget exceeded | Host RSS plus estimated scratch exceeds the configured bytes | Reduce segments/rings or split the batch; increase the host budget if appropriate. |',
                  '| Worker timed out | The deadline included planning, worker startup and geometry | Split the feature into smaller batches or raise `timeout_seconds`. |',
                  '| History step out of range | Step 0 is empty; each operation adds one step | Use `history("list")` for the cursor and total. A successful branch replaces the redo tail. |'])
    lines.extend(['', '## Inspection and repair', '', '| Finding | Cause | Fix |', '| --- | --- | --- |',
                  '| Boundary edges | An open rim or unwelded vertices | Run `repair` on accidental seams or small holes. Keep intentional open sheets. |',
                  '| Inconsistent winding | Two faces traverse a shared edge in the same direction | Run `repair`, then check `inconsistent_winding` and `inward_shells`. |',
                  '| Ambiguous shell orientation | A negative shell overlaps another shell’s bounds | Confirm whether it is a cavity before changing its winding. |',
                  '| Self-intersections or thin walls | Faces cross or opposing surfaces are close | Use the reported location; edit local geometry and inspect again. |',
                  '| Intersection search capped | Part of a large or crowded mesh was skipped | Do not infer clearance from a zero count. Inspect simpler components separately. |'])
    lines.extend(['', '## Preview issues', '', '| Finding | Cause | Fix |', '| --- | --- | --- |',
                  '| Section or region looks empty | No visible geometry survived the clip | Check the sign of the section normal, the offset, and the focus box. |',
                  '| Preview LOD | The image used a simplified copy within the face budget | Focus on one part to retain more detail. Measurements and exported geometry still use the source mesh. |',
                  '| Geometry is visible but issue markers are incomplete | The render used a capped crossing search | Run `inspect(level="full")` for deeper coverage. |'])
    return '\n'.join(lines) + '\n'


def _main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write', action='store_true', help='regenerate docs in the current source checkout')
    if not parser.parse_args().write:
        print(api_reference(), end='')
        return
    root = Path.cwd()
    if (root / 'mini3d/reference.py').resolve() != Path(__file__).resolve():
        parser.error('run --write from the mini3d source checkout')
    for filename, text in [('API_REFERENCE.md', api_reference()), ('TROUBLESHOOTING.md', troubleshooting())]:
        path = root / 'docs' / filename
        path.write_text(text, encoding='utf-8', newline='\n')
        print(path.relative_to(root))


if __name__ == '__main__':
    _main()
