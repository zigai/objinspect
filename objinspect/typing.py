import re
import types
import typing
from collections import defaultdict, deque
from collections.abc import Callable, Hashable, Iterable, Mapping
from enum import EnumMeta
from typing import TypeAlias, TypeGuard

UNION_ORIGINS = {typing.Union, types.UnionType}
RuntimeValue: TypeAlias = object | type
TypeAnnotation: TypeAlias = object | type
_STRING_ANNOTATION_PATTERN = re.compile(
    r"""('(?:\\.|[^'\\])*'|"(?:\\.|[^"\\])*"|\.\.\.)|(?:\b[A-Za-z_]\w*\.)+([A-Za-z_]\w*)"""
)


def _strip_module_paths(text: str) -> str:
    def _replace(match: re.Match[str]) -> str:
        if match.group(1) is not None:
            return match.group(1)

        return match.group(2)

    return _STRING_ANNOTATION_PATTERN.sub(_replace, text)


def _split_top_level(text: str, separator: str) -> list[str]:
    parts: list[str] = []
    current: list[str] = []
    depth = 0
    quote: str | None = None
    escaped = False

    for char in text:
        if quote is not None:
            current.append(char)

            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                quote = None

            continue

        if char in {"'", '"'}:
            quote = char
            current.append(char)
            continue

        if char in "([{":
            depth += 1
            current.append(char)
            continue

        if char in ")]}":
            depth = max(0, depth - 1)
            current.append(char)
            continue

        if depth == 0 and char == separator:
            parts.append("".join(current).strip())
            current.clear()
            continue

        current.append(char)

    parts.append("".join(current).strip())

    return parts


def _simplify_brackets(text: str) -> str:
    bracket_start = text.find("[")
    if bracket_start == -1 or not text.endswith("]"):
        return text

    prefix = text[:bracket_start]
    if prefix == "Literal":
        return text

    inner = text[bracket_start + 1 : -1]
    simplified_args = [simplified_type_name(arg) for arg in _split_top_level(inner, ",")]
    return f"{prefix}[{', '.join(simplified_args)}]"


def _unwrap_annotated(t: TypeAnnotation) -> TypeAnnotation:
    while typing.get_origin(t) is typing.Annotated:
        args = typing.get_args(t)
        if not args:
            break

        t = args[0]

    return t


def _flatten_union_args(t: TypeAnnotation) -> list[TypeAnnotation]:
    """Flatten nested union arguments into a linear list."""
    flattened: list[TypeAnnotation] = []
    for arg in typing.get_args(t):
        if is_union_type(arg):
            flattened.extend(_flatten_union_args(arg))
        else:
            flattened.append(arg)

    return flattened


def _format_generic_type_name(t: TypeAnnotation, origin: TypeAnnotation) -> str:
    args = typing.get_args(t)
    base_name = getattr(t, "_name", None) or type_name(origin)

    if origin is typing.Literal:
        args_str = ", ".join(repr(arg) for arg in args)
        return f"{base_name}[{args_str}]"

    if origin is typing.Annotated and args:
        underlying = type_name(args[0])
        metadata = ", ".join(repr(item) for item in args[1:])
        if metadata:
            return f"{base_name}[{underlying}, {metadata}]"

        return f"{base_name}[{underlying}]"

    if origin is Callable and len(args) == 2 and isinstance(args[0], list):
        param_types = ", ".join(type_name(arg) for arg in args[0])
        return f"{base_name}[[{param_types}], {type_name(args[1])}]"

    if args:
        args_str = ", ".join(type_name(arg) for arg in args)
        return f"{base_name}[{args_str}]"

    return str(base_name)


def _simple_type_name(t: TypeAnnotation) -> str:
    if isinstance(t, type):
        return t.__name__

    name = getattr(t, "_name", None) or getattr(t, "__name__", None)
    if isinstance(name, str):
        return name

    type_str = repr(t)
    if "<class '" in type_str:
        type_str = type_str.split("'")[1]

    return type_str.split(".")[-1]


def type_name(t: TypeAnnotation) -> str:
    """
    Convert a Python type to its string representation (without the module name).

    Args:
        t (object): A Python type.

    Returns:
        str: The string representation of the Python type.

    Example:
        ```python
        >>> import datetime
        >>> type_name(datetime.datetime)
        'datetime'
        >>> type_name(int)
        'int'
        ```
    """
    if t is Ellipsis:
        return "..."

    if isinstance(t, typing.ForwardRef):
        return type_name(t.__forward_arg__)

    if isinstance(t, str):
        return _strip_module_paths(t.strip())

    if is_union_type(t):
        union_args = _flatten_union_args(t) or (t,)
        return " | ".join(type_name(arg) for arg in union_args)

    origin = typing.get_origin(t)
    if origin is not None:
        return _format_generic_type_name(t, origin)

    return _simple_type_name(t)


