import asyncio
import inspect
import os
from pathlib import Path

import pytest
from examples import async_example_function, example_function
from stdl.st import ansi_strip

from objinspect.constants import EMPTY
from objinspect.function import Function
from objinspect.parameter import Parameter

func = Function(example_function)


def test_params_len():
    assert len(func._parameters) == 3


def test_getitem():
    assert func.get_param(0).name == "a"
    assert func.get_param(1).name == "b"
    assert func.get_param(2).name == "c"
    assert func.get_param("a").name == "a"
    assert func.get_param("b").name == "b"
    assert func.get_param("c").name == "c"
    assert func.return_type is int

    with pytest.raises(IndexError):
        func.get_param(3)

    with pytest.raises(TypeError):
        func.get_param(3.3)

    with pytest.raises(KeyError):
        func.get_param("d")


def test_type_inference():
    assert func.get_param("a").type is EMPTY
    assert func.get_param("b").type is type(None)
    assert func.get_param("c").type is int


def test_descriptions():
    assert func.has_docstring
    assert func.description == "example_function dostring"
    assert func.get_param("a").description == "Argument a"
    assert func.get_param("b").description == "Argument b. Defaults to None."
    assert func.get_param("c").description == "Argument c. Defaults to 4."


def test_is_param_typed():
    assert not func.get_param("a").is_typed
    assert func.get_param("b").is_typed
    assert func.get_param("c").is_typed


def test_is_param_optional():
    assert not func.get_param("a").is_optional
    assert func.get_param("b").is_optional
    assert func.get_param("c").is_optional


def test_call():
    from math import pow as math_pow

    assert Function(math_pow).call(2, 2) == 4


def test_async():
    async_func = Function(async_example_function)

    assert not func.is_coroutine
    assert async_func.is_coroutine


def test_call_async_with_sync_function():
    from math import pow as math_pow

    assert asyncio.run(Function(math_pow).call_async(2, 2)) == 4


def test_call_async_with_async_function():
    assert asyncio.run(Function(async_example_function).call_async(3)) == 4


def test_parameter_as_str_formatting_variadics_and_defaults():
    typed = Parameter("x", inspect.Parameter.POSITIONAL_OR_KEYWORD, annotation=int, default=3)
    assert typed.as_str(color=False) == "x: int = 3"
    assert ansi_strip(typed.as_str(color=True)) == "x: int = 3"

    generic = Parameter("y", inspect.Parameter.POSITIONAL_OR_KEYWORD, annotation=list[int])
    assert generic.as_str(color=False) == "y: list[int]"

    args_param = Parameter.from_inspect_param(
        inspect.Parameter("args", inspect.Parameter.VAR_POSITIONAL)
    )
    kwargs_param = Parameter.from_inspect_param(
        inspect.Parameter("kwargs", inspect.Parameter.VAR_KEYWORD, annotation=int)
    )
    assert args_param.as_str(color=False) == "*args"
    assert kwargs_param.as_str(color=False) == "**kwargs: int"


def test_parameter_as_str_handles_surrogate_paths_and_newlines():
    bad_path = Path(os.fsdecode(b"/tmp/bad\xffname"))
    path_param = Parameter(
        "p", inspect.Parameter.POSITIONAL_OR_KEYWORD, annotation=Path, default=bad_path
    )
    rendered = path_param.as_str(color=False)
    assert "\n" not in rendered
    rendered.encode("utf-8")

    str_param = Parameter(
        "s", inspect.Parameter.POSITIONAL_OR_KEYWORD, annotation=str, default="a\nb"
    )
    assert str_param.as_str(color=False) == "s: str = 'a\\nb'"


def test_parameter_dict_roundtrip_preserves_untyped_default():
    param = Parameter("x", inspect.Parameter.POSITIONAL_OR_KEYWORD, default=5, infer_type=False)
    assert param.type is EMPTY
    restored = Parameter(**param.dict)
    assert restored.type is EMPTY
    assert not restored.is_typed
    assert restored.dict == param.dict


def test_function_as_str_plain_parentheses_generics_and_control_char_sanitization():
    class Widget:
        pass

    def build(count: int) -> list[Widget]:
        return []

    def pair() -> tuple[int, ...]:
        return ()

    def noisy(x):
        return x

    noisy.__doc__ = "fine \x1b[31mRED\x1b[0m text\x07"

    assert (
        Function(build).as_str(color=False, description=False)
        == "build(count: int) -> list[Widget]"
    )
    assert Function(pair).as_str(color=False, description=False) == "pair() -> tuple[int, ...]"

    noisy_rendered = Function(noisy).as_str(color=False)
    assert "\x1b" not in noisy_rendered
    assert "\x07" not in noisy_rendered
    assert "fine RED text" in noisy_rendered
