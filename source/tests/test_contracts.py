import inspect
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from mini3d import core, sdf
from mini3d.export import encode_stl
from mini3d.reference import api_reference, help_text, troubleshooting
from mini3d.registry import REGISTRY, TOOL_REGISTRY, check_parameters, prepare_operation
from mini3d.scene import Session

ROOT = Path(__file__).resolve().parents[1]


def _example(ops: list[dict], workspace: str | Path = '.') -> Session:
    session = Session(workspace=workspace)
    result = session.apply_ops(ops)
    assert result['ok'], result
    return session


@pytest.mark.parametrize('op', REGISTRY)
def test_reference_examples_and_defaults(op: str, tmp_path: Path) -> None:
    spec = REGISTRY[op]
    reference = (ROOT / 'docs/API_REFERENCE.md').read_text(encoding='utf-8')
    section = reference.split(f'## `{op}`\n', 1)[1].split('\n## ', 1)[0]
    schema, example = [json.loads(s) for s in re.findall(r'```json\n(.*?)\n```', section, re.S)]
    assert schema == spec['schema'] and example == spec['example']
    setup = [] if spec['kind'] in ('primitive', 'mesh', 'profile') else [{'op': 'create_box', 'name': 'part'}]
    if spec['kind'] == 'profile_mesh':
        setup = [{'op': 'create_polygon_profile', 'name': 'outline', 'points': [[0,0],[2,0],[2,2],[0,2]]}]
    if op == 'boolean':
        setup.extend([{'op': 'create_box', 'name': 'tool'}, {'op': 'transform', 'target': 'tool', 'move': [.5, 0, 0]}])
    if op.startswith('sdf_'):
        setup = [] if op == 'sdf_create' else [{'op':'sdf_create','name':'body','radius':2}]
        if op == 'sdf_combine':
            setup.append({'op':'sdf_create','name':'lobe','center':[2,0,0]})
    if op == 'import_mesh':
        setup = []
        (tmp_path / example['path']).write_bytes(encode_stl(core.create_box()))
    session = _example([*setup, example], tmp_path)
    assert session.history()['step'] == len(setup) + 1
    for name, field in schema['properties'].items():
        if 'default' in field:
            if op == 'import_mesh':
                if name not in example:
                    assert prepare_operation(example)[name] == field['default']
                continue
            method = Session.repair if op == 'repair' else getattr(sdf if op.startswith('sdf_') else core, op)
            signature = inspect.signature(method)
            assert json.loads(json.dumps(signature.parameters[name].default)) == field['default']


@pytest.mark.parametrize('tool', TOOL_REGISTRY)
def test_scene_call_documented_schema_and_example(tool: str, tmp_path: Path) -> None:
    reference = api_reference()
    section = reference.split(f'### `{tool}`\n', 1)[1].split('\n### ', 1)[0]
    schema, example = [json.loads(s) for s in re.findall(r'```json\n(.*?)\n```', section, re.S)]
    assert schema == TOOL_REGISTRY[tool]['schema'] and example == TOOL_REGISTRY[tool]['example']
    session = _example([{'op': 'create_box', 'name': 'part'}], tmp_path)
    method = getattr(session, tool)
    assert method(**example)['ok']
    signature = inspect.signature(method)
    for name, rule in schema['properties'].items():
        if 'default' in rule:
            assert signature.parameters[name].default == rule['default']


def test_generated_docs_current() -> None:
    assert (ROOT / 'docs/API_REFERENCE.md').read_text(encoding='utf-8') == api_reference()
    assert (ROOT / 'docs/TROUBLESHOOTING.md').read_text(encoding='utf-8') == troubleshooting()


def test_help_uses_the_same_documents_and_contracts() -> None:
    assert help_text('recipes') == (ROOT / 'docs/WORKFLOWS.md').read_text(encoding='utf-8')
    assert help_text('workflow') == (ROOT / 'docs/AGENT_GUIDE.md').read_text(encoding='utf-8')
    assert help_text('errors') == troubleshooting()
    for name, spec in REGISTRY.items():
        assert json.dumps(spec['example']) in help_text(f'op:{name}')
    for name, spec in TOOL_REGISTRY.items():
        assert json.dumps(spec['example']) in help_text(f'tool:{name}')
    assert not Session().help('../../README.md')['ok']


def test_every_workflow_runs() -> None:
    workflows = (ROOT / 'docs/WORKFLOWS.md').read_text(encoding='utf-8')
    examples = re.findall(r'```json\n(.*?)\n```', workflows, re.S)
    assert examples
    for data in examples:
        scene = _example(json.loads(data)).scene
        assert scene.objects and all(obj.mesh.surface_area() > 0 for obj in scene.objects.values())


def test_imports_lazy_and_cross_process_deterministic() -> None:
    code = '''
import hashlib, sys
from mini3d.core import create_sphere, transform
from mini3d.export import encode_glb, encode_obj, encode_ply, encode_stl
from mini3d.render import encode_png
assert 'numpy' not in sys.modules
mesh = transform(create_sphere(2, 63, 31), rotate=[20, 35, 70])
for encode in (encode_glb, encode_obj, encode_ply, encode_stl):
    print(hashlib.sha256(encode(mesh)).hexdigest())
print(hashlib.sha256(encode_png(1, 1, b'RGB')).hexdigest())
'''
    def hashes() -> list[str]:
        return subprocess.check_output([sys.executable, '-c', code], cwd=ROOT, text=True, timeout=45).splitlines()

    first = hashes()
    assert len(first) == 5 and first == hashes()


def test_unknown_fields_and_ops() -> None:
    with pytest.raises(ValueError, match='Unknown operation'):
        check_parameters('absent')
    with pytest.raises(ValueError, match='unknown field'):
        check_parameters('create_box', width=10)
    with pytest.raises(ValueError, match='name'):
        check_parameters('create_box', name='')