def simplified_type_name(name: str) -> str:
    """Simplifies the type name by removing module paths and optional "None" union."""
    cleaned = _strip_module_paths(name.strip())
    parts = _split_top_level(cleaned, "|")
    if len(parts) > 1:
        simplified_parts = [_simplify_brackets(part) for part in parts]
        non_none = [part for part in simplified_parts if part not in {"None", "NoneType"}]
        if len(non_none) < len(simplified_parts) and non_none:
            if len(non_none) == 1:
                return f"{non_none[0]}?"

            return f"({' | '.join(non_none)})?"

        return " | ".join(simplified_parts)

    return _simplify_brackets(cleaned)


def is_generic_alias(t: TypeAnnotation) -> bool:
    """
    Check if a type is an alias type (list[str], dict[str, int], etc...]).

    Example:
        ```python
        >>> is_generic_alias(list[str])
        True
        >>> is_generic_alias(int)
        False
        >>> String = str
        >>> is_generic_alias(String)
        False
        ```
    """
    return isinstance(t, types.GenericAlias) or (
        type(t).__module__ == "typing" and type(t).__name__ == "_GenericAlias"
    )


def is_union_type(t: TypeAnnotation) -> bool:
    """
    Check if a type is a union type (float | int, str | None, etc...).

    Example:
        ```python
        >>> is_union_type(int | str)
        True
        >>> from typing import Union
        >>> is_union_type(Union[int, str])
        True
        >>> is_union_type(list)
        False
        ```
    """
    return typing.get_origin(t) in UNION_ORIGINS


def is_iterable_type(t: TypeAnnotation) -> bool:
    """
    Check if a type is an iterable type (list, tuple, etc...).

    Example:
        ```python
        >>> is_iterable_type(list)
        True
        >>> is_iterable_type(dict)
        True
        >>> is_iterable_type(int)
        False
        >>> is_iterable_type(typing.List)
        True
        >>> is_iterable_type(typing.Dict)
        True
        ```
    """
    typing_iterables = [
        list,
        tuple,
        dict,
        set,
        frozenset,
        deque,
        defaultdict,
        typing.List,  # noqa: UP006
        typing.Dict,  # noqa: UP006
        typing.Set,  # noqa: UP006
        typing.Deque,  # noqa: UP006
        typing.Sequence,
        typing.OrderedDict,
        typing.ChainMap,
        typing.Counter,
        typing.Generator,
        typing.AsyncGenerator,
        typing.Iterable,
        typing.Collection,
        typing.AbstractSet,
        typing.MutableSet,
        typing.Mapping,
        typing.MutableMapping,
        typing.MutableSequence,
    ]
    t = _unwrap_annotated(t)
    origin = typing.get_origin(t)
    if origin is not None:
        t = origin

    if t in typing_iterables:
        return True

    if not isinstance(t, type):
        return False

    return issubclass(t, Iterable)


def is_mapping_type(t: TypeAnnotation) -> bool:
    """
    Check if a type is a mapping type (dict, OrderedDict, etc...).

    Example:
        ```python
        >>> is_mapping_type(dict)
        True
        >>> is_mapping_type(list)
        False
        >>> is_mapping_type(typing.Dict)
        True
        >>> is_mapping_type(typing.OrderedDict)
        True
        ```
    """
    typing_mappings = [
        dict,
        typing.Dict,  # noqa: UP006
        typing.Mapping,
        typing.MutableMapping,
        defaultdict,
        typing.DefaultDict,  # noqa: UP006
        typing.OrderedDict,
        typing.ChainMap,
    ]
    t = _unwrap_annotated(t)
    origin = typing.get_origin(t)
    if origin is not None:
        t = origin

    if t in typing_mappings:
        return True

    if not isinstance(t, type):
        return False

    return issubclass(t, Mapping)


def type_simplified(t: TypeAnnotation) -> TypeAnnotation | tuple[TypeAnnotation, ...]:
    """
    Simplify parametrized types to their origins.

    Example:
        ```python
        >>> type_simplified(list[str])
        <class 'list'>
        >>> type_simplified(float | list[str])
        (<class 'float'>, <class 'list'>)
        ```
    """
    t = _unwrap_annotated(t)
    origin = type_origin(t)
    if origin is None:
        return t

    if is_union_type(t):
        args = type_args(t)
        return tuple(type_simplified(i) for i in args)

    return origin


def is_enum(t: TypeAnnotation) -> TypeGuard[EnumMeta]:
    """Check if a type is an Enum type."""
    return isinstance(t, EnumMeta)


def get_enum_choices(e: TypeAnnotation) -> tuple[str, ...]:
    """
    Get the options of a Python Enum.

    Args:
        e (enum.Enum): A Python Enum.

    Returns:
        tuple: A tuple of the names of the Enum options.

    Example:
        ```python
        >>> import enum
        >>> class Color(enum.Enum):
        ...     RED = 1
        ...     GREEN = 2
        ...     BLUE = 3
        >>> get_enum_choices(Color)
        ('RED', 'GREEN', 'BLUE')
        ```
    """
    if not is_enum(e):
        raise TypeError(f"'{e}' is not an Enum")

    return tuple(e.__members__.keys())


