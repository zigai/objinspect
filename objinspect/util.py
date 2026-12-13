import inspect
import math
import textwrap
from collections.abc import Callable
from types import FunctionType
from typing import TypeAlias

from stdl.st import TextStyle, with_style

from objinspect.constants import EMPTY
from objinspect.typing import RuntimeValue, TypeAnnotation, simplified_type_name, type_name


def call_method(
    obj: RuntimeValue,
    name: str,
    args: tuple[RuntimeValue, ...] = (),
    kwargs: dict[str, RuntimeValue] | None = None,
) -> RuntimeValue:
    """
    Call a method with the given name on the given object.

    Args:
        obj (object): The object to call the method on.
        name (str): The name of the method to call.
        args (tuple, optional): The positional arguments to pass to the method.
        kwargs (dict, optional): The keyword arguments to pass to the method.

    Returns:
        object: The result of calling the method.

    Example:
        ```python
        >>> import math
        >>> call_method(math, "pow", args=(2, 2))
        4.0
        ```
    """
    kwargs = kwargs or {}
    return getattr(obj, name)(*args, **kwargs)


async def call_method_async(
    obj: RuntimeValue,
    name: str,
    args: tuple[RuntimeValue, ...] = (),
    kwargs: dict[str, RuntimeValue] | None = None,
) -> RuntimeValue:
    """
    Call a method with the given name on the given object and await when needed.

    Args:
        obj (object): The object to call the method on.
        name (str): The name of the method to call.
        args (tuple, optional): The positional arguments to pass to the method.
        kwargs (dict, optional): The keyword arguments to pass to the method.

    Returns:
        object: The result of calling the method.
    """
    kwargs = kwargs or {}
    result = getattr(obj, name)(*args, **kwargs)
    if inspect.isawaitable(result):
        return await result

    return result


def get_uninherited_methods(cls: type) -> list[str]:
    """Get the methods of a class that are not inherited from its parent classes."""
    return [
        name
        for name, method in cls.__dict__.items()
        if isinstance(method, (FunctionType, classmethod, staticmethod))
    ]


ParameterKind: TypeAlias = inspect._ParameterKind  # noqa: SLF001
ArgumentDef: TypeAlias = (
    tuple[TypeAnnotation]
    | tuple[TypeAnnotation, RuntimeValue]
    | tuple[TypeAnnotation, RuntimeValue, ParameterKind]
)
_VALID_PARAMETER_KINDS = {
    inspect.Parameter.POSITIONAL_ONLY,
    inspect.Parameter.POSITIONAL_OR_KEYWORD,
    inspect.Parameter.VAR_POSITIONAL,
    inspect.Parameter.KEYWORD_ONLY,
    inspect.Parameter.VAR_KEYWORD,
}


def _is_literal_default(value: RuntimeValue) -> bool:
    if value is None or type(value) in {bool, int, str, bytes}:
        return True
    if type(value) is float:
        return math.isfinite(value)

    return False


def _parse_argument_def(
    name: str,
    arg_def: ArgumentDef,
) -> tuple[str, TypeAnnotation, RuntimeValue, ParameterKind]:
    if name.startswith("**"):
        clean_name = name[2:]
        inferred_kind = inspect.Parameter.VAR_KEYWORD
    elif name.startswith("*"):
        clean_name = name[1:]
        inferred_kind = inspect.Parameter.VAR_POSITIONAL
    else:
        clean_name = name
        inferred_kind = inspect.Parameter.POSITIONAL_OR_KEYWORD

    if len(arg_def) == 1:
        arg_type, default, kind = arg_def[0], EMPTY, inferred_kind
    elif len(arg_def) == 2:
        arg_type, default, kind = arg_def[0], arg_def[1], inferred_kind
    elif len(arg_def) == 3:
        arg_type, default, kind = arg_def
        if inferred_kind not in {inspect.Parameter.POSITIONAL_OR_KEYWORD, kind}:
            raise ValueError(
                f"Conflicting parameter kind for {name!r}: prefix implies {inferred_kind.name}, got {kind!r}"
            )
    else:
        raise ValueError(f"Invalid annotations for argument {name}: {arg_def}")

    if kind not in _VALID_PARAMETER_KINDS:
        raise ValueError(f"Unsupported parameter kind for {clean_name!r}: {kind!r}")

    if not isinstance(kind, inspect._ParameterKind):  # noqa: SLF001
        kind = inspect._ParameterKind(kind)  # noqa: SLF001

    return clean_name, arg_type, default, kind


