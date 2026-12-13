import asyncio
import enum
import inspect as py_inspect
import threading

import pytest
from examples import ExampleAsyncClass

from objinspect import inspect
from objinspect.constants import EMPTY
from objinspect.util import call_method_async, create_function


class TestCreateFunction:
    def test_function_creation_with_valid_input(self):
        def mock_function(a, b):
            return a + b

        add = create_function(
            name="add",
            args={"a": (int, None), "b": (int, None)},
            body="return a + b",
            globs=globals(),
        )
        assert add(1, 2) == mock_function(1, 2)

    def test_function_with_defaults(self):
        add = create_function(
            name="add", args={"a": (int, 1), "b": (int, 2)}, body="return a + b", globs=globals()
        )
        assert add() == 3
        assert add(2) == 4
        assert add(b=3) == 4

    def test_globals_setup(self):
        globals_dict = {"external_var": 10}
        use_globals = create_function(
            name="use_globals", args={}, body="return external_var", globs=globals_dict
        )
        assert use_globals() == 10

    def test_return_type_handling(self):
        str_func = create_function(
            name="return_str", args={}, body='return "test"', globs=globals(), return_type=str
        )
        assert isinstance(str_func(), str)

    def test_docstring_assignment(self):
        func_with_docstring = create_function(
            name="func_with_docstring",
            args={},
            body="pass",
            globs=globals(),
            docstring="This is a test function.",
        )
        assert func_with_docstring.__doc__ == "This is a test function."

    def test_error_on_invalid_input(self):
        with pytest.raises(SyntaxError):
            create_function(name="1_invalid", args={}, body="pass", globs=globals())

    def test_body_execution(self):
        increment = create_function(
            name="increment", args={"x": (int,)}, body="return x + 1", globs=globals()
        )
        assert increment(1) == 2

    def test_edge_cases(self):
        nop = create_function(name="nop", args={}, body="pass", globs=globals())
        assert nop() is None

    def test_multiline_string_body(self):
        increment = create_function(
            name="increment",
            args={"value": (int,)},
            body="result = value + 1\nreturn result",
            globs={},
        )
        assert increment(1) == 2

    def test_enum_default_argument(self):
        class Color(enum.Enum):
            RED = 1
            BLUE = 2

        class Code(enum.IntEnum):
            OK = 200

        class Mode(enum.StrEnum):
            FAST = "fast"

        class Perm(enum.IntFlag):
            READ = 1

        pick = create_function(
            "pick",
            {
                "a": (Color, Color.RED),
                "b": (Color, Color.BLUE, py_inspect.Parameter.KEYWORD_ONLY),
                "c": (Code, Code.OK, py_inspect.Parameter.KEYWORD_ONLY),
                "d": (Mode, Mode.FAST, py_inspect.Parameter.KEYWORD_ONLY),
                "e": (Perm, Perm.READ, py_inspect.Parameter.KEYWORD_ONLY),
            },
            ["return (a, b, c, d, e)"],
            {"Color": Color, "Code": Code, "Mode": Mode, "Perm": Perm},
        )
        assert pick() == (Color.RED, Color.BLUE, Code.OK, Mode.FAST, Perm.READ)

    def test_docstring_with_backslashes_and_quotes(self):
        for doc in (
            r"reads C:\new\test\file.py",
            'has """triple""" quotes and trailing \\',
            'trailing quote"',
        ):
            fn = create_function(name="wp", args={}, body="pass", globs={}, docstring=doc)
            assert fn.__doc__ == doc

    def test_parameter_kinds_and_validation(self):
        def template(a, b=1, /, c=2, *rest: object, d=3, **kw):
            return (a, b, c, rest, d, kw)

        args = {p.name: (p.type, p.default, p.kind) for p in inspect(template).params}
        rebuilt = create_function(
            "rebuilt",
            args,
            "return (a, b, c, rest, d, kw)",
            {},
        )
        assert [p.kind for p in inspect(rebuilt).params] == [
            p.kind for p in inspect(template).params
        ]
        assert rebuilt(10) == (10, 1, 2, (), 3, {})
        assert rebuilt(10, 20, 30, 40, d=50, extra=60) == (10, 20, 30, (40,), 50, {"extra": 60})

        with pytest.raises(ValueError, match="follows default"):
            create_function(
                "bad_order",
                {"b": (int, 1), "rest": (EMPTY,)},
                "return None",
                {},
            )

        with pytest.raises(ValueError, match="Unsupported parameter kind"):
            create_function(
                "bad_kind",
                {"a": (int, EMPTY, 99)},
                "return a",
                {},
            )

    def test_concurrent_same_name_create_function_isolated(self):
        shared: dict[str, object] = {}
        barrier = threading.Barrier(2)
        results: dict[str, object] = {}

        def make(key: str, offset: int):
            barrier.wait(timeout=5)
            results[key] = create_function(
                "f",
                {"x": (int,)},
                f"return x + {offset}",
                shared,
            )

        threads = [
            threading.Thread(target=make, args=("a", 100)),
            threading.Thread(target=make, args=("b", 200)),
        ]
        for t in threads:
            t.start()

        for t in threads:
            t.join(timeout=5)

        fn_a = results["a"]
        fn_b = results["b"]
        assert fn_a is not fn_b
        assert fn_a(1) == 101
        assert fn_b(1) == 201
        assert "f" not in shared


def test_call_method_async_with_async_method():
    obj = ExampleAsyncClass("util")
    assert asyncio.run(call_method_async(obj, "async_instance_method", args=(2,))) == "util:2"


def test_call_method_async_with_sync_method():
    obj = ExampleAsyncClass()
    assert asyncio.run(call_method_async(obj, "sync_method", args=(3,))) == 6
