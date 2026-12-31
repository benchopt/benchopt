"""Utilities to load classes and module from filenames and class names.
"""
import ast
import sys
import inspect
import hashlib
import warnings
import importlib
import traceback
from pathlib import Path
from contextlib import contextmanager

try:
    # compat with older joblib version prior to 1.6
    from joblib.externals import cloudpickle
except ImportError:
    import cloudpickle

from .ast_parsing import get_class_attrs
from .safe_import import safe_import_context
from .class_property import classproperty
from .parametrized_name_mixin import ComponentMeta

SKIP_IMPORT = False


def skip_import():
    """Once called, all dynamic classes are not imported but necessary info is
    retrieved from the file."""
    global SKIP_IMPORT
    SKIP_IMPORT = True


def _unskip_import():
    """Helper to reenable imports in tests."""
    global SKIP_IMPORT
    SKIP_IMPORT = False


@contextmanager
def skip_import_ctx(skip=True):
    """Context manager: parse class metadata from AST instead of importing."""
    if skip:
        skip_import()
    try:
        yield
    finally:
        _unskip_import()


class FailedImport(ComponentMeta):
    """MetaClass for fake classes mimicking components that cannot be imported.

    This class should be used as a metaclass so that the class type can be
    checked and to have an informative representation.
    """
    def __repr__(cls):
        base_cls_name = cls._base_class_name
        return (
            f"<FailedImport: {base_cls_name}({cls.name})|| Exc: [{cls._exc}]>"
        )


class _FailedImportMixin:
    """Shared ``is_installed`` for classes representing a failed import.

    Must come first in the MRO of classes using it, so it takes precedence
    over any ``is_installed`` defined on the wrapped/base class. Relies on
    ``_exc`` and ``_tb_to_print`` being set by the class using this mixin,
    and on ``_module_filename`` and ``_benchmark_dir``, set by
    ``_load_class_from_module`` once the class is built.
    """

    _error_displayed = False

    @classmethod
    def is_installed(cls, env_name=None, raise_on_not_installed=False,
                     quiet=False, reload=False, **kwargs):
        if env_name is not None:
            return super().is_installed(
                env_name=env_name,
                raise_on_not_installed=raise_on_not_installed,
                **kwargs
            )
        if reload:
            # Checking after an install step. Invalidate the import caches
            # first, to make package installed since the interpreter
            # started visible.
            importlib.invalidate_caches()
            reloaded = _load_class_from_module(
                cls._benchmark_dir, cls._module_filename,
                cls._base_class_name
            )
            return reloaded.is_installed(
                raise_on_not_installed=raise_on_not_installed,
                quiet=quiet
            )
        if not SKIP_IMPORT:
            if raise_on_not_installed:
                raise cls._exc
            if not cls._error_displayed and not quiet:
                print(
                    f"Failed to import {cls._base_class_name} from "
                    f"{cls._module_filename}. Please fix the following "
                    f"error to use this file with benchopt:\n"
                    f"{cls._tb_to_print}"
                )
                cls._error_displayed = True
        return False


def _get_module_from_file(module_filename, benchmark_dir, subpkg=None):
    """Load a module from the name of the file"""
    module_filename = Path(module_filename).resolve()
    bench_root = Path(benchmark_dir).resolve()
    try:
        # Use a package name derived from the benchmark root folder.
        package_name = module_filename.relative_to(bench_root.parent)
        package_name = package_name.with_suffix('').parts
    except ValueError:
        # File selected from outside the benchmark tree (e.g. `-s
        # /path/to/solver.py`): attach it to the benchmark's semantic
        # module (benchmark.solvers.xxx / benchmark.datasets.xxx) so it
        # shares the same namespace as in-repo components.
        parts = (bench_root.name, subpkg, module_filename.stem)
        package_name = tuple(p for p in parts if p is not None)
    if package_name[-1] == '__init__':
        package_name = package_name[:-1]
    package_name = '.'.join(['benchopt_benchmarks', *package_name])

    # Guard against a stem collision with a different file already loaded under
    # the same semantic name (e.g. an external solver whose filename matches an
    # in-repo one): disambiguate with a short hash of the file path.
    cached = sys.modules.get(package_name, None)
    cached_file = getattr(cached, "__file__", None)
    if cached_file and Path(cached_file).resolve() != module_filename:
        suffix = hashlib.md5(str(module_filename).encode()).hexdigest()[:8]
        package_name = f"{package_name}_{suffix}"

    module = sys.modules.get(package_name, None)
    if module is None:
        spec = importlib.util.spec_from_file_location(
            package_name, module_filename
        )
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        sys.modules[package_name] = module

        # Make functions define in the dynamic module pickleable
        cloudpickle.register_pickle_by_value(module)
    return module


