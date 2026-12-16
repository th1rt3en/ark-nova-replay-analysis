"""Generic JSON (de)serialization for the state dataclasses.

`to_jsonable(obj)` -> plain dict/list/str/int/bool/None; `from_jsonable(cls, data)` rebuilds the dataclass tree using the
type hints (list[...], dict[str, ...], Optional[...], nested dataclasses, Enums). No schema is duplicated.
"""
import copy
import dataclasses
import enum
import types
import typing
from typing import Any, get_args, get_origin, get_type_hints


_ATOMS = frozenset((str, int, float, bool, type(None)))
_FIELDS: dict = {}                              # dataclass -> its field names (the same for every object of the class)


def to_jsonable(obj: Any) -> Any:
    t = type(obj)                                # (the common types by their exact type first: a state has about a thousand values)
    if t in _ATOMS:
        return obj
    if t is list or t is tuple:
        return [to_jsonable(x) for x in obj]
    if t is dict:
        return {str(k): to_jsonable(v) for k, v in obj.items()}
    names = _FIELDS.get(t)
    if names is None and dataclasses.is_dataclass(t):
        names = _FIELDS[t] = tuple(f.name for f in dataclasses.fields(t))
    if names is not None:
        return {n: to_jsonable(getattr(obj, n)) for n in names}
    return _to_jsonable(obj)


def _to_jsonable(obj: Any) -> Any:
    if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
        return {f.name: to_jsonable(getattr(obj, f.name)) for f in dataclasses.fields(obj)}
    if isinstance(obj, enum.Enum):
        return obj.value
    if isinstance(obj, (list, tuple)):
        return [to_jsonable(x) for x in obj]
    if isinstance(obj, dict):
        return {str(k): to_jsonable(v) for k, v in obj.items()}
    return obj


def from_jsonable(tp: Any, data: Any) -> Any:
    origin = get_origin(tp)
    if data is None:
        return data
    if tp is Any:
        return copy.deepcopy(data)                      # (a copy: a state must not share its prompt's lists and dicts with the dict it was built from)
    if origin in (typing.Union, types.UnionType):
        args = [a for a in get_args(tp) if a is not type(None)]
        return from_jsonable(args[0], data) if len(args) == 1 else data
    if origin is list:
        (item,) = get_args(tp)
        return [from_jsonable(item, x) for x in data]
    if origin is dict:
        _, val = get_args(tp)
        return {k: from_jsonable(val, v) for k, v in data.items()}
    if isinstance(tp, type) and issubclass(tp, enum.Enum):
        return tp(data)
    if dataclasses.is_dataclass(tp):
        hints = get_type_hints(tp)
        kwargs = {f.name: from_jsonable(hints[f.name], data[f.name]) for f in dataclasses.fields(tp) if f.name in data}
        return tp(**kwargs)
    return data
