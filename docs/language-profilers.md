# Optional language profilers

Go profiling is built into `rc`. Other languages run a separate add-on that `rc` finds on
`PATH`. It can come from the language's own tooling or from a system package, and `rc` does
not care which:

- **TypeScript:** `brew install runtimeconditions/tools/rc-profiler-typescript`,
  `apt install rc-profiler-typescript` (Debian/Ubuntu), or `dnf`/`yum install rc-profiler-typescript`
  (Fedora/RHEL). apt/dnf/yum need the [package source setup](../README.md#install) first.
- **Java:** `brew install runtimeconditions/tools/rc-profiler-java`,
  `apt install rc-profiler-java`, or `dnf`/`yum install rc-profiler-java`.
- **Python:** `brew install runtimeconditions/tools/rc-profiler-python`, or
  `pipx install runtimeconditions-profiler` or `uv tool install runtimeconditions-profiler`. It
  reads the binding packages from the workload's virtual environment, not its own (see below).
- **Rust:** `brew install runtimeconditions/tools/rc-profiler-rust`,
  `apt install rc-profiler-rust`, or `dnf`/`yum install rc-profiler-rust`. With Rust 1.100 or
  newer, `cargo install --locked runtimeconditions-rust-profiler` also works; it puts
  `rc-profiler-rust` in cargo's `bin` directory, usually `~/.cargo/bin`, which must be on `PATH`.

| Command | Purpose |
| --- | --- |
| `rc profile typescript <command> [flags]` | Run the installed TypeScript profiler. |
| `rc profile java <command> [flags]` | Run the installed Java profiler. |
| `rc profile python <command> [flags]` | Run the installed Python profiler. |
| `rc profile rust <command> [flags]` | Run the installed Rust profiler. |
| `rc plugins list [--output yaml]` | Show the Go profiler and each add-on's status, version, and path. |

Everything after `typescript`, `java`, `python`, or `rust` goes to the add-on unchanged, so it
keeps its own flags (for example `--project` instead of `--dir`, and `--classpath` for Java).
`rc` looks for `rc-profiler-typescript`, then `runtimeconditions-typescript-profiler`, or
`rc-profiler-java`, `runtimeconditions-python-profiler`, or `rc-profiler-rust`, on `PATH`;
`RC_TYPESCRIPT_PROFILER`, `RC_JAVA_PROFILER`, `RC_PYTHON_PROFILER`, or `RC_RUST_PROFILER` can
name an absolute path instead. It runs the add-on only if `--version --json` lists the core
profile schema `rc` targets (0.4.0). The add-on's output and exit status pass through. When
`rc` invokes an add-on, it sets `RC_COMMAND_PREFIX` in its environment (for example
`rc profile typescript`), so the add-on's usage text and diagnostics can suggest
commands the user can copy directly.

The Java launcher chooses the JDK, not `rc`: `RC_JAVA_HOME`, then `JAVA_HOME`, then the
runtime bundled in its system package, then `java` on `PATH`. It needs JDK 17 or newer and
says so when none is found.

The Python profiler runs on the interpreter of its own environment (Python 3.11 or newer). It
reads the binding packages from the workload's environment: the one `--python` names, the active
virtual environment (`$VIRTUAL_ENV`), or `.venv` or `venv` in the project, in that order. It runs
that interpreter once to read its module search path, so use it only on checkouts you trust, or
pass `--python` yourself. `rc profile python verify-bindings --project DIR` prints which
interpreter's packages it read.

The Rust profiler runs `cargo metadata --locked` in the project to find the binding crates, so
the project needs a Rust toolchain with cargo and an up-to-date `Cargo.lock`. It uses the cargo
named by the `CARGO` environment variable, or `cargo` on `PATH`, and says so when it cannot start
it. It does not build the project, but cargo reads the project's `.cargo/config.toml`, which can
name programs for cargo to run, so use it only on checkouts you trust. cargo may also download
the crates in `Cargo.lock`; set `CARGO_NET_OFFLINE=true` to stop that.
`rc profile rust verify-bindings --project DIR` lists the binding crates it found.
