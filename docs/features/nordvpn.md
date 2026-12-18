# NordVPN

```bash
network-kit install nordvpn              # asks for the token, hidden (Linux)
network-kit install nordvpn YOUR_TOKEN
network-kit install nordvpn --dry-run
```

On Linux this upgrades the system packages, adds NordVPN's apt key and repository (if missing),
installs the client, logs in with the token unless already logged in, and turns on autoconnect and
meshnet. macOS uses `brew install --cask nordvpn` and Windows `winget install --id
NordSecurity.NordVPN`; log in in the app there.

Generate a token in your Nord Account. It is masked in all output, but the `nordvpn` CLI only takes
it as an argument (`nordvpn login --token`), so it is briefly visible to other users of the machine
in the process list while that command runs. Passing it to network-kit as an argument also leaves
it in your shell history, so prefer the prompt.
