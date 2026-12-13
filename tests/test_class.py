import asyncio
import functools
import threading
import types

import pytest
from examples import ExampleAsyncClass, ExampleClassA, ExampleClassC

from objinspect import Class

obj = Class(ExampleClassA)


def test_getitem():
    assert obj.get_method("__init__").name == "__init__"
    assert obj.has_init
    assert obj.get_method(0).name == "__init__"
    assert obj.get_method("method_1").name == "method_1"
    assert len(obj.methods) == 3

    with pytest.raises(IndexError):
        obj.get_method(3)

    with pytest.raises(TypeError):
        obj.get_method(3.3)

    with pytest.raises(KeyError):
        obj.get_method("abc")


def test_init():
    assert obj.has_init


def test_description():
    assert obj.description == "ExampleClassA dostring"


def test_methods_len():
    assert len(obj.methods) == 3


def test_init_2():
    with pytest.raises(ValueError, match="is not initialized"):
        obj.call_method("method_2")

    obj.init("a", 1)
    assert obj.instance.a == "a"
    assert obj.instance.b == 1
    assert obj.call_method("method_2") == "a1"


def test_instance():
    iobj = Class(ExampleClassA("a", 1))
    assert iobj.instance is not None
    assert iobj.is_initialized

    assert iobj.instance.a == "a"
    assert iobj.instance.b == 1
    assert len(iobj.methods) == 3
    assert iobj.call_method("method_2") == "a1"


def test_class_instance_initialization():
    instance = ExampleClassA("test", 123)
    cls = Class(instance)
    assert cls.is_initialized
    assert cls.instance == instance
    assert cls.name == "ExampleClassA instance"


def test_class_inheritance():
    cls = Class(ExampleClassC)
    inherited_methods = [method for method in cls.methods if method.is_inherited]
    assert any(method.name == "inherited_method" for method in inherited_methods)


def test_class_includes_classmethods_when_enabled():
    cls = Class(ExampleClassC, classmethod=True)
    assert "class_method" in [method.name for method in cls.methods]


def test_instance_classmethod_filter_only_excludes_classmethods():
    instance = ExampleClassC()
    cls = Class(instance, classmethod=False)
    method_names = [method.name for method in cls.methods]
    assert "public_method" in method_names
    assert "class_method" not in method_names


def test_instance_includes_static_methods():
    instance = ExampleClassC()
    cls = Class(instance)
    assert "static_method" in [method.name for method in cls.methods]


def test_private_filter_includes_private_methods_only_when_enabled():
    class PrivateExample:
        def public_method(self):
            return None

        def _protected_method(self):
            return None

        def __private_method(self):
            return None

    assert "__private_method" not in [method.name for method in Class(PrivateExample).methods]
    assert "__private_method" in [
        method.name for method in Class(PrivateExample, private=True).methods
    ]
    assert "_protected_method" not in [method.name for method in Class(PrivateExample).methods]
    assert "_protected_method" in [
        method.name for method in Class(PrivateExample, protected=True).methods
    ]


def test_classmethod_can_be_called_without_initialization():
    cls = Class(ExampleClassC, classmethod=True)
    assert cls.call_method("class_method") is None


def test_async_method_call_requires_initialization():
    cls = Class(ExampleAsyncClass, classmethod=True)
    with pytest.raises(ValueError, match="is not initialized"):
        asyncio.run(cls.call_method_async("async_instance_method", 3))


def test_async_static_and_class_methods_call_without_initialization():
    cls = Class(ExampleAsyncClass, classmethod=True)
    assert asyncio.run(cls.call_method_async("async_static_method", 4)) == 5
    assert asyncio.run(cls.call_method_async("async_class_method", "ok")) == "ExampleAsyncClass:ok"


def test_async_call_on_initialized_instance():
    cls = Class(ExampleAsyncClass)
    cls.init("pref")
    assert asyncio.run(cls.call_method_async("async_instance_method", 7)) == "pref:7"
    assert asyncio.run(cls.call_method_async("sync_method", 7)) == 14


def test_class_preserves_method_declaration_order():
    class OrderedCommands:
        def zebra(self):
            return "z"

        @staticmethod
        def alpha() -> str:
            return "a"

        @classmethod
        def middle(cls) -> str:
            return "m"

        def beta(self):
            return "b"

    expected = ["zebra", "alpha", "middle", "beta"]
    assert [m.name for m in Class(OrderedCommands, init=False).methods] == expected
    assert [m.name for m in Class(OrderedCommands(), init=False).methods] == expected


def test_class_preserves_declaration_order_with_inheritance_and_overrides():
    class Base:
        def base_z(self):
            return "bz"

        def shared(self):
            return "base"

        def base_a(self):
            return "ba"

    class Child(Base):
        def child_z(self):
            return "cz"

        def shared(self):
            return "child"

        def child_a(self):
            return "ca"

    expected = ["child_z", "shared", "child_a", "base_z", "base_a"]
    cls = Class(Child, init=False)
    assert [m.name for m in cls.methods] == expected
    assert cls.get_method("shared").call(Child()) == "child"

    inst = Class(Child(), init=False)
    assert [m.name for m in inst.methods] == expected
    assert inst.call_method("shared") == "child"


def test_instance_inspection_does_not_evaluate_properties():
    class WithExplodingProperty:
        def first(self):
            return 1

        @property
        def boom(self):
            raise RuntimeError("property should not be evaluated")

        def second(self):
            return 2

    cls = Class(WithExplodingProperty(), init=False)
    assert [m.name for m in cls.methods] == ["first", "second"]


