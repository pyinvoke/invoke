from textwrap import dedent
from unittest.mock import Mock

from _util import support
from pytest import importorskip, raises, skip

from invoke import Call, Collection, Config, Context, Task, task
from invoke import FilesystemLoader as Loader
from invoke.parser.parser import ParseResult

#
# NOTE: Most Task tests use @task as it's the primary interface and is a very
# thin wrapper around Task itself. This way we don't have to write 2x tests for
# both Task and @task. Meh :)
#


def _func(c):
    pass


class task_:
    "@task"

    def _load(self, name):
        mod, _ = self.loader.load(name)
        return Collection.from_module(mod)

    def setup_method(self):
        self.loader = Loader(start=support)
        self.vanilla = self._load("decorators")

    def allows_access_to_wrapped_object(self):
        def lolcats(c):
            pass

        assert task(lolcats).body == lolcats

    def allows_alias_specification(self):
        assert self.vanilla["foo"] == self.vanilla["bar"]

    def allows_multiple_aliases(self):
        assert self.vanilla["foo"] == self.vanilla["otherbar"]

    def allows_default_specification(self):
        assert self.vanilla[""] == self.vanilla["biz"]

    def has_autoprint_option(self):
        ap = self._load("autoprint")
        assert ap["nope"].autoprint is False
        assert ap["yup"].autoprint is True

    def raises_ValueError_on_multiple_defaults(self):
        with raises(ValueError):
            self._load("decorator_multi_default")

    def sets_arg_kind(self):
        skip()

    def sets_which_args_are_optional(self):
        assert self.vanilla["optional_values"].optional == ("myopt",)

    def allows_annotating_args_as_positional(self):
        assert self.vanilla["one_positional"].positional == ["pos"]
        assert self.vanilla["two_positionals"].positional == ["pos1", "pos2"]

    def allows_annotating_args_as_iterable(self):
        assert self.vanilla["iterable_values"].iterable == ["mylist"]

    def allows_annotating_args_as_incrementable(self):
        arg = self.vanilla["incrementable_values"]
        assert arg.incrementable == ["verbose"]

    def when_positional_arg_missing_all_non_default_args_are_positional(self):
        arg = self.vanilla["implicit_positionals"]
        assert arg.positional == ["pos1", "pos2"]

    def context_arguments_should_not_appear_in_implicit_positional_list(self):
        @task
        def mytask(c):
            pass

        assert len(mytask.positional) == 0

    def pre_tasks_stored_directly(self):
        @task
        def whatever(c):
            pass

        @task(pre=[whatever])
        def func(c):
            pass

        assert func.pre == [whatever]

    def allows_star_args_as_shortcut_for_pre(self):
        @task
        def pre1(c):
            pass

        @task
        def pre2(c):
            pass

        @task(pre1, pre2)
        def func(c):
            pass

        assert func.pre == (pre1, pre2)

    def disallows_ambiguity_between_star_args_and_pre_kwarg(self):
        @task
        def pre1(c):
            pass

        @task
        def pre2(c):
            pass

        with raises(TypeError):

            @task(pre1, pre=[pre2])
            def func(c):
                pass

    def sets_name(self):
        @task(name="foo")
        def bar(c):
            pass

        assert bar.name == "foo"

    def returns_Task_instances_by_default(self):
        @task
        def mytask(c):
            pass

        assert isinstance(mytask, Task)

    def klass_kwarg_allows_overriding_class_used(self):
        class MyTask(Task):
            pass

        @task(klass=MyTask)
        def mytask(c):
            pass

        assert isinstance(mytask, MyTask)

    def klass_kwarg_works_for_subclassers_without_kwargs(self):
        # I.e. the previous test doesn't catch this particular use case
        class MyTask(Task):
            pass

        def uses_MyTask(*args, **kwargs):
            kwargs.setdefault("klass", MyTask)
            return task(*args, **kwargs)

        @uses_MyTask
        def mytask(c):
            pass

        assert isinstance(mytask, MyTask)

    def unknown_kwargs_get_mad_at_Task_level(self):
        # NOTE: this was previously untested behavior. We actually just
        # modified HOW TypeError gets raised (Task constructor, implicitly, vs
        # explicitly in @task itself) but the end result is the same for anyone
        # not trying to be stringly typed based on exception message.
        with raises(TypeError):

            @task(whatever="man")
            def mytask(c):
                pass

    class typing:
        def _run_mypy(self, tmp_path, source):
            mypy_api = importorskip("mypy.api")
            try:
                import mypy.fastparse  # noqa: F401
            except (ImportError, SystemExit):
                skip("installed mypy does not support this Python version")
            target = tmp_path / "sample.py"
            target.write_text(dedent(source))
            config = tmp_path / "mypy.ini"
            config.write_text("[mypy]\n")
            cache_dir = tmp_path / "mypy_cache"
            return mypy_api.run(
                [
                    "--config-file",
                    str(config),
                    "--follow-imports=silent",
                    "--cache-dir",
                    str(cache_dir),
                    str(target),
                ]
            )

        def preserves_task_and_callable_types(self, tmp_path):
            stdout, stderr, exit_code = self._run_mypy(
                tmp_path,
                """
                from typing import Any, List, Optional, TypeVar
                from invoke import Collection, Context, Task, call, task

                T = TypeVar("T")

                @task
                def install(
                    context: Context,
                    hooks: Optional[List[str]] = None,
                ) -> None:
                    pass

                @task
                def setup(context: Context) -> None:
                    install(context)
                    install(context, hooks=["pre-commit"])

                @task()
                def foo(c: Context) -> int:
                    return 1

                @task(aliases=("b",), help=install.help)
                def bar(c: Context) -> bool:
                    return True

                @task(install, foo)
                def baz(c: Context) -> None:
                    pass

                @task(pre=[install, call(foo)], post=[bar])
                def qux(c: Context) -> None:
                    pass

                @task(call(foo))
                def quux(c: Context) -> None:
                    pass

                class SubTask(Task):
                    def __call__(self, *args: Any, **kwargs: Any) -> Any:
                        return super().__call__(*args, **kwargs)

                class SubTaskAny(Task[Any]):
                    def __call__(self, *args: Any, **kwargs: Any) -> Any:
                        return super().__call__(*args, **kwargs)

                class SubTaskGeneric(Task[T]):
                    def __call__(self, *args: Any, **kwargs: Any) -> Any:
                        return super().__call__(*args, **kwargs)

                @task(klass=SubTask)
                def custom(c: Context) -> None:
                    pass

                def plain(c: Context) -> None:
                    pass

                explicit_base: Task[Any] = task(plain, klass=Task)

                Collection().add_task(install)
                Collection().add_task(foo)
                Collection().add_task(bar)
                Collection().add_task(baz)
                Collection().add_task(qux)
                Collection().add_task(quux)
                Collection().add_task(custom)
                Collection().add_task(explicit_base)
                count: int = foo(Context())
                if bar(Context()):
                    pass
                st: SubTask = custom
                """,
            )
            assert exit_code == 0, f"{stdout}\n{stderr}"

        def rejects_invalid_task_calls_in_typechecker(self, tmp_path):
            stdout, stderr, exit_code = self._run_mypy(
                tmp_path,
                """
                from invoke import Context, call, task

                @task
                def foo(c: Context) -> int:
                    return 1

                bad_ret: str = foo(Context())

                @task(pre=foo)
                def bad_pre(c: Context) -> None:
                    pass

                @task(post=call(foo))
                def bad_post(c: Context) -> None:
                    pass
                """,
            )
            assert exit_code != 0
            assert "assignment" in stdout or "Incompatible types" in stdout
            assert (
                stdout.count("call-overload") >= 2
                or stdout.count("No overload variant") >= 2
            )


