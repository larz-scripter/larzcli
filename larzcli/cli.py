"""Turn functions into command-line interfaces.

You write a normal, type-annotated function; larzcli reads its signature and
builds the CLI — arguments, types, defaults, flags, and ``--help`` — so there's
no parser to hand-configure and no place for the CLI and the function to drift
apart.

    from larzcli import command, run

    @command
    def greet(name: str, count: int = 1, shout: bool = False):
        \"\"\"Greet someone.\"\"\"
        for _ in range(count):
            print(("HI " if shout else "Hi ") + name)

    if __name__ == "__main__":
        run(greet)          # greet Ada --count 3 --shout

The differentiator: options resolve in **layers — command line, then environment
variable, then default** — so the same command is configurable in a 12-factor
way without extra code. Give a command an ``env_prefix`` and every option gains
an ``PREFIX_OPTION`` env fallback.
"""

import inspect
import os
import sys

_EMPTY = inspect.Parameter.empty


class UsageError(Exception):
    """Bad command-line input. Carries the command for a usage message."""

    def __init__(self, message, command=None):
        self.command = command
        super(UsageError, self).__init__(message)


class HelpRequested(Exception):
    """Raised when ``-h``/``--help`` is passed; carries the help text."""

    def __init__(self, text):
        self.text = text
        super(HelpRequested, self).__init__("help")


def _norm(name):
    return name.replace("-", "_")


def _coerce(raw, annotation):
    if isinstance(raw, bool):
        return raw
    if annotation in (bool,):
        return str(raw).strip().lower() in ("1", "true", "yes", "on")
    if annotation in (int,):
        return int(raw)
    if annotation in (float,):
        return float(raw)
    if annotation in (list,) or getattr(annotation, "__origin__", None) in (list,):
        if isinstance(raw, list):
            return raw
        return [p.strip() for p in str(raw).split(",") if p.strip()]
    return raw                                  # str / unknown -> as-is


class Param(object):
    def __init__(self, param):
        self.name = param.name
        self.default = param.default
        ann = param.annotation
        if ann is _EMPTY:
            ann = bool if isinstance(self.default, bool) else \
                type(self.default) if self.default is not _EMPTY else str
        self.annotation = ann
        self.is_flag = ann is bool
        self.required = self.default is _EMPTY and not self.is_flag
        self.positional = self.required

    def resolved_default(self):
        if self.default is not _EMPTY:
            return self.default
        return False if self.is_flag else None


