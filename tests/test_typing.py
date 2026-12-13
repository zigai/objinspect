import datetime
import pathlib
import typing
from collections import OrderedDict, defaultdict
from enum import Enum, Flag, auto
from typing import (
    Annotated,
    Any,
    Callable,
    DefaultDict,
    Dict,
    List,
    Literal,
    Optional,
    Set,
    Tuple,
    Union,
)

import pytest
from stdl.st import TextStyle, ansi_strip

from objinspect.typing import (
    get_choices,
    get_enum_choices,
    get_literal_choices,
    is_direct_literal,
    is_enum,
    is_generic_alias,
    is_iterable_type,
    is_mapping_type,
    is_or_contains_literal,
    is_union_type,
    literal_contains,
    simplified_type_name,
    type_name,
    type_simplified,
)
from objinspect.util import colored_type


class TestIsDirectLiteral:
    def test_literal_type_check(self):
        assert is_direct_literal(typing.Literal["a", "b"])

    def test_nested_literal_type_check(self):
        assert not is_direct_literal(int | typing.Literal["a", "b"])

    def test_literal_or_none(self):
        assert not is_direct_literal(typing.Literal["b"] | None)

    def test_basic_type_as_literal(self):
        assert not is_direct_literal(str)

    def test_literal_as_literal(self):
        assert not is_direct_literal(typing.Literal)


class TestIsLiteral:
    def test_literal_type(self):
        assert is_or_contains_literal(typing.Literal["a", "b"])

    def test_non_literal_type(self):
        assert not is_or_contains_literal(int)

    def test_nested_literal_type(self):
        nested_literal = list[typing.Literal["a", "b"]]
        assert is_or_contains_literal(nested_literal)

    def test_literal_or_none(self):
        literal_or_none = typing.Literal["a", "b"] | None
        assert is_or_contains_literal(literal_or_none)

    def test_composite_without_literal(self):
        composite_without_literal = int | str
        assert not is_or_contains_literal(composite_without_literal)


class TestLiteralContains:
    def test_value_matches_literal(self):
        assert literal_contains(typing.Literal["a", "b", "c"], "a")

    def test_value_does_not_match_literal(self):
        assert not literal_contains(typing.Literal["a", "b", "c"], "d")

    def test_invalid_literal_type(self):
        with pytest.raises(ValueError, match="is not a literal"):
            literal_contains(int, 1)

    def test_none_value(self):
        assert not literal_contains(typing.Literal["a", "b", "c"], None)

    def test_complex_value(self):
        class CustomClass:
            pass

        assert not literal_contains(typing.Literal["a", "b", "c"], CustomClass())

    def test_empty_literal(self):
        with pytest.raises(ValueError, match="has no values"):
            literal_contains(typing.Literal[()], "a")


class TestGetLiteralChoices:
    def test_get_choices_from_literal(self):
        assert get_literal_choices(typing.Literal["a", "b"]) == ("a", "b")

    def test_invalid_literal_type_for_choices(self):
        with pytest.raises(ValueError, match="is not a literal"):
            get_literal_choices(int)

    def test_empty_literal_for_choices(self):
        with pytest.raises(ValueError, match="is not a literal"):
            get_literal_choices(typing.Literal)


class TestIsIterableType:
    def test_is_iterable_type_simple(self):
        assert not is_iterable_type(int)
        assert is_iterable_type(list)
        assert is_iterable_type(str)
        assert is_iterable_type(dict)
        assert is_iterable_type(set)
        assert is_iterable_type(tuple)

    def test_is_iterable_type_alias(self):
        assert is_iterable_type(list[int])
        assert is_iterable_type(list[int | float])
        assert is_iterable_type(tuple[int])

    def test_is_iterable_type_typing(self):
        assert is_iterable_type(typing.List)
        assert is_iterable_type(typing.Dict)
        assert is_iterable_type(typing.Sequence)
        assert is_iterable_type(typing.Set)
        assert is_iterable_type(typing.Deque)


class TestIsMappingType:
    def test_is_mapping_type_typing(self):
        assert is_mapping_type(OrderedDict)
        assert is_mapping_type(defaultdict)
        assert is_mapping_type(typing.Dict)
        assert is_mapping_type(typing.Mapping)
        assert is_mapping_type(typing.OrderedDict)
        assert is_mapping_type(typing.DefaultDict)

    def test_is_mapping_type_simple(self):
        assert not is_mapping_type(int)
        assert not is_mapping_type(list)
        assert not is_mapping_type(str)
        assert is_mapping_type(dict)

    def test_is_mapping_type_alias(self):
        assert is_mapping_type(dict[str, int])
        assert is_mapping_type(dict[str, int | float])