def _validate_argument_transition(
    clean_name: str,
    default: RuntimeValue,
    kind: ParameterKind,
    *,
    max_kind: ParameterKind,
    seen_defaulted_positional: bool,
    seen_var_positional: bool,
    seen_var_keyword: bool,
) -> tuple[bool, bool, bool]:
    if seen_var_keyword:
        raise ValueError(f"Parameter {clean_name!r} cannot follow **var_keyword parameter")

    if kind < max_kind:
        raise ValueError(
            f"Parameter {clean_name!r} ({kind.name}) cannot follow {max_kind.name} parameter"
        )

    if kind in {inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD}:
        if default is EMPTY and seen_defaulted_positional:
            raise ValueError(f"Non-default parameter {clean_name!r} follows default parameter")

        seen_defaulted_positional = seen_defaulted_positional or default is not EMPTY
    elif kind == inspect.Parameter.VAR_POSITIONAL:
        if seen_var_positional:
            raise ValueError(f"Duplicate *args parameter {clean_name!r}")
        if default is not EMPTY:
            raise ValueError(f"Var-positional parameter {clean_name!r} cannot have a default")

        seen_var_positional = True
    elif kind == inspect.Parameter.VAR_KEYWORD:
        if default is not EMPTY:
            raise ValueError(f"Var-keyword parameter {clean_name!r} cannot have a default")

        seen_var_keyword = True

    return seen_defaulted_positional, seen_var_positional, seen_var_keyword


def _parse_arguments(
    args: dict[str, ArgumentDef],
) -> list[tuple[str, TypeAnnotation, RuntimeValue, ParameterKind]]:
    parsed: list[tuple[str, TypeAnnotation, RuntimeValue, ParameterKind]] = []
    seen_names: set[str] = set()
    max_kind = inspect.Parameter.POSITIONAL_ONLY
    seen_defaulted_positional = False
    seen_var_positional = False
    seen_var_keyword = False

    for raw_name, arg_def in args.items():
        clean_name, arg_type, default, kind = _parse_argument_def(raw_name, arg_def)
        if clean_name in seen_names:
            raise ValueError(f"Duplicate parameter name: {clean_name!r}")

        seen_names.add(clean_name)
        seen_defaulted_positional, seen_var_positional, seen_var_keyword = (
            _validate_argument_transition(
                clean_name,
                default,
                kind,
                max_kind=max_kind,
                seen_defaulted_positional=seen_defaulted_positional,
                seen_var_positional=seen_var_positional,
                seen_var_keyword=seen_var_keyword,
            )
        )
        max_kind = kind
        parsed.append((clean_name, arg_type, default, kind))

    return parsed


def _build_argument_signature(
    parsed_args: list[tuple[str, TypeAnnotation, RuntimeValue, ParameterKind]],
) -> str:
    arg_str: list[str] = []
    seen_pos_only = False
    emitted_slash = False
    emitted_star = False

    for arg_name, _arg_type, default, kind in parsed_args:
        if seen_pos_only and not emitted_slash and kind != inspect.Parameter.POSITIONAL_ONLY:
            arg_str.append("/")
            emitted_slash = True

        if kind == inspect.Parameter.POSITIONAL_ONLY:
            seen_pos_only = True
        elif kind == inspect.Parameter.KEYWORD_ONLY and not emitted_star:
            arg_str.append("*")
            emitted_star = True

        if kind == inspect.Parameter.VAR_POSITIONAL:
            arg_repr = f"*{arg_name}"
            emitted_star = True
        elif kind == inspect.Parameter.VAR_KEYWORD:
            arg_repr = f"**{arg_name}"
        else:
            arg_repr = arg_name

        if default is not EMPTY:
            default_repr = repr(default) if _is_literal_default(default) else "None"
            arg_repr += f" = {default_repr}"

        arg_str.append(arg_repr)

    if seen_pos_only and not emitted_slash:
        arg_str.append("/")

    return ", ".join(arg_str)


