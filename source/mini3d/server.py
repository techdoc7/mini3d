"""Minimal MCP over UTF-8, newline-delimited JSON-RPC 2.0."""

from __future__ import annotations

import logging
from typing import BinaryIO

from . import __version__
from .jsonio import JSON_HEAP_FACTOR, MAX_JSON_BYTES, decode_json
from .limits import Guard
from .registry import MAX_BATCH, TOOL_REGISTRY, canonical_json, prepare_tool_call
from .scene import Session
from .scene.session import _report

PROTOCOL_VERSIONS = ('2025-11-25', '2025-06-18', '2025-03-26', '2024-11-05')
_BATCH_VERSIONS = ('2025-03-26', '2024-11-05')
MAX_FRAME_BYTES = MAX_JSON_BYTES
_LOG = logging.getLogger(__name__)


class _RpcError(ValueError):
    def __init__(self, code: int, message: str) -> None:
        super().__init__(message)
        self.code = code


def _error(ident: int | str | None, code: int, message: str) -> dict:
    return {'jsonrpc': '2.0', 'id': ident, 'error': {'code': code, 'message': message}}


def _tool_call(session: Session, params: dict) -> dict:
    if params.keys() - {'name', 'arguments', '_meta'}:
        raise _RpcError(-32602, 'tools/call accepts name, arguments, and optional _meta.')
    name, arguments = params.get('name'), params.get('arguments', {})
    if type(name) is not str or name not in TOOL_REGISTRY:
        raise _RpcError(-32602, 'Unknown tool. Use tools/list for the available names.')
    if type(arguments) is not dict:
        raise _RpcError(-32602, 'Tool arguments must be a JSON object.')
    try:
        args = prepare_tool_call(name, arguments)
        report = getattr(session, name)(**args)  # name is one of the eight registry keys above
    except ValueError as exc:
        report = _report(f'{name} failed.', 'Correct the reported argument or request its help.', error=str(exc))
    image, document = report.pop('image', None), report.pop('documentation', None)
    content = [{'type': 'text', 'text': canonical_json(report).decode('ascii')}]
    if image is not None:
        content.append({'type': 'image', 'data': image['data'], 'mimeType': image['mime_type']})
    if document is not None:
        content.append({'type': 'text', 'text': document})
    return {'content': content, 'isError': not report['ok']}


class _Connection:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.version: str | None = None

    def _result(self, method: str, raw_params: object) -> dict:
        if type(raw_params) is not dict:
            raise _RpcError(-32602, 'params must be a JSON object.')
        params = raw_params
        if method == 'ping':
            return {}
        if method == 'initialize':
            version, client = params.get('protocolVersion'), params.get('clientInfo')
            if (type(version) is not str or type(params.get('capabilities')) is not dict or type(client) is not dict
                    or type(client.get('name')) is not str or type(client.get('version')) is not str):
                raise _RpcError(-32602, 'initialize needs protocolVersion, capabilities, and clientInfo name and version.')
            if self.version is not None:
                raise _RpcError(-32600, 'This connection is already initialized. Use new_scene to reset geometry.')
            self.version = version if version in PROTOCOL_VERSIONS else PROTOCOL_VERSIONS[0]
            return {'protocolVersion': self.version,
                    'serverInfo': {'name': 'mini3d', 'version': __version__}, 'capabilities': {'tools': {}},
                    'instructions': 'Use help for operation schemas, and render after each major feature.'}
        if method not in ('tools/list', 'tools/call'):
            raise _RpcError(-32601, 'Method not found.')
        if self.version is None:
            raise _RpcError(-32000, 'Call initialize before using scene tools.')
        if method == 'tools/list':
            if params.get('cursor') is not None:
                raise _RpcError(-32602, 'The tool list has one page; omit cursor.')
            return {'tools': [{'name': name, 'description': tool['description'], 'inputSchema': tool['schema']}
                              for name, tool in TOOL_REGISTRY.items()]}
        return _tool_call(self.session, params)

    def _handle(self, body: object) -> dict | None:
        if type(body) is not dict:
            return _error(None, -32600, 'Send one JSON-RPC object per line.')
        ident = body.get('id')
        valid_id = type(ident) in (str, int) and (type(ident) is int or len(ident) <= 1024)
        method = body.get('method')
        if body.get('jsonrpc') != '2.0' or type(method) is not str or not method or ('id' in body and not valid_id):
            return _error(ident if valid_id else None, -32600, 'Invalid JSON-RPC 2.0 request.')
        if 'id' not in body:
            # MCP notifications, including notifications/initialized, have no response.
            return None
        try:
            return {'jsonrpc': '2.0', 'id': ident, 'result': self._result(method, body.get('params', {}))}
        except _RpcError as exc:
            return _error(ident, exc.code, str(exc))
        except (MemoryError, TimeoutError):
            return _error(ident, -32000, 'Request exceeded resource limits. Use a smaller batch or narrower selection.')
        except Exception:
            _LOG.exception('Unhandled MCP request failure')
            return _error(ident, -32603, 'Internal error. Check server stderr or retry with a smaller request.')

    def _batch(self, body: list, out: BinaryIO) -> None:
        if not body or len(body) > MAX_BATCH:
            out.write(canonical_json(_error(None, -32600, f'Use a nonempty batch of up to {MAX_BATCH} requests.')) + b'\n')
            return
        started = False
        for item in body:
            reply = self._handle(item)
            if reply is not None:
                payload = canonical_json(reply)
                out.write(b',' if started else b'[')
                out.write(payload)
                started = True
        if started:
            out.write(b']\n')


def serve(session: Session, inp: BinaryIO, out: BinaryIO) -> None:
    """Handle a local stdio connection until EOF. E.g. ``serve(session, sys.stdin.buffer, sys.stdout.buffer)``."""
    conn = _Connection(session)
    frame_limit = min(MAX_FRAME_BYTES, max(1024, session._budget // 16))
    while line := inp.readline(frame_limit + 2):
        end = 2 if line.endswith(b'\r\n') else int(line.endswith(b'\n'))
        if len(line) - end > frame_limit:
            reply = _error(None, -32700, f'Request line exceeds {frame_limit:,} bytes. Split the batch.')
            # Discard the rest in bounded reads, preserving the next request boundary.
            while line and not line.endswith(b'\n'):
                line = inp.readline(65_536)
        elif not line.strip():
            continue
        else:
            guard = Guard(session._budget, session._seconds)
            try:
                guard.require(JSON_HEAP_FACTOR * len(line))
                body = decode_json(line)
                guard.remaining()
            except ValueError as exc:
                reply = _error(None, -32700, str(exc))
            except (MemoryError, TimeoutError):
                reply = _error(None, -32000, 'JSON input exceeds the resource budget. Split the request.')
            else:
                if type(body) is list and conn.version in _BATCH_VERSIONS:
                    try:
                        conn._batch(body, out)
                        out.flush()
                    except BrokenPipeError:
                        return
                    del body
                    continue
                reply = conn._handle(body)
                del body
        if reply is not None:
            try:
                out.write(canonical_json(reply))
                out.write(b'\n')
                out.flush()
            except BrokenPipeError:
                return
        del reply
