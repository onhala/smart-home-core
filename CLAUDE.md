# Claude Code Instructions

- Read [README.md](README.md) before changing the shared Smart Home library.
- The library reads MQTT credentials from the target LoxBerry system; it is not the source of truth for home-infrastructure credentials.
- For shared infrastructure access and the encrypted `.env.enc` restore procedure, use the private [`home-infrastructure` credentials vault guide](https://github.com/onhala/home-infrastructure/blob/main/04_backups_security/credentials_vault.md).
- Never copy actual passwords, tokens, or keys into this repository, logs, or chat. If access is missing, request repository access or ask the user to perform a local step instead.
