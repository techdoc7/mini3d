"""Command line for workspace JSON modeling and the stdio server."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from . import __version__
from .limits import DEFAULT_BUDGET, DEFAULT_TIMEOUT, Guard
from .registry import (
    DEFAULT_UNITS, EXPORT_FORMAT, EXPORT_FORMATS, INSPECT_LEVEL, PREVIEW_FACE_CAP, RENDER_HIGHLIGHT,
    RENDER_MODES, RENDER_SIZE, RENDER_VIEW, RENDER_VIEWS, RENDER_WIREFRAME, TOOL_REGISTRY, UNIT_METRES, canonical_json,
)
from .scene import Session
from .scene.session import _report


def _json_argument(value: str) -> object:
    from .jsonio import decode_json

    try:
        return decode_json(value.encode('utf-8'))
    except ValueError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from exc


def _parser() -> argparse.ArgumentParser:
    host = argparse.ArgumentParser(add_help=False)
    host.add_argument('--workspace', default='.', help='existing workspace directory (default: current directory)')
    host.add_argument('--memory-budget-bytes', type=int, default=DEFAULT_BUDGET)
    host.add_argument('--timeout-seconds', type=float, default=DEFAULT_TIMEOUT)
    host.add_argument('--preview-face-cap', type=int, default=PREVIEW_FACE_CAP)
    parser = argparse.ArgumentParser(prog='mini3d', description='Headless modeling from JSON operations.')
    parser.add_argument('--version', action='version', version=f'mini3d {__version__}')
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('serve', parents=[host], help='serve MCP over stdio')
    scenes = {'run': TOOL_REGISTRY['apply_ops']['description'], 'render': TOOL_REGISTRY['render']['description'],
              'inspect': TOOL_REGISTRY['inspect']['description'], 'export': TOOL_REGISTRY['export']['description']}
    for name, description in scenes.items():
        call = commands.add_parser(name, parents=[host], help=description, description=description)
        call.add_argument('source', help='workspace-relative JSON operation file')
        call.add_argument('--units', choices=UNIT_METRES, default=DEFAULT_UNITS)
        if name in ('inspect', 'export'):
            call.add_argument('--target', help='object or group name (default: all)')
        if name == 'inspect':
            call.add_argument('--level', choices=TOOL_REGISTRY['inspect']['schema']['properties']['level']['enum'], default=INSPECT_LEVEL)
        if name == 'export':
            call.add_argument('path', help='workspace-relative output path; parent must exist')
            call.add_argument('--format', choices=EXPORT_FORMATS, default=EXPORT_FORMAT)
        if name == 'render':
            call.add_argument('--output', '-o', default='preview.png', help='workspace-relative PNG destination')
            call.add_argument('--views', choices=RENDER_VIEWS, default=RENDER_VIEW)
            call.add_argument('--mode', choices=RENDER_MODES, default=RENDER_MODES[0])
            call.add_argument('--size', type=int, default=RENDER_SIZE)
            call.add_argument('--wireframe', action='store_true', default=RENDER_WIREFRAME)
            call.add_argument('--no-highlight-issues', action='store_false', dest='highlight_issues', default=RENDER_HIGHLIGHT)
            call.add_argument('--section', type=_json_argument, help='JSON plane with normal and offset')
            focus = call.add_mutually_exclusive_group()
            focus.add_argument('--focus', help='isolate a named object or group')
            focus.add_argument('--region', type=_json_argument, help='crop to a JSON min/max box')
    docs = commands.add_parser('docs', parents=[host], help=TOOL_REGISTRY['help']['description'])
    docs.add_argument('topic', nargs='?')
    bench = commands.add_parser('benchmark', parents=[host], help='measure build, render and inspection')
    bench.add_argument('--scenario', choices=('normal', 'max'), default='normal')
    commands.add_parser('selftest', parents=[host], help='verify build, render, inspection, repair and GLB export')
    return parser


def _render_file(session: Session, args: argparse.Namespace) -> dict:
    import base64
    import io

    session._files.check_output(args.output)
    result = session.render(views=args.views, mode=args.mode, wireframe=args.wireframe, size=args.size,
                            section=args.section, focus=args.region if args.region is not None else args.focus,
                            highlight_issues=args.highlight_issues)
    if result['ok']:
        guard = Guard(args.memory_budget_bytes, args.timeout_seconds)
        image = result.pop('image')['data']
        guard.require(2 * len(image))
        png = base64.b64decode(image, validate=True)
        session._files.write(args.output, io.BytesIO(png), len(png), guard)
        result.update(path=args.output, bytes=len(png))
    return result


def _scene_call(session: Session, args: argparse.Namespace) -> dict:
    loaded = session.run_file(args.source, units=args.units)
    if not loaded['ok'] or args.command == 'run':
        return loaded
    if args.command == 'inspect':
        return session.inspect(args.target, args.level)
    if args.command == 'export':
        return session.export(path=args.path, format=args.format, target=args.target)
    return _render_file(session, args)


def main(argv: Sequence[str] | None = None) -> int:
    """Run one CLI command; return its process status. E.g. ``main(['docs', 'ops'])``."""
    args = _parser().parse_args(argv)
    try:
        session = Session(workspace=args.workspace, memory_budget_bytes=args.memory_budget_bytes,
                          timeout_seconds=args.timeout_seconds, preview_face_cap=args.preview_face_cap)
        if args.command == 'serve':
            from .server import serve

            serve(session, sys.stdin.buffer, sys.stdout.buffer)
            return 0
        if args.command == 'docs':
            result = session.help(args.topic)
            if result['ok']:
                sys.stdout.buffer.write(result['documentation'].encode('utf-8'))
                return 0
        elif args.command in ('benchmark', 'selftest'):
            from .diagnostics import benchmark, selftest

            result = benchmark(session, args.scenario) if args.command == 'benchmark' else selftest(session)
        else:
            result = _scene_call(session, args)
    except (ValueError, MemoryError, OSError) as exc:
        if args.command == 'serve':
            print(f'mini3d: {exc}', file=sys.stderr)
            return 1
        result = _report(f'{args.command} failed.', 'Check the arguments and workspace, then retry.', error=str(exc))
    sys.stdout.buffer.write(canonical_json(result) + b'\n')
    return 0 if result['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