class TestIsGenericAlias:
    @pytest.fixture
    def generic_types(self):
        return [
            List[int],
            Dict[str, int],
            Tuple[str, int],
            Set[float],
            List[Dict[str, Set[int]]],
            defaultdict[str, int],
            DefaultDict[str, int],
            OrderedDict[str, int],
        ]

    def test_positive_cases(self, generic_types):
        for type_hint in generic_types:
            print(type(List[int]))
            print(type(List))
            assert is_generic_alias(type_hint)

    def test_negative_cases(self):
        non_generic_types = [int, str, List, Dict, Union[int, str], Any]
        for type_hint in non_generic_types:
            print(type(List[int]))
            print(type(List))
            assert not is_generic_alias(type_hint)

    def test_custom_generic(self):
        from typing import Generic, TypeVar

        T = TypeVar("T")

        class MyGeneric(Generic[T]):
            pass

        assert is_generic_alias(MyGeneric[int])
        assert not is_generic_alias(MyGeneric)

    def test_edge_cases(self):
        assert not is_generic_alias(None)
        assert not is_generic_alias(...)  # Ellipsis
        assert not is_generic_alias(type(None))


class TestIsUnionType:
    @pytest.fixture
    def union_types(self):
        return {
            "simple_union": int | str,
            "multi_union": int | str | float,
            "optional": int | None,
            "nested_union": int | str | float,
        }

    def test_positive_cases(self, union_types):
        for type_hint in union_types.values():
            assert is_union_type(type_hint)

    def test_negative_cases(self):
        non_union_types = [int, str, list[int], dict[str, int], Any]
        for type_hint in non_union_types:
            assert not is_union_type(type_hint)

    def test_new_union_syntax(self):
        assert is_union_type(int | str)
        assert is_union_type(int | str | float)
        assert not is_union_type(int | int)  # same as just int

    def test_edge_cases(self):
        assert not is_union_type(None)
        assert not is_union_type(...)
        assert not is_union_type(typing.Union)  # Union itself, not a union type

    def test_nested_unions(self):
        nested_union = int | str | float
        assert is_union_type(nested_union)
        assert is_union_type(nested_union | bool)

    @pytest.mark.parametrize(
        ("type_hint", "expected"),
        [
            (int | str, True),
            (int | None, True),
            (list[int], False),
            (int, False),
            (Any, False),
        ],
    )
    def test_parametrized(self, type_hint, expected):
        assert is_union_type(type_hint) == expected


class TestTypeName:
    @pytest.mark.parametrize(
        ("input_type", "expected"),
        [
            (int, "int"),
            (str, "str"),
            (Any, "Any"),
            (typing.Any, "Any"),
            (int | str, "int | str"),
            (typing.List[int], "List[int]"),
        ],
    )
    def test_type_name(self, input_type, expected):
        assert type_name(input_type) == expected

    def test_custom_class(self):
        class CustomClass:
            pass

        assert type_name(CustomClass) == "CustomClass"


class TestTypeSimplified:
    @pytest.mark.parametrize(
        ("input_type", "expected"),
        [
            (int, int),
            (str, str),
            (list[int], list),
            (dict[str, int], dict),
            (int | str, (int, str)),
            (int | None, (int, type(None))),
            (Any, Any),
            (list[dict[str, int]], list),
            (tuple[int, str], tuple),
            (OrderedDict[str, int], OrderedDict),
            (defaultdict[str, int], defaultdict),
        ],
    )
    def test_type_simplified(self, input_type, expected):
        assert type_simplified(input_type) == expected

    def test_nested_types(self):
        assert type_simplified(list[dict[str, list[int]]]) is list

    def test_custom_generic(self):
        from typing import Generic, TypeVar

        T = TypeVar("T")

        class MyGeneric(Generic[T]):
            pass

        assert type_simplified(MyGeneric[int]) == MyGeneric

    def test_complex_union(self):
        complex_type = int | str | list[dict[str, Any]]
        simplified = type_simplified(complex_type)
        assert isinstance(simplified, tuple)
        assert set(simplified) == {int, str, list}

    def test_none_type(self):
        assert type_simplified(type(None)) is type(None)

    @pytest.mark.parametrize("var", [None, 42, "string", [1, 2, 3]])
    def test_non_type_inputs(self, var):
        assert type_simplified(var) == var