def _load_class_from_module(benchmark_dir, module_filename, class_name):
    """Load a class from a module_filename.

    This helper also stores info necessary for DependenciesMixing to check the
    correct installation and to reload the classes.

    Parameters
    ----------
    benchmark_dir : str or Path
        Path to the benchmark_dir. It will be used to set the package
        name relative to it.
    module_filename : str or Path
        Path to the file defining the module to load the class from.
    class_name : str
        Name of the class to load

    Returns
    -------
    klass : class
        The klass requested from the given module.
    """
    benchmark_dir = Path(benchmark_dir)
    module_filename = Path(module_filename)
    try:
        assert not SKIP_IMPORT  # go directly to except to skip import
        module = _get_module_from_file(
            module_filename, benchmark_dir, subpkg=f"{class_name.lower()}s"
        )
        klass = getattr(module, class_name)
        klass._import_ctx = _get_import_context(module)
        if klass._import_ctx.failed_import:
            # The module failed to import, but was protected with
            # safe_import_context. It can have dynamic attributes not
            # parsable with ast, so build the FailedImport class directly
            # from klass to keep them. Also evict the module so the next
            # load re-executes it.
            sys.modules.pop(module.__name__, None)
            exc_type, value, tb = klass._import_ctx.import_error
            tb_to_print = ''.join(
                traceback.format_exception(exc_type, value, tb, chain=False)
            )

            class klass(_FailedImportMixin, klass, metaclass=FailedImport):
                "Object for the class list that raises error if used."

                _exc = value.with_traceback(tb)
                _tb_to_print = tb_to_print
    except Exception as e:
        tb_to_print = traceback.format_exc(chain=False)

        # avoid circular import
        from ..base import BaseSolver, BaseDataset, BaseObjective
        from ..plotting.base import BasePlot
        base_cls = dict(
            Solver=BaseSolver, Dataset=BaseDataset,
            Objective=BaseObjective, Plot=BasePlot
        )[class_name]

        class klass(_FailedImportMixin, base_cls, metaclass=FailedImport):
            "Object for the class list that raises error if used."

            _exc = e
            _tb_to_print = tb_to_print
            _set_cls_attr_from_ast(
                module_filename, base_cls, locals(), benchmark_dir
            )

        # The methods may be inherited from bases not parsed with ast. The
        # class is never run, so allow instantiating it, e.g. in tests.
        klass.__abstractmethods__ = frozenset()

    # Store the info to easily reload the class and check it is installed
    klass._module_filename = module_filename.resolve()
    klass._benchmark_dir = benchmark_dir.resolve()
    klass._file_hash = get_file_hash(klass._module_filename)
    try:
        # At load, to match the code that runs even if the file is edited.
        klass._code_hash = get_code_hash(klass._module_filename, class_name)
    except SyntaxError:  # The class fails to import and never runs.
        klass._code_hash = None

    return klass


def _get_import_context(module):
    """Helper to get the import context from a module.
    In particular, if `import_ctx` is not defined, check that no local objects
    is an instance of safe_import_context.
    """
    import_ctx = getattr(module, 'import_ctx', None)
    if import_ctx is not None:
        return import_ctx

    for var_name in dir(module):
        var = getattr(module, var_name)
        if isinstance(var, safe_import_context):
            import_ctx = var
            warnings.warn(
                "Import contexts should preferably be named import_ctx, "
                f"got {var_name}.",  UserWarning
            )
            break
    else:
        import_ctx = safe_import_context()

    return import_ctx


def get_file_hash(filename):
    """Compute the MD5 hash of a file.
    """
    hasher = hashlib.md5()
    with open(filename, 'rb') as f:
        hasher.update(f.read())
    return hasher.hexdigest()