def is_direct_literal(t: TypeAnnotation) -> bool:
    """
    Determine if the given type is a 'pure' Literal type.
    It checks if the input type is a direct instance of Literal,not including the Literal class itself.
    This function distinguishes between the 'Literal' class itself and instantiated Literal types. It returns True only for the latter.

    Args:
        t (object): The type to check.

    Returns:
        bool: True if the type is a pure Literal, False otherwise.

    Example:
        ```python
        >>> from typing import Literal, Union
        >>> is_direct_literal(Literal[1, 2, 3])
        True
        >>> is_direct_literal(Literal)
        False
        >>> is_direct_literal(int)
        False
        >>> is_direct_literal(Union[str, Literal[1, 2]])
        False
        ```
    """
    if t is typing.Literal:
        return False

    return hasattr(t, "__origin__") and t.__origin__ is typing.Literal


def is_or_contains_literal(t: TypeAnnotation) -> bool:
    """
    Determine if the given type is a Literal type or contains a Literal type.

    Example:
        ```python
        >>> from typing import Literal, Optional, Union
        >>> is_or_contains_literal(Literal[1, 2, 3])
        True
        >>> is_or_contains_literal(Union[int, Literal[1, 2]])
        True
        >>> is_or_contains_literal(Optional[Literal['a', 'b']])
        True
        >>> is_or_contains_literal(int)
        False
        ```
    """
    if is_direct_literal(t):
        return True

    return any(is_or_contains_literal(i) for i in typing.get_args(t))


def get_literal_choices(literal_t: TypeAnnotation) -> tuple[Hashable, ...]:
    """Get the options of a Python Literal."""
    literal_t = _unwrap_annotated(literal_t)
    if is_direct_literal(literal_t):
        return typing.get_args(literal_t)

    if is_union_type(literal_t):
        choices: list[Hashable] = []
        found = False
        for arg in _flatten_union_args(literal_t):
            unwrapped = _unwrap_annotated(arg)
            if is_direct_literal(unwrapped):
                found = True
                choices.extend(typing.get_args(unwrapped))

        if found:
            return tuple(choices)

    for i in typing.get_args(literal_t):
        unwrapped = _unwrap_annotated(i)
        if is_direct_literal(unwrapped):
            return typing.get_args(unwrapped)

    raise ValueError(f"{literal_t} is not a literal")


def literal_contains(literal_t: TypeAnnotation, value: Hashable) -> bool:
    """Check if a value is in a Python Literal."""
    if not is_direct_literal(literal_t):
        raise ValueError(f"{literal_t} is not a literal")

    values = get_literal_choices(literal_t)
    if not len(values):
        raise ValueError(f"{literal_t} has no values")

    return value in values


def get_choices(t: TypeAnnotation) -> tuple[Hashable, ...] | None:
    """
    Try to get the choices of a Literal or Enum type.
    Will also work with a Union type that contains Literal or Enum types.
    Returns None if the type is not a Literal or Enum.
    """
    t = _unwrap_annotated(t)
    if is_direct_literal(t):
        return get_literal_choices(t)

    if is_enum(t):
        return get_enum_choices(t)

    if is_union_type(t):
        choices: list[Hashable] = []
        has_choice_member = False
        for member in _flatten_union_args(t):
            member_choices = get_choices(member)
            if member_choices is not None:
                has_choice_member = True
                choices.extend(member_choices)

        if has_choice_member:
            return tuple(choices)

        return None

    return None


def type_origin(t: TypeAnnotation) -> TypeAnnotation | None:
    """
    A wrapper for typing.get_origin to get the origin of a type.

    Example:
        ```python
        >>> type_origin(list[list[str]])
        <class 'list'>
        >>> type_origin(dict[str, int])
        <class 'dict'>
        ```
    """
    return typing.get_origin(t)


def type_args(t: TypeAnnotation) -> tuple[TypeAnnotation, ...]:
    """
    A wrapper for typing.get_args to get the arguments of a type.

    Example:
        ```python
        >>> type_args(list[str])
        (<class 'str'>,)
        >>> type_args(dict[str, int])
        (<class 'str'>, <class 'int'>)
        >>> type_args(list[list[str]])
        (list[str],)
        ```
    """
    return typing.get_args(t)


__all__ = [
    "RuntimeValue",
    "TypeAnnotation",
    "get_choices",
    "get_enum_choices",
    "get_literal_choices",
    "is_direct_literal",
    "is_enum",
    "is_generic_alias",
    "is_iterable_type",
    "is_mapping_type",
    "is_or_contains_literal",
    "is_union_type",
    "literal_contains",
    "simplified_type_name",
    "type_args",
    "type_name",
    "type_origin",
    "type_simplified",
]