@pytest.fixture
def literal_types():
    return {
        "simple": Literal[1, 2, 3],
        "str_literal": Literal["a", "b", "c"],
        "mixed": Literal[1, "a", True],
        "nested": int | Literal[1, 2],
        "optional": Literal["x", "y"] | None,
    }


def test_is_direct_literal(literal_types):
    assert is_direct_literal(literal_types["simple"])
    assert is_direct_literal(literal_types["str_literal"])
    assert is_direct_literal(literal_types["mixed"])
    assert not is_direct_literal(Literal)
    assert not is_direct_literal(int)
    assert not is_direct_literal(literal_types["nested"])
    assert not is_direct_literal(literal_types["optional"])


def test_is_or_contains_literal(literal_types):
    assert is_or_contains_literal(literal_types["simple"])
    assert is_or_contains_literal(literal_types["str_literal"])
    assert is_or_contains_literal(literal_types["mixed"])
    assert is_or_contains_literal(literal_types["nested"])
    assert is_or_contains_literal(literal_types["optional"])
    assert not is_or_contains_literal(int)
    assert not is_or_contains_literal(int | str)


@pytest.mark.parametrize(
    ("literal_type", "expected"),
    [
        (Literal[1, 2, 3], (1, 2, 3)),
        (Literal["a", "b"], ("a", "b")),
        (Literal[True, False], (True, False)),
        (int | Literal["x", "y"], ("x", "y")),
        (Literal[1, 2] | None, (1, 2)),
    ],
)
def test_get_literal_choices(literal_type, expected):
    assert get_literal_choices(literal_type) == expected


def test_get_literal_choices_error():
    with pytest.raises(ValueError, match="is not a literal"):
        get_literal_choices(int)


@pytest.mark.parametrize(
    ("literal_type", "value", "expected"),
    [
        (Literal[1, 2, 3], 2, True),
        (Literal[1, 2, 3], 4, False),
        (Literal["a", "b"], "a", True),
        (Literal["a", "b"], "c", False),
        (Literal[True, False], True, True),
        (Literal[True, False], None, False),
    ],
)
def test_literal_contains(literal_type, value, expected):
    assert literal_contains(literal_type, value) == expected


def test_literal_contains_error():
    with pytest.raises(ValueError, match="is not a literal"):
        literal_contains(int, 1)


def test_nested_literal_structures():
    nested_literal = int | Literal[1, 2]
    assert is_or_contains_literal(nested_literal)
    assert not is_direct_literal(nested_literal)
    assert get_literal_choices(nested_literal) == (1, 2)


def test_complex_union_with_literal():
    complex_union = int | str | Literal[1, "a"] | None
    assert is_or_contains_literal(complex_union)
    assert not is_direct_literal(complex_union)
    assert get_literal_choices(complex_union) == (1, "a")


class Color(Enum):
    RED = 1
    GREEN = 2
    BLUE = 3


class ColorString(Enum):
    RED = "red"
    GREEN = "green"
    BLUE = "blue"


class Permissions(Flag):
    READ = auto()
    WRITE = auto()
    EXECUTE = auto()


class EmptyEnum(Enum):
    pass


@pytest.fixture
def enum_types():
    return {
        "color": Color,
        "color_string": ColorString,
        "permissions": Permissions,
        "empty": EmptyEnum,
    }


def test_is_enum(enum_types):
    assert is_enum(enum_types["color"])
    assert is_enum(enum_types["color_string"])
    assert is_enum(enum_types["permissions"])
    assert is_enum(enum_types["empty"])
    assert not is_enum(int)
    assert not is_enum(str)
    assert not is_enum(1)
    assert not is_enum("test")
    assert not is_enum(None)
    assert not is_enum(object())


def test_get_enum_choices(enum_types):
    assert get_enum_choices(enum_types["color"]) == ("RED", "GREEN", "BLUE")
    assert get_enum_choices(enum_types["color_string"]) == ("RED", "GREEN", "BLUE")
    assert get_enum_choices(enum_types["permissions"]) == ("READ", "WRITE", "EXECUTE")
    assert get_enum_choices(enum_types["empty"]) == ()