# Attributes of a component class that cannot change its results.
CACHE_IGNORED_ATTRS = {
    'parameters', 'requirements', 'install_cmd', 'install_script',
    'test_config', 'test_dataset_name', 'prepare_cache_ignore', 'url',
    'python_version', 'min_benchopt_version',
}


def get_code_hash(filename, class_name):
    """MD5 hash of a module's code, ignoring formatting, comments, docstrings
    and the ``CACHE_IGNORED_ATTRS`` of the class ``class_name``.

    It depends on the Python version, as it hashes the AST.
    """
    tree = ast.parse(Path(filename).read_bytes())
    for node in ast.walk(tree):
        if not isinstance(node, (
                ast.Module, ast.ClassDef, ast.FunctionDef,
                ast.AsyncFunctionDef)):
            continue
        if ast.get_docstring(node, clean=False) is not None:
            node.body = node.body[1:]
        if isinstance(node, ast.ClassDef) and node.name == class_name:
            node.body = [
                stmt for stmt in node.body
                if not all(
                    isinstance(t, ast.Name) and t.id in CACHE_IGNORED_ATTRS
                    for t in getattr(stmt, 'targets', [
                        getattr(stmt, 'target', None)
                    ])
                )
            ]
    return hashlib.md5(ast.dump(tree).encode()).hexdigest()


def _reconstruct_class(
        benchmark_dir, module_filename, class_name, pickled_code_hash
):
    """Retrieve a class in module defined by its filename.

    Parameters
    ----------
    benchmark_dir : str or Path
        Folder containing the benchmark.
    module_filename : str or Path
        Path to the module from which the class should be retrieved, relative
        to ``benchmark_dir`` or absolute.
    class_name : str
        Name of the class to retrieve.
    pickled_code_hash : str
        Code hash of the class when pickled, see :func:`get_code_hash`, to
        ensure the code did not change.

    Returns
    -------
    class: type
        The class that was requested.
    """
    module_filename = Path(benchmark_dir) / module_filename
    klass = _load_class_from_module(benchmark_dir, module_filename, class_name)
    assert pickled_code_hash == klass._code_hash, (
        f'{class_name} class changed between pickle and unpickle. This '
        'object should not be stored using pickle for long term storage.'
    )
    return klass


def _set_cls_attr_from_ast(module_file, base_cls, ctx, benchmark_dir):
    name = f"{module_file.stem}"
    cls_name = base_cls._base_class_name

    attrs = get_class_attrs(module_file, base_cls, benchmark_dir)
    if attrs is None:
        _exc = ValueError(
            f"Could not find {cls_name} in module {module_file}."
        )
        _exc.__cause__ = ctx['_exc']
        ctx['_exc'] = _exc
        ctx['name'] = name
        return

    known_methods = [
        # Dataset methods
        "get_data",
        # Objective methods
        "set_data", "get_objective", "evaluate_result", "get_one_result",
        # Solver methods
        "set_objective", "run", "get_result"
    ]

    ctx['_base_class_name'] = cls_name
    ctx.update({
        p.name: p.object for p in inspect.classify_class_attrs(base_cls)
        if p.kind == 'data' and not p.name.startswith('_')
        and p.name not in ['name', 'install_cmd_']
    })

    ctx['name'] = None
    for attr, value in attrs.items():
        if isinstance(value, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if attr in known_methods:
                ctx[attr] = lambda *args, **kwargs: None
        elif attr == "name" and isinstance(value, AttributeError):
            _exc = AttributeError(
                f"Could not evaluate the name of the class "
                f"{cls_name} in module {module_file}.\n"
                f"The name should be a string literal."
            )
            _exc.__cause__ = ctx['_exc']
            ctx['_exc'] = _exc
            ctx['name'] = name
        elif isinstance(value, AttributeError):
            def raise_err(self, exc=value):
                raise exc
            ctx[attr] = classproperty(raise_err)
        else:
            ctx[attr] = value

    if ctx['name'] is None:
        warnings.warn(
            f"The class {cls_name} in module {module_file} has no name "
            "attribute. Using the module filename as a fallback.",
            UserWarning
        )
        ctx['name'] = name
