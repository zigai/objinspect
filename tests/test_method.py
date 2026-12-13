from examples import ExampleAsyncClass, ExampleClassC

from objinspect import Class
from objinspect.function import Function
from objinspect.method import Method, MethodFilter, split_args_kwargs


def test_method():
    assert Method(ExampleClassC.public_method, ExampleClassC).is_public
    assert Method(ExampleClassC._protected_method, ExampleClassC).is_protected
    assert Method(ExampleClassC.static_method, ExampleClassC).is_static
    assert Method(ExampleClassC.class_method, ExampleClassC).is_classmethod


def test_private_method_detection_and_inheritance():
    class PrivateExample:
        def __private_method(self):
            return None

    method = Method(PrivateExample.__dict__["_PrivateExample__private_method"], PrivateExample)
    assert method.is_private
    assert not method.is_protected
    assert not method.is_public
    assert not method.is_inherited


def test_method_inherited():
    assert Method(ExampleClassC.inherited_method, ExampleClassC).is_inherited
    assert not Method(ExampleClassC.public_method, ExampleClassC).is_inherited
    assert not Method(ExampleClassC._protected_method, ExampleClassC).is_inherited
    assert not Method(ExampleClassC.static_method, ExampleClassC).is_inherited
    assert not Method(ExampleClassC.class_method, ExampleClassC).is_inherited


def test_method_public():
    assert not Method(ExampleClassC._protected_method, ExampleClassC).is_public
    assert Method(ExampleClassC.public_method, ExampleClassC).is_public
    assert Method(ExampleClassC.static_method, ExampleClassC).is_public
    assert Method(ExampleClassC.class_method, ExampleClassC).is_public
    assert Method(ExampleClassC.inherited_method, ExampleClassC).is_public


def test_method_protected():
    assert Method(ExampleClassC._protected_method, ExampleClassC).is_protected
    assert not Method(ExampleClassC.public_method, ExampleClassC).is_protected
    assert not Method(ExampleClassC.static_method, ExampleClassC).is_protected
    assert not Method(ExampleClassC.class_method, ExampleClassC).is_protected
    assert not Method(ExampleClassC.inherited_method, ExampleClassC).is_protected


def test_method_static():
    assert Method(ExampleClassC.static_method, ExampleClassC).is_static
    assert not Method(ExampleClassC.public_method, ExampleClassC).is_static
    assert not Method(ExampleClassC.class_method, ExampleClassC).is_static
    assert not Method(ExampleClassC.inherited_method, ExampleClassC).is_static
    assert not Method(ExampleClassC._protected_method, ExampleClassC).is_static


def test_class_method():
    assert Method(ExampleClassC.class_method, ExampleClassC).is_classmethod
    assert not Method(ExampleClassC.public_method, ExampleClassC).is_classmethod
    assert not Method(ExampleClassC.static_method, ExampleClassC).is_classmethod
    assert not Method(ExampleClassC.inherited_method, ExampleClassC).is_classmethod
    assert not Method(ExampleClassC._protected_method, ExampleClassC).is_classmethod


def test_extractor():
    ALL_METHODS = Class(ExampleClassC).methods
    assert "__init__" not in [i.name for i in MethodFilter(init=False).extract(ALL_METHODS)]
    assert "public_method" not in [i.name for i in MethodFilter(public=False).extract(ALL_METHODS)]
    assert "__private_method" not in [
        i.name for i in MethodFilter(private=False).extract(ALL_METHODS)
    ]
    assert "_protected_method" not in [
        i.name for i in MethodFilter(protected=False).extract(ALL_METHODS)
    ]
    assert "static_method" not in [
        i.name for i in MethodFilter(static_methods=False).extract(ALL_METHODS)
    ]
    assert "inherited_method" not in [
        i.name for i in MethodFilter(inherited=False).extract(ALL_METHODS)
    ]


def test_async_methods():
    assert Method(ExampleAsyncClass.async_instance_method, ExampleAsyncClass).is_coroutine
    assert Method(ExampleAsyncClass.async_static_method, ExampleAsyncClass).is_coroutine
    assert Method(ExampleAsyncClass.async_class_method, ExampleAsyncClass).is_coroutine
    assert Method(ExampleAsyncClass.async_static_method, ExampleAsyncClass).is_static
    assert Method(ExampleAsyncClass.async_class_method, ExampleAsyncClass).is_classmethod


def test_split_args_kwargs_handles_variadics_and_defaults():
    def call(first, second=2, *args: object, third=3, **kwargs):
        return (first, second, args, third, kwargs)

    func = Function(call)
    full = {"first": 1, "second": 2, "args": (4, 5), "third": 3, "kwargs": {"extra": 6}}
    args, kwargs = split_args_kwargs(full, func)
    assert call(*args, **kwargs) == (1, 2, (4, 5), 3, {"extra": 6})

    partial = {"first": 1, "args": (4, 5), "kwargs": {"extra": 6}}
    args, kwargs = split_args_kwargs(partial, func)
    assert call(*args, **kwargs) == (1, 2, (4, 5), 3, {"extra": 6})

    minimal = {"first": 1}
    args, kwargs = split_args_kwargs(minimal, func)
    assert call(*args, **kwargs) == (1, 2, (), 3, {})


def test_split_args_kwargs_handles_positional_only_and_kw_only():
    def pos_only(a, b=2, /, c=3, *, d=4):
        return (a, b, c, d)

    func = Function(pos_only)
    args, kwargs = split_args_kwargs({"a": 1, "c": 30}, func)
    assert pos_only(*args, **kwargs) == (1, 2, 30, 4)