def test_get_enum_choices_error():
    with pytest.raises(TypeError):
        get_enum_choices(int)

    with pytest.raises(TypeError):
        get_enum_choices("")


@pytest.mark.parametrize(
    ("enum_type", "expected_len"),
    [
        (Color, 3),
        (ColorString, 3),
        (Permissions, 3),
        (EmptyEnum, 0),
    ],
)
def test_get_enum_choices_length(enum_type, expected_len):
    assert len(get_enum_choices(enum_type)) == expected_len


def test_is_enum_with_custom_objects():
    class CustomClass:
        pass

    custom_obj = CustomClass()
    assert not is_enum(CustomClass)
    assert not is_enum(custom_obj)

    with pytest.raises(TypeError):
        get_enum_choices(custom_obj)


def test_type_name_preserves_generics_and_strips_module_paths():
    class Widget:
        pass

    assert type_name(list[Widget]) == "list[Widget]"
    assert type_name(list[pathlib.Path]) == "list[Path]"
    assert type_name(tuple[int, ...]) == "tuple[int, ...]"
    assert type_name(Callable[..., int]) == "Callable[..., int]"
    assert type_name(Callable[[int, pathlib.Path], Widget]) == "Callable[[int, Path], Widget]"
    assert type_name(dict[str, list[Widget]]) == "dict[str, list[Widget]]"
    assert type_name(Literal["a.b", 1]) == "Literal['a.b', 1]"


def test_type_name_string_annotations_and_forward_refs():
    assert type_name("datetime.datetime") == "datetime"
    assert type_name("bool") == "bool"
    assert type_name("list[pkg.sub.Widget]") == "list[Widget]"
    assert type_name("tuple[int, ...]") == "tuple[int, ...]"
    assert type_name(typing.ForwardRef("datetime.date")) == "date"
    assert type_name(datetime.datetime) == "datetime"


def test_simplified_type_name_handles_optional_and_multi_unions():
    assert simplified_type_name(type_name(int | None)) == "int?"
    assert simplified_type_name(type_name(None | int)) == "int?"
    assert simplified_type_name(type_name(int | None | str)) == "(int | str)?"
    assert simplified_type_name(type_name(list[int | None])) == "list[int?]"
    assert simplified_type_name(type_name(list[pathlib.Path])) == "list[Path]"
    assert ansi_strip(colored_type(int | None, style=TextStyle("green"))) == "int?"


def test_annotated_type_helpers_unwrap_metadata():
    assert is_iterable_type(Annotated[list[int], "meta"]) is True
    assert is_iterable_type(Annotated[int, "meta"]) is False
    assert is_mapping_type(Annotated[dict[str, int], "meta"]) is True
    assert is_mapping_type(Annotated[list[int], "meta"]) is False
    assert type_simplified(Annotated[int, "meta"]) is int
    assert type_simplified(Annotated[list[int], "meta"]) is list
    assert type_simplified(Annotated[int | Annotated[str, "inner"], "outer"]) == (int, str)


def test_get_choices_handles_unions_enums_literals_and_plain_unions():
    assert get_choices(int) is None
    assert get_choices(Union[int, str]) is None
    assert get_choices(Optional[int]) is None  # noqa: UP045
    assert get_choices(int | str) is None
    assert get_choices(Literal["a"] | Literal["b"]) == ("a", "b")  # noqa: PYI030
    assert get_choices(Color | Literal["a"]) == ("RED", "GREEN", "BLUE", "a")
    assert get_choices(Literal["a", "b"] | None) == ("a", "b")
    assert get_choices(Annotated[Color, "m"] | Annotated[Literal["x"], "m"]) == (
        "RED",
        "GREEN",
        "BLUE",
        "x",
    )


def test_typing_docstring_examples_execute():
    import doctest
    import inspect

    import objinspect.typing as typing_mod

    parser = doctest.DocTestParser()
    runner = doctest.DocTestRunner()
    for name, obj in vars(typing_mod).items():
        if inspect.isfunction(obj) and obj.__module__ == typing_mod.__name__:
            doc = inspect.getdoc(obj) or ""
            cleaned = "\n".join(
                line for line in doc.splitlines() if not line.strip().startswith("```")
            )
            test = parser.get_doctest(cleaned, dict(vars(typing_mod)), name, __file__, 0)
            result = runner.run(test)
            assert result.failed == 0, f"Doctest failed in {name}"
