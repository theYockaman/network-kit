# NordVPN

```bash
sudo network-utility install nordvpn            # prompts for the token (hidden)
sudo network-utility install nordvpn YOUR_TOKEN
```

On Ubuntu this adds NordVPN's apt repo, installs the client, logs in with the token, and enables autoconnect and meshnet. macOS uses Homebrew and Windows uses winget. Generate a token in your Nord Account. Passing it as an argument leaves it in shell history, so prefer the prompt.
