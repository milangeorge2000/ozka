# Security

## Report a problem
Use [private vulnerability reporting](https://github.com/milangeorge2000/ozka/security/advisories/new).
Please do not open a public issue. Only the latest release gets fixes.

## What is protected
- **Commands** run under macOS `sandbox-exec`: no network, no writing outside the project and a temp
  folder, no reading files elsewhere in your home folder.
- **Git settings and hooks** cannot be changed by commands or edits, because git runs programs they name.
- **Everything that leaves the sandbox** asks first, even with `--auto`: web pages, pushes and plugin
  calls. The exception is plugin tools listed in `autoApprove`.
- **Pushes** go only to new, unshared branches, and are never forced.
- **Plugins** are never loaded from the project you open.

## What is not
- Commands can read files outside your home folder, such as `/etc`.
- Commands can read everything in the project, including its `.env`, and that text goes to the model provider.
- Tickets, logs and web pages can contain text that tries to steer the model. Your approval is the defence: read it.
- A plugin's local server runs with your full permissions.
- `sandbox-exec` is deprecated by Apple, although macOS still uses it.

## Keys
Keys live only in `.env`, which git ignores. Gitleaks checks every commit, and CI checks the whole history.
If a key leaks, revoke it first and clean up second.
