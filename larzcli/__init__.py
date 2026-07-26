"""larzcli — define a function, get a CLI. Pure Python, zero dependencies.

Write a normal type-annotated function and larzcli builds the command-line
interface from its signature — arguments, types, defaults, boolean flags, and
``--help`` — so the CLI and the code can never drift apart, and there's no parser
to configure.

    from larzcli import command, run

    @command
    def greet(name: str, count: int = 1, shout: bool = False):
        \"\"\"Greet someone.\"\"\"
        for _ in range(count):
            print(("HI " if shout else "Hi ") + name)

    if __name__ == "__main__":
        run(greet)          # greet Ada --count 3 --shout

Multi-command apps and a unique twist — options resolve in **layers: command
line → environment variable → default** — make 12-factor CLIs trivial:

    from larzcli import App
    app = App("tool", env_prefix="TOOL_")

    @app.command
    def serve(host: str = "127.0.0.1", port: int = 8080):
        ...                 # tool serve --port 9000  OR  TOOL_PORT=9000 tool serve

    app.run()

Part of the Larz stack — https://github.com/larz-scripter/larzcli
"""

import sys

from .cli import App, Command, HelpRequested, UsageError, run


def command(func=None, name=None, env_prefix=None):
    """Decorator that wraps a function as a :class:`Command`."""
    def make(f):
        return Command(f, name=name, env_prefix=env_prefix)
    return make(func) if func is not None else make


# convenience: let App.run() work like the module-level run()
def _app_run(self, argv=None, env=None):
    if argv is None:
        argv = sys.argv[1:]
    return run(self, argv, env)


App.run = _app_run

__version__ = "0.1.0"

__all__ = ["command", "run", "App", "Command", "UsageError", "HelpRequested",
           "__version__"]
