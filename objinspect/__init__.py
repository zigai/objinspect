import functools
import gc
import inspect as inspect_module
from collections.abc import Callable

from objinspect._class import Class
from objinspect.function import Function
from objinspect.method import Method, MethodFilter
from objinspect.parameter import Parameter
from objinspect.typing import RuntimeValue


def inspect(
    obj: RuntimeValue,
    init: bool = True,
    public: bool = True,
    inherited: bool = True,
    static_methods: bool = True,
    classmethod: bool = False,
    protected: bool = False,
    private: bool = False,
) -> Function | Class | Method:
    """
    Inspects an object and returns a structured representation of its attributes and methods.

    This function analyzes the given object and returns either a `Function`, `Class`, or `Method` which
    encapsulates the object's structure, including its name, parameters, docstring, and other relevant information.
    The inspection can be customized to include or exclude certain types of attributes and methods
    based on the provided boolean flags.

    Args:
        obj (object): The object to be inspected.
        init (bool, optional): Whether to include the __init__ method for classes.
        public (bool, optional): Whether to include public attributes and methods.
        inherited (bool, optional): Whether to include inherited attributes and methods.
        static_methods (bool, optional): Whether to include static methods.
        classmethod (bool, optional): Whether to include class methods.
        protected (bool, optional): Whether to include protected attributes and methods (prefixed with _).
        private (bool, optional): Whether to include private attributes and methods (prefixed with __).

    Returns:
        An object representing the structure of the inspected object.

    Example:
    ```python
        >>> from objinspect import inspect, pdir
        >>> import math
        >>> inspect(math.pow)
        Function(name='pow', parameters=2, description='Return x**y (x to the power of y).')

        >>> inspect(math.pow).dict
        {
        'name': 'pow',
        'parameters': [
            {'name': 'x', 'kind': <_ParameterKind.POSITIONAL_ONLY: 0>, 'type': <class 'inspect._empty'>, 'default': <class 'inspect._empty'>, 'description': None},
            {'name': 'y', 'kind': <_ParameterKind.POSITIONAL_ONLY: 0>, 'type': <class 'inspect._empty'>, 'default': <class 'inspect._empty'>, 'description': None}],
        'docstring': 'Return x**y (x to the power of y).'
        }

        >>> inspect(inspect)
        Function(name='inspect', parameters=8, description='Inspects an object and returns a structured representation of its attributes and methods.')
    ```
    """
    if inspect_module.ismethod(obj):
        owner = obj.__self__
        owner_cls = owner if isinstance(owner, type) else owner.__class__
        return Method(obj, owner_cls)

    if inspect_module.isbuiltin(obj):
        owner = getattr(obj, "__self__", None)
        if owner is not None and not inspect_module.ismodule(owner):
            owner_cls = owner if isinstance(owner, type) else owner.__class__
            return Method(obj, owner_cls)

        return Function(obj)

    if (
        isinstance(obj, functools.partial)
        or inspect_module.isfunction(obj)
        or inspect_module.ismethoddescriptor(obj)
    ):
        method_cls = get_class_from_method(obj)
        if method_cls is None:
            return Function(obj)

        return Method(obj, method_cls)

    return Class(
        obj,
        init=init,
        public=public,
        inherited=inherited,
        static_methods=static_methods,
        classmethod=classmethod,
        protected=protected,
        private=private,
    )


def _matches_owner_class(
    owner: object,
    owner_qualname: str,
    method: Callable[..., RuntimeValue],
    attr_name: str,
) -> bool:
    if not isinstance(owner, type):
        return False
    if getattr(owner, "__qualname__", None) != owner_qualname:
        return False

    entry = owner.__dict__.get(attr_name)
    if entry is method:
        return True
    if isinstance(entry, (staticmethod, classmethod)):
        return entry.__func__ is method

    return False


def _find_local_owner_class(
    method: Callable[..., RuntimeValue],
    owner_qualname: str,
) -> type | None:
    attr_name = getattr(method, "__name__", None)
    if not isinstance(attr_name, str):
        return None

    for ref in gc.get_referrers(method):
        candidate_dicts: list[dict[object, object]] = []
        if isinstance(ref, dict):
            candidate_dicts.append(ref)
        elif isinstance(ref, (staticmethod, classmethod)):
            candidate_dicts.extend(r for r in gc.get_referrers(ref) if isinstance(r, dict))

        for candidate_dict in candidate_dicts:
            for owner in gc.get_referrers(candidate_dict):
                if _matches_owner_class(owner, owner_qualname, method, attr_name):
                    return owner

    return None


def get_class_from_method(method: Callable[..., RuntimeValue]) -> type | None:
    """
    Get the class that defines a given method.

    Args:
        method (Callable): The method to analyze.

    Returns:
        type | None: The class that defines the method, or None if not found.
    """
    objclass = getattr(method, "__objclass__", None)
    if isinstance(objclass, type):
        return objclass

    qualname = getattr(method, "__qualname__", "")
    if "." not in qualname:
        return None

    parts = qualname.split(".")
    if parts[-2] == "<locals>":
        return None

    module = inspect_module.getmodule(method)
    if module:
        cls: object = module
        for part in parts[:-1]:
            if hasattr(cls, part):
                cls = getattr(cls, part)
            else:
                cls = None
                break

        if isinstance(cls, type) and method.__name__ in cls.__dict__:
            return cls

    return _find_local_owner_class(method, ".".join(parts[:-1]))


from objinspect.prettydir import pdir, prettydir

__all__ = [
    "Class",
    "Function",
    "Method",
    "MethodFilter",
    "Parameter",
    "inspect",
    "pdir",
    "prettydir",
]
