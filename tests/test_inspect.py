import contextlib
import functools
import io
import math
from pathlib import Path

from examples import (
    ExampleAsyncClass,
    ExampleClassA,
    ExampleClassC,
    async_example_function,
    example_function,
)

from objinspect import Class, Function, Method, inspect, pdir, prettydir


def test_correct_return_types():
    assert isinstance(inspect(ExampleClassA("a", 1).method_1), Method)
    assert isinstance(inspect(example_function), Function)
    assert isinstance(inspect(async_example_function), Function)
    assert isinstance(inspect(ExampleAsyncClass.async_instance_method), Method)
    assert isinstance(inspect(ExampleClassA), Class)
    assert isinstance(inspect(lambda x: x), Function)


def test_method_of_instance():
    obj = inspect(ExampleClassA("a", 1).method_1)
    assert isinstance(obj, Method)


def test_inspect_classmethod_flag():
    default_obj = inspect(ExampleClassC)
    assert "class_method" not in [method.name for method in default_obj.methods]

    enabled_obj = inspect(ExampleClassC, classmethod=True)
    assert "class_method" in [method.name for method in enabled_obj.methods]


def test_inspect_async_metadata():
    assert inspect(async_example_function).is_coroutine
    assert inspect(ExampleAsyncClass.async_static_method).is_coroutine
    assert inspect(ExampleAsyncClass.async_class_method).is_coroutine


def test_inspect_builtin_function_and_methods():
    assert isinstance(inspect(math.pow), Function)
    assert isinstance(inspect([].append), Method)
    assert isinstance(inspect(list.append), Method)


def test_inspect_partial_uses_wrapped_function_metadata():
    obj = inspect(functools.partial(example_function, c=2))
    assert isinstance(obj, Function)
    assert obj.name == "example_function"
    assert obj.description == "example_function dostring"
    assert obj.get_param("c").default == 2
    assert obj.call(1) == 4


def test_prettydir_exports_are_available_from_package_root():
    assert callable(pdir)
    assert callable(prettydir)


def test_inspect_local_class_method_is_classified_as_method():
    def make_local():
        def plain_local(x: int) -> int:
            return x

        class Local:
            def meth(self, a: int) -> int:
                return a

            @staticmethod
            def smeth(a: int) -> int:
                return a

            class Nested:
                def nmeth(self) -> int:
                    return 1

        return Local, plain_local

    Local, plain_local = make_local()
    assert isinstance(inspect(Local.meth), Method)
    assert isinstance(inspect(Local.smeth), Method)
    assert isinstance(inspect(Local.Nested.nmeth), Method)
    assert type(inspect(plain_local)) is Function


def test_prettydir_separates_variables_methods_and_functions_and_skips_errors():
    class Settings:
        retries = 3
        label = "ready"

        def run(self):
            return None

        @property
        def broken(self):
            raise RuntimeError("detached instance")

    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        pdir(Settings(), color=False)

    out = buf.getvalue()
    assert "Variables:" in out
    assert "retries = 3" in out
    assert "label = 'ready'" in out
    assert "Methods:" in out
    assert "Functions:" not in out
    assert out.count("run") == 1

    mod_buf = io.StringIO()
    with contextlib.redirect_stdout(mod_buf):
        pdir(math, color=False)

    mod_out = mod_buf.getvalue()
    assert "Functions:" in mod_out
    assert "Variables:" in mod_out
    assert "pi =" in mod_out


def test_py_typed_marker_present():
    assert (Path(__file__).resolve().parent.parent / "objinspect" / "py.typed").is_file()
