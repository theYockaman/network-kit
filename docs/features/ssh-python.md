# SSH and Python (Linux)

## `install ssh`

Installs `openssh-server`, enables and starts the `ssh` service, runs `ufw allow ssh`, and prints
the `ssh user@ip` command to connect.

## `install python`

Runs `apt upgrade`, installs `python3`, `python3-pip` and `python3-venv`, and creates `~/venv` if
missing (owned by you). Activate it with `source ~/venv/bin/activate`.

Both accept `--dry-run`, and both are Linux only (apt); on macOS or Windows they report that they
are not supported.
