"""larzcli test suite — pure stdlib unittest, zero dependencies."""

import unittest

from larzcli import App, Command, UsageError, command
from larzcli.cli import HelpRequested


class TestSignatureToCli(unittest.TestCase):
    def test_positional_and_options(self):
        @command
        def greet(name: str, count: int = 1, shout: bool = False):
            "Greet."
            return (name, count, shout)

        self.assertEqual(greet.invoke(["Ada"]), ("Ada", 1, False))
        self.assertEqual(greet.invoke(["Ada", "--count", "3"]), ("Ada", 3, False))
        self.assertEqual(greet.invoke(["Ada", "--shout"]), ("Ada", 1, True))

    def test_option_equals_syntax(self):
        @command
        def f(x: int = 0):
            return x
        self.assertEqual(f.invoke(["--x=42"]), 42)

    def test_named_positional(self):
        @command
        def f(name: str):
            return name
        self.assertEqual(f.invoke(["--name", "Bo"]), "Bo")

    def test_bool_flag_and_negation(self):
        @command
        def f(active: bool = True):
            return active
        self.assertTrue(f.invoke([]))
        self.assertFalse(f.invoke(["--no-active"]))
        self.assertTrue(f.invoke(["--active"]))

    def test_type_coercion(self):
        @command
        def f(n: int, r: float):
            return (n, r)
        self.assertEqual(f.invoke(["5", "2.5"]), (5, 2.5))

    def test_list_type(self):
        @command
        def f(tags: list = None):
            return tags
        self.assertEqual(f.invoke(["--tags", "a,b,c"]), ["a", "b", "c"])

    def test_missing_required(self):
        @command
        def f(name: str):
            return name
        with self.assertRaises(UsageError):
            f.parse([])

    def test_invalid_value(self):
        @command
        def f(n: int):
            return n
        with self.assertRaises(UsageError):
            f.parse(["notanumber"])

    def test_too_many_args(self):
        @command
        def f(a: str):
            return a
        with self.assertRaises(UsageError):
            f.parse(["x", "y"])

    def test_unknown_option(self):
        @command
        def f(a: str = "x"):
            return a
        with self.assertRaises(UsageError):
            f.parse(["-z"])


class TestEnvLayering(unittest.TestCase):
    def test_env_fallback(self):
        @command(env_prefix="APP_")
        def f(port: int = 8080):
            return port
        # env provides the value
        self.assertEqual(f.parse([], env={"APP_PORT": "9000"})["port"], 9000)

    def test_cli_beats_env(self):
        @command(env_prefix="APP_")
        def f(port: int = 8080):
            return port
        self.assertEqual(f.parse(["--port", "7000"], env={"APP_PORT": "9000"})["port"], 7000)

    def test_default_when_no_env_no_cli(self):
        @command(env_prefix="APP_")
        def f(port: int = 8080):
            return port
        self.assertEqual(f.parse([], env={})["port"], 8080)

    def test_env_required(self):
        @command(env_prefix="APP_")
        def f(token: str):
            return token
        self.assertEqual(f.parse([], env={"APP_TOKEN": "secret"})["token"], "secret")


class TestHelp(unittest.TestCase):
    def test_help_requested(self):
        @command
        def f(name: str, verbose: bool = False):
            "Do a thing."
            return name
        with self.assertRaises(HelpRequested) as ctx:
            f.parse(["--help"])
        text = ctx.exception.text
        self.assertIn("Do a thing.", text)
        self.assertIn("--verbose", text)
        self.assertIn("<name>", text)

    def test_help_shows_env(self):
        @command(env_prefix="APP_")
        def f(port: int = 8080):
            "Serve."
            return port
        with self.assertRaises(HelpRequested) as ctx:
            f.parse(["-h"])
        self.assertIn("APP_PORT", ctx.exception.text)


class TestApp(unittest.TestCase):
    def _app(self):
        app = App("tool", help="A tool.")

        @app.command
        def add(a: int, b: int):
            "Add two numbers."
            return a + b

        @app.command(name="mul")
        def multiply(a: int, b: int):
            return a * b

        return app

    def test_subcommand_dispatch(self):
        app = self._app()
        self.assertEqual(app.invoke(["add", "2", "3"]), 5)
        self.assertEqual(app.invoke(["mul", "2", "3"]), 6)

    def test_unknown_command(self):
        with self.assertRaises(UsageError):
            self._app().parse(["nope"])

    def test_app_help(self):
        with self.assertRaises(HelpRequested) as ctx:
            self._app().parse([])
        text = ctx.exception.text
        self.assertIn("add", text)
        self.assertIn("mul", text)
        self.assertIn("Add two numbers.", text)

    def test_app_env_prefix_inherited(self):
        app = App("tool", env_prefix="TOOL_")

        @app.command
        def serve(port: int = 8080):
            return port

        self.assertEqual(app.invoke(["serve"], env={"TOOL_PORT": "9999"}), 9999)


class TestRunPlainFunction(unittest.TestCase):
    def test_run_wraps_function(self):
        # a bare function passed to Command works
        def f(x: int = 1):
            return x
        cmd = Command(f)
        self.assertEqual(cmd.invoke(["--x", "5"]), 5)


if __name__ == "__main__":
    unittest.main()