def _build_function_source(
    *,
    name: str,
    parsed_args: list[tuple[str, TypeAnnotation, RuntimeValue, ParameterKind]],
    body: str | list[str],
    docstring: str | None,
) -> str:
    arg_str_final = _build_argument_signature(parsed_args)

    if isinstance(body, str):
        body_lines = textwrap.dedent(body).strip("\n").splitlines()
        if not body_lines:
            body_lines = [body]
    else:
        body_lines = body

    body_str = "\n    ".join(body_lines)
    function_source = f"def {name}({arg_str_final}):"
    if docstring:
        function_source += f"\n    {docstring!r}"

    function_source += f"\n    {body_str}"

    return function_source


def create_function(
    name: str,
    args: dict[str, ArgumentDef],
    body: str | list[str],
    globs: dict[str, RuntimeValue],
    return_type: TypeAnnotation = EMPTY,
    docstring: str | None = None,
) -> Callable[..., RuntimeValue]:
    """
    Create a function with the given name, arguments, body, and globals.

    Args:
        name (str): The name of the function.
        args (dict): A dictionary mapping argument names to tuples of `(type,)`, `(type, default)`, or `(type, default, kind)`.
        body (str | list): The body of the function. If a string, it will be split by newlines.
        globs (dict): The globals to use when executing the function.
        return_type (Any, optional): The return type of the function.
        docstring (str, optional): The docstring of the function.

    Example:
        ```python
        >>> add = create_function(
        ...     name="add",
        ...     args={
        ...         "a": (int, None),
        ...         "b": (int, 2),
        ...     },
        ...     body=[
        ...         "result = a + b",
        ...         "return result",
        ...          ],
        ...     docstring="Adds two numbers together. If b is not provided, defaults to 2.",
        ...     globs=globals(),
        ...   )
        >>> add(2, 2)
        4
        ```
    """
    parsed_args = _parse_arguments(args)
    func_str = _build_function_source(
        name=name,
        parsed_args=parsed_args,
        body=body,
        docstring=docstring,
    )
    code_obj = compile(func_str, "<string>", "exec")
    local_ns: dict[str, object] = {}
    exec(code_obj, globs, local_ns)  # noqa: S102  # required for runtime function definition
    func = local_ns[name]
    if not isinstance(func, FunctionType):
        raise TypeError(f"Expected generated function {name!r}, got {type(func)!r}")

    annotations: dict[str, object] = {}
    pos_defaults: list[RuntimeValue] = []
    kw_defaults: dict[str, RuntimeValue] = {}
    for arg_name, arg_type, default, kind in parsed_args:
        if arg_type is not EMPTY:
            annotations[arg_name] = arg_type

        if default is not EMPTY:
            if kind in {
                inspect.Parameter.POSITIONAL_ONLY,
                inspect.Parameter.POSITIONAL_OR_KEYWORD,
            }:
                pos_defaults.append(default)
            elif kind == inspect.Parameter.KEYWORD_ONLY:
                kw_defaults[arg_name] = default

    if return_type is not EMPTY:
        annotations["return"] = return_type

    func.__annotations__ = annotations
    func.__defaults__ = tuple(pos_defaults) if pos_defaults else None
    func.__kwdefaults__ = kw_defaults or None

    return func


def colored_type(
    t: TypeAnnotation,
    style: TextStyle,
    simplify: bool = True,
) -> str:
    """
    Return a colored string representation of a type.

    Args:
        t (type): The type to format.
        style (TextStyle): The text style (color) to apply.
        simplify (bool, optional): Whether to simplify the type name. Defaults to True.
    """
    text = type_name(t)
    if simplify:
        text = simplified_type_name(text)

    NO_COLOR_CHARS = "[](){}|,?"
    colored_segments: list[str] = []
    current_segment: list[str] = []
    for char in text:
        if char in NO_COLOR_CHARS:
            if current_segment:
                colored_segments.append(with_style("".join(current_segment), style))
                current_segment.clear()

            colored_segments.append(char)
        else:
            current_segment.append(char)

    if current_segment:
        colored_segments.append(with_style("".join(current_segment), style))

    return "".join(colored_segments)


__all__ = [
    "call_method",
    "call_method_async",
    "colored_type",
    "create_function",
    "get_uninherited_methods",
]