class Task_:
    def has_useful_repr(self):
        i = repr(Task(_func))
        assert "_func" in i, "'func' not found in {!r}".format(i)
        e = repr(Task(_func, name="funky"))
        assert "funky" in e, "'funky' not found in {!r}".format(e)
        assert "_func" not in e, "'_func' unexpectedly seen in {!r}".format(e)

    def equality_testing(self):
        t1 = Task(_func, name="foo")
        t2 = Task(_func, name="foo")
        assert t1 == t2
        t3 = Task(_func, name="bar")
        assert t1 != t3

    def equality_testing_false_for_non_task_objects(self):
        t = Task(_func, name="foo")
        # No name attribute at all
        assert t != object()

        # Name attr, but not a Task
        class Named:
            name = "foo"

        assert t != Named()

    class function_like_behavior:
        # Things that help them eg show up in autodoc easier
        def inherits_module_from_body(self):
            mytask = Task(_func, name="funky")
            assert mytask.__module__ is _func.__module__

    class attributes:
        def has_default_flag(self):
            assert Task(_func).is_default is False

        def name_defaults_to_body_name(self):
            assert Task(_func).name == "_func"

        def can_override_name(self):
            assert Task(_func, name="foo").name == "foo"

    class callability:
        def setup_method(self):
            @task
            def foo(c):
                "My docstring"
                return 5

            self.task = foo

        def dunder_call_wraps_body_call(self):
            context = Context()
            assert self.task(context) == 5

        def errors_if_first_arg_not_Context(self):
            @task
            def mytask(c):
                pass

            with raises(TypeError):
                mytask(5)

        def errors_if_no_first_arg_at_all(self):
            with raises(TypeError):

                @task
                def mytask():
                    pass

        def tracks_times_called(self):
            context = Context()
            assert self.task.called is False
            self.task(context)
            assert self.task.called is True
            assert self.task.times_called == 1
            self.task(context)
            assert self.task.times_called == 2

        def wraps_body_docstring(self):
            assert self.task.__doc__ == "My docstring"

        def wraps_body_name(self):
            assert self.task.__name__ == "foo"

    class get_arguments:
        def setup_method(self):
            @task(positional=["arg_3", "arg1"], optional=["arg1"])
            def mytask(c, arg1, arg2=False, arg_3=5):
                pass

            self.task = mytask
            self.args = self.task.get_arguments()
            self.argdict = self._arglist_to_dict(self.args)

        def _arglist_to_dict(self, arglist):
            # This kinda duplicates Context.add_arg(x) for x in arglist :(
            ret = {}
            for arg in arglist:
                for name in arg.names:
                    ret[name] = arg
            return ret

        def _task_to_dict(self, task):
            return self._arglist_to_dict(task.get_arguments())

        def positional_args_come_first(self):
            assert self.args[0].name == "arg_3"
            assert self.args[1].name == "arg1"
            assert self.args[2].name == "arg2"

        def kinds_are_preserved(self):
            # Remember that the default 'kind' is a string.
            assert [x.kind for x in self.args] == [int, str, bool]

        def positional_flag_is_preserved(self):
            assert [x.positional for x in self.args] == [True, True, False]

        def optional_flag_is_preserved(self):
            assert [x.optional for x in self.args] == [False, True, False]

        def optional_prevents_bool_defaults_from_affecting_kind(self):
            # Re #416. See notes in the function under test for rationale.
            @task(optional=["myarg"])
            def mytask(c, myarg=False):
                pass

            arg = mytask.get_arguments()[0]
            assert arg.kind is str  # not bool!

        def optional_plus_nonbool_default_does_not_override_kind(self):
            @task(optional=["myarg"])
            def mytask(c, myarg=17):
                pass

            arg = mytask.get_arguments()[0]
            assert arg.kind is int  # not str!

        def turns_function_signature_into_Arguments(self):
            assert len(self.args), 3 == str(self.args)
            assert "arg2" in self.argdict

        def shortflags_created_by_default(self):
            assert "a" in self.argdict
            assert self.argdict["a"] is self.argdict["arg1"]

        def shortflags_dont_care_about_positionals(self):
            "Positionalness doesn't impact whether shortflags are made"
            for short, long_ in (("a", "arg1"), ("r", "arg2"), ("g", "arg-3")):
                assert self.argdict[short] is self.argdict[long_]

        def autocreated_short_flags_can_be_disabled(self):
            @task(auto_shortflags=False)
            def mytask(c, arg):
                pass

            args = self._task_to_dict(mytask)
            assert "a" not in args
            assert "arg" in args

        def autocreated_shortflags_dont_collide(self):
            "auto-created short flags don't collide"

            @task
            def mytask(c, arg1, arg2, barg):
                pass

            args = self._task_to_dict(mytask)
            assert "a" in args
            assert args["a"] is args["arg1"]
            assert "r" in args
            assert args["r"] is args["arg2"]
            assert "b" in args
            assert args["b"] is args["barg"]

        def early_auto_shortflags_shouldnt_lock_out_real_shortflags(self):
            # I.e. "task --foo -f" => --foo should NOT get to pick '-f' for its
            # shortflag or '-f' is totally fucked.
            @task
            def mytask(c, longarg, l):  # noqa
                pass

            args = self._task_to_dict(mytask)
            assert "longarg" in args
            assert "o" in args
            assert args["o"] is args["longarg"]
            assert "l" in args

        def context_arguments_are_not_returned(self):
            @task
            def mytask(c):
                pass

            assert len(mytask.get_arguments()) == 0

        def underscores_become_dashes(self):
            @task
            def mytask(c, longer_arg):
                pass

            arg = mytask.get_arguments()[0]
            assert arg.names == ("longer-arg", "l")
            assert arg.attr_name == "longer_arg"
            assert arg.name == "longer_arg"

        class help:
            def setup_method(self):
                @task(
                    help={
                        "simple": "key",
                        "with_underscores": "yup",
                        "with-dashes": "also yup",
                    }
                )
                def mytask(c, simple, with_underscores, with_dashes):
                    pass

                self.help = {
                    arg.name: arg.help for arg in mytask.get_arguments()
                }

            def base_case(self):
                assert self.help["simple"] == "key"

            def underscored_name_via_underscores(self):
                assert self.help["with_underscores"] == "yup"

            def underscored_name_via_dashes(self):
                assert self.help["with_dashes"] == "also yup"

            def raises_ValueError_on_keys_not_found_in_task_args(self):
                @task(help={"non-existing-param": "Help text"})
                def no_parameters(c):
                    pass

                err = r"field was set.*don't exist:.*'non-existing-param'*"
                with raises(ValueError, match=err):
                    no_parameters.get_arguments()

            def no_ValueError_on_unfound_keys_when_configured_otherwise(self):
                @task(
                    help={"non-existing-param": "Help text", "param": "ganoes"}
                )
                def malazan(c, param):
                    pass

                arg_dict = {
                    arg.name: arg.help
                    for arg in malazan.get_arguments(ignore_unknown_help=True)
                }
                assert "non_existing_param" not in arg_dict
                assert arg_dict["param"] == "ganoes"

            def arg_value_is_copied_to_avoid_state_bleed_when_shared(self):
                # TODO: the 'real' solve here is to make sharing common
                # arguments between tasks a first class citizen; there's
                # tickets for that.
                shared_help = {"shared": "help"}

                @task(help=shared_help)
                def first(c, shared):
                    pass

                @task(help=shared_help)
                def second(c, shared):
                    pass

                # Running get_arguments() is required to trigger bug or lack
                # thereof, but also lets us do a nice safety check after.
                helps = [x.get_arguments()[0].help for x in (first, second)]
                assert helps == ["help", "help"]