def test_diamond_discovery_respects_mro_and_shadowing():
    class Root:
        def root(self):
            return "root"

        def shared(self):
            return "root"

        def hidden(self):
            return "hidden"

    class Left(Root):
        hidden = 1

        def left(self):
            return "left"

    class Right(Root):
        def shared(self):
            return "right"

        def right(self):
            return "right"

    class Child(Left, Right):
        def child(self):
            return "child"

    for target in (Child, Child()):
        cls = Class(target, init=False)
        assert [method.name for method in cls.methods] == [
            "child",
            "left",
            "shared",
            "right",
            "root",
        ]
        assert [method.name for method in Class(target, init=False, inherited=False).methods] == [
            "child"
        ]

    assert Class(Child(), init=False).call_method("shared") == "right"


def test_aliases_use_attribute_names_and_descriptor_metadata():
    class Commands:
        def original(self):
            return "instance"

        alias = original
        _protected = original
        static_alias = staticmethod(original)

        @classmethod
        def factory(cls) -> str:
            return cls.__name__

        class_alias = factory

    for target in (Commands, Commands()):
        cls = Class(target, init=False, protected=True)
        assert [method.name for method in cls.methods] == [
            "original",
            "alias",
            "_protected",
            "static_alias",
            "factory",
            "class_alias",
        ]
        assert cls.get_method("static_alias").is_static
        assert cls.get_method("class_alias").is_classmethod
        assert cls.get_method("_protected").is_protected
        assert cls.get_method("alias").attribute_name == "alias"
        assert cls.call_method("class_alias") == "Commands"
        assert "_protected" not in [method.name for method in Class(target, init=False).methods]
        assert "static_alias" not in [
            method.name for method in Class(target, init=False, static_methods=False).methods
        ]

    assert Class(Commands(), init=False).call_method("alias") == "instance"


def test_private_attribute_name_tracks_its_defining_class():
    class Base:
        def __secret(self):
            return "secret"

    class Child(Base):
        pass

    cls = Class(Child(), init=False, private=True)
    method = cls.get_method("__secret")
    assert method.attribute_name == "_Base__secret"
    assert method.is_private
    assert method.is_inherited
    assert cls.call_method("__secret") == "secret"
    assert Class(Child(), init=False, private=True, inherited=False).methods == []


def test_non_method_descriptors_are_never_evaluated():
    class ExplodingDescriptor:
        def __get__(self, instance, owner):
            raise AssertionError("descriptor was evaluated")

    class Commands:
        __slots__ = ()
        dynamic = ExplodingDescriptor()

        @functools.cached_property
        def cached(self):
            raise AssertionError("cached property was evaluated")

        def command(self):
            return "ok"

    for target in (Commands, Commands()):
        cls = Class(target, init=False)
        assert [method.name for method in cls.methods] == ["command"]


def test_partial_and_partialmethod_discovery_and_calls():
    def combine(left, right):
        return f"{left}:{right}"

    class Commands:
        fixed = functools.partial(combine, "fixed")

        def join(self, left, right):
            return f"{left}:{right}"

        prefixed = functools.partialmethod(join, "prefix")
        static_prefixed = functools.partialmethod(staticmethod(combine), "static")

    for target in (Commands, Commands()):
        cls = Class(target, init=False)
        assert [method.name for method in cls.methods] == [
            "fixed",
            "join",
            "prefixed",
            "static_prefixed",
        ]
        assert [param.name for param in cls.get_method("prefixed").params] == ["right"]
        assert cls.get_method("fixed").is_static
        assert cls.get_method("static_prefixed").is_static
        assert cls.call_method("fixed", "value") == "fixed:value"
        assert cls.call_method("static_prefixed", "value") == "static:value"

    assert Class(Commands(), init=False).call_method("prefixed", "value") == "prefix:value"


def test_instance_shadowing_and_dynamic_bound_methods():
    class Commands:
        def hidden(self):
            return "class"

        def original(self):
            return "original"

    instance = Commands()
    instance.hidden = None
    instance.dynamic = types.MethodType(Commands.original, instance)
    cls = Class(instance, init=False)
    assert [method.name for method in cls.methods] == ["original", "dynamic"]
    assert cls.call_method("dynamic") == "original"


def test_concurrent_class_init_runs_constructor_once():
    entered = threading.Event()
    release = threading.Event()
    init_calls: list[str] = []

    class Slow:
        def __init__(self, label: str):
            init_calls.append(label)
            entered.set()
            release.wait(timeout=5)
            self.label = label

        def get_label(self) -> str:
            return self.label

    cls = Class(Slow, init=False)
    gate = threading.Barrier(2)
    outcomes: list[tuple[str, str]] = []
    lock = threading.Lock()

    def worker(label: str):
        gate.wait(timeout=5)
        try:
            cls.init(label)

            with lock:
                outcomes.append((label, "ok"))
        except ValueError as e:
            with lock:
                outcomes.append((label, type(e).__name__))

    threads = [threading.Thread(target=worker, args=(lbl,)) for lbl in ("first", "second")]
    for t in threads:
        t.start()

    assert entered.wait(timeout=5)
    release.set()

    for t in threads:
        t.join(timeout=5)

    assert len(init_calls) == 1
    assert sorted(status for _, status in outcomes) == ["ValueError", "ok"]
    assert cls.is_initialized
    assert cls.call_method("get_label") == init_calls[0]


def test_class_as_str_plain_strips_ansi_from_docstrings():
    class Noisy:
        def run(self):
            return None

    Noisy.__doc__ = "Header \x1b[31mRED\x1b[0m"
    Noisy.run.__doc__ = "Step \x1b[32mOK\x1b[0m"

    rendered = Class(Noisy, init=False).as_str(color=False)
    assert "\x1b" not in rendered
    assert "Header RED" in rendered
    assert "Step OK" in rendered
