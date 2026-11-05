# SSH and Python (Ubuntu)

## `install ssh`
Installs `openssh-server`, enables and starts the service, runs `ufw allow ssh`, and prints the `ssh user@ip` command to connect.

## `install python`
Runs `apt upgrade`, installs `python3`, `python3-pip` and `python3-venv`, and creates `~/venv` if missing. Activate it with `source ~/venv/bin/activate`.
