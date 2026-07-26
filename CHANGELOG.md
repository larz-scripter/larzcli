# Changelog

## 0.1.0

First release. Pure Python, zero dependencies.

- @command builds a CLI from a function signature: type hints -> arg types,
  defaults -> options, no-default -> positionals, bool -> --flag/--no-flag.
- Layered resolution: command line > environment variable (env_prefix) > default.
- App for multi-command CLIs (tool <command> [args]) with inherited env_prefix.
- Auto --help/-h (usage, args, options, defaults, env vars); UsageError on bad input.
- Coercion for str/int/float/bool/list (comma). run() prints help/usage + exits.
- 21 tests.