# Dummy task for Call tests
_ = object()


class Call_:
    def setup_method(self):
        self.task = Task(Mock(__name__="mytask"))

    class init:
        class task:
            def is_required(self):
                with raises(TypeError):
                    Call()

            def is_first_posarg(self):
                assert Call(_).task is _

        class called_as:
            def defaults_to_None(self):
                assert Call(_).called_as is None

            def may_be_given(self):
                assert Call(_, called_as="foo").called_as == "foo"

        class args:
            def defaults_to_empty_tuple(self):
                assert Call(_).args == tuple()

            def may_be_given(self):
                assert Call(_, args=(1, 2, 3)).args == (1, 2, 3)

        class kwargs:
            def defaults_to_empty_dict(self):
                assert Call(_).kwargs == dict()

            def may_be_given(self):
                assert Call(_, kwargs={"foo": "bar"}).kwargs == {"foo": "bar"}

    class stringrep:
        "__str__"

        def includes_task_name(self):
            call = Call(self.task)
            assert str(call) == "<Call 'mytask', args: (), kwargs: {}>"

        def works_for_subclasses(self):
            class MyCall(Call):
                pass

            call = MyCall(self.task)
            assert "<MyCall" in str(call)

        def includes_args_and_kwargs(self):
            call = Call(
                self.task,
                args=("posarg1", "posarg2"),
                # Single-key dict to avoid dict ordering issues
                kwargs={"kwarg1": "val1"},
            )
            expected = "<Call 'mytask', args: ('posarg1', 'posarg2'), kwargs: {'kwarg1': 'val1'}>"  # noqa
            assert str(call) == expected

        def includes_aka_if_explicit_name_given(self):
            call = Call(self.task, called_as="notmytask")
            expected = "<Call 'mytask' (called as: 'notmytask'), args: (), kwargs: {}>"  # noqa
            assert str(call) == expected

        def skips_aka_if_explicit_name_same_as_task_name(self):
            call = Call(self.task, called_as="mytask")
            assert str(call) == "<Call 'mytask', args: (), kwargs: {}>"

    class make_context:
        def requires_config_and_core_parse_result_arguments(self):
            # Neither
            with raises(TypeError):
                Call(_).make_context()
            # No core_parse_result
            with raises(TypeError):
                Call(_).make_context(config=Config())

        def creates_a_new_Context_from_given_config_and_core_parse_result(
            self,
        ):
            conf = Config(defaults={"foo": "bar"})
            parse_result = ParseResult()
            parse_result.remainder = "stuff!"
            c = Call(_).make_context(
                config=conf, core_parse_result=parse_result
            )
            assert isinstance(c, Context)
            assert c.foo == "bar"
            assert c.remainder == "stuff!"

    class clone:
        def returns_new_but_equivalent_object(self):
            orig = Call(self.task)
            clone = orig.clone()
            assert clone is not orig
            assert clone == orig

        def can_clone_into_a_subclass(self):
            orig = Call(self.task)

            class MyCall(Call):
                pass

            clone = orig.clone(into=MyCall)
            assert clone == orig
            assert isinstance(clone, MyCall)

        def can_be_given_extra_kwargs_to_clone_with(self):
            orig = Call(self.task)

            class MyCall(Call):
                def __init__(self, *args, **kwargs):
                    self.hooray = kwargs.pop("hooray")
                    super().__init__(*args, **kwargs)

            clone = orig.clone(into=MyCall, with_={"hooray": "woo"})
            assert clone.hooray == "woo"
