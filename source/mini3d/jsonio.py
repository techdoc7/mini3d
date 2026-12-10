"""Strict, bounded JSON at the file and protocol boundaries."""

import json
import math

MAX_JSON_BYTES = 8_388_608
JSON_HEAP_FACTOR = 48


def _unique(pairs: list[tuple[str, object]]) -> dict:
    output = {}
    for key, value in pairs:
        if key in output:
            raise ValueError('JSON contains a duplicate object key. Supply each key once.')
        output[key] = value
    return output


def _reject_constant(value: str) -> None:
    raise ValueError('JSON numbers must be finite. Replace NaN and Infinity.')


def _finite(value: str) -> float:
    number = float(value)
    if not math.isfinite(number):
        _reject_constant(value)
    return number


def decode_json(raw: bytes) -> object:
    """Read UTF-8 JSON with unique keys and finite numbers. E.g. ``decode_json(b'[1,2]')``."""
    try:
        return json.loads(raw.decode('utf-8'), object_pairs_hook=_unique, parse_constant=_reject_constant, parse_float=_finite)
    except UnicodeDecodeError as exc:
        raise ValueError('JSON must be UTF-8. Re-save the input as UTF-8.') from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f'Invalid JSON at line {exc.lineno}, column {exc.colno}: {exc.msg}. Fix the JSON and retry.') from exc
    except RecursionError as exc:
        raise ValueError('JSON is nested too deeply. Use flat modeling operations and small numeric arrays.') from exc