class Command(object):
    """A CLI command built from a function."""

    def __init__(self, func, name=None, env_prefix=None):
        self.func = func
        self.name = name or func.__name__.replace("_", "-")
        self.env_prefix = env_prefix
        self.help = (inspect.getdoc(func) or "").strip()
        self.params = []
        for p in inspect.signature(func).parameters.values():
            if p.kind in (p.VAR_POSITIONAL, p.VAR_KEYWORD):
                continue
            self.params.append(Param(p))
        self._by_name = {p.name: p for p in self.params}

    # -- parsing -----------------------------------------------------------

    def parse(self, argv, env=None):
        """Parse ``argv`` (list of strings) into a kwargs dict, applying the
        command-line → env → default layering. Raises :class:`UsageError` or
        :class:`HelpRequested`."""
        env = os.environ if env is None else env
        positionals = []
        options = {}
        i = 0
        while i < len(argv):
            tok = argv[i]
            if tok in ("-h", "--help"):
                raise HelpRequested(self.format_help())
            if tok.startswith("--"):
                key = tok[2:]
                if "=" in key:
                    key, val = key.split("=", 1)
                    options[_norm(key)] = val
                else:
                    nk = _norm(key)
                    if nk.startswith("no_") and self._is_flag(nk[3:]):
                        options[nk[3:]] = False
                    elif self._is_flag(nk):
                        options[nk] = True
                    else:
                        i += 1
                        if i >= len(argv):
                            raise UsageError("option --%s needs a value" % key, self)
                        options[nk] = argv[i]
            elif tok.startswith("-") and len(tok) > 1:
                raise UsageError("unknown option %s" % tok, self)
            else:
                positionals.append(tok)
            i += 1

        pos_params = [p for p in self.params if p.positional]
        if len(positionals) > len(pos_params):
            raise UsageError("too many arguments", self)

        kwargs = {}
        for idx, p in enumerate(self.params):
            if p.name in options:
                raw = options[p.name]
            elif p.positional and idx < len(pos_params) and \
                    pos_params.index(p) < len(positionals):
                raw = positionals[pos_params.index(p)]
            elif self.env_prefix and (self.env_prefix + p.name.upper()) in env:
                raw = env[self.env_prefix + p.name.upper()]
            elif p.default is not _EMPTY:
                kwargs[p.name] = p.default
                continue
            elif p.is_flag:
                kwargs[p.name] = False
                continue
            else:
                raise UsageError("missing required argument: %s" % p.name, self)
            try:
                kwargs[p.name] = _coerce(raw, p.annotation)
            except (ValueError, TypeError):
                raise UsageError("invalid value for %s: %r (expected %s)"
                                 % (p.name, raw, p.annotation.__name__), self)
        return kwargs

    def _is_flag(self, name):
        p = self._by_name.get(name)
        return p is not None and p.is_flag

    def invoke(self, argv, env=None):
        """Parse and call the function; returns its result."""
        return self.func(**self.parse(argv, env))

    # -- help --------------------------------------------------------------

    def format_help(self):
        pos = [p for p in self.params if p.positional]
        opts = [p for p in self.params if not p.positional]
        usage = "usage: %s" % self.name
        for p in pos:
            usage += " <%s>" % p.name
        if opts:
            usage += " [options]"
        lines = [usage, ""]
        if self.help:
            lines += [self.help, ""]
        if pos:
            lines.append("arguments:")
            for p in pos:
                lines.append("  %-20s %s" % (p.name, p.annotation.__name__))
            lines.append("")
        if opts:
            lines.append("options:")
            for p in opts:
                flag = "--%s" % p.name.replace("_", "-")
                if p.is_flag:
                    desc = "flag (default %s)" % p.resolved_default()
                else:
                    desc = "%s (default %r)" % (p.annotation.__name__, p.resolved_default())
                if self.env_prefix:
                    desc += " [env %s]" % (self.env_prefix + p.name.upper())
                lines.append("  %-20s %s" % (flag, desc))
            lines.append("  %-20s %s" % ("-h, --help", "show this help"))
        return "\n".join(lines)


class App(object):
    """A multi-command CLI (``tool <command> [args]``)."""

    def __init__(self, name="cli", help="", env_prefix=None):
        self.name = name
        self.help = help
        self.env_prefix = env_prefix
        self.commands = {}

    def command(self, func=None, name=None, env_prefix=None):
        def register(f):
            cmd = Command(f, name=name, env_prefix=env_prefix or self.env_prefix)
            self.commands[cmd.name] = cmd
            return f
        return register(func) if func is not None else register

    def parse(self, argv, env=None):
        if not argv or argv[0] in ("-h", "--help"):
            raise HelpRequested(self.format_help())
        name = argv[0]
        if name not in self.commands:
            raise UsageError("unknown command: %s" % name, None)
        return self.commands[name], self.commands[name].parse(argv[1:], env)

    def invoke(self, argv, env=None):
        cmd, kwargs = self.parse(argv, env)
        return cmd.func(**kwargs)

    def format_help(self):
        lines = ["usage: %s <command> [args]" % self.name, ""]
        if self.help:
            lines += [self.help, ""]
        lines.append("commands:")
        for name in sorted(self.commands):
            first = (self.commands[name].help or "").splitlines()[0] \
                if self.commands[name].help else ""
            lines.append("  %-16s %s" % (name, first))
        return "\n".join(lines)


def run(target, argv=None, env=None):
    """Run a :class:`Command`/:class:`App` (or a plain decorated function) against
    ``argv`` (defaults to ``sys.argv[1:]``). Prints help/usage and exits like a
    normal CLI. Returns the function's result on success."""
    if argv is None:
        argv = sys.argv[1:]
    if callable(target) and not isinstance(target, (Command, App)):
        target = Command(target)
    try:
        return target.invoke(argv, env)
    except HelpRequested as h:
        print(h.text)
        sys.exit(0)
    except UsageError as e:
        sys.stderr.write("error: %s\n" % e)
        if e.command is not None:
            sys.stderr.write(e.command.format_help() + "\n")
        sys.exit(2)
