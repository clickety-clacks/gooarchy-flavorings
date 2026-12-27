# Gooarchy flavorings

Gooarchy flavorings on top of Scottland: which app widgets you get (and whose), plus the app defaults
the distro chooses. Installed by the Gooarchy distro and by Scottland's Omarchy adapter.

Scottland defines what a widget is; this package chooses which ones ship. Where Omarchy has no
equivalent concept (widgets, for example), these are additions, not overrides. Flavorings override an
Omarchy choice only where that gives a better core Gooarchy experience than Omarchy's binding, and
every override is listed in the user's report with what changed and why. App tuning uses
package-owned files and remains removable.

This repository is the source of record for Gooarchy's flavorings; they used to live in the gooarchy
repository's `flavorings/` directory, and their history came with them. The Watercolor Dream themes
came the same way from Scottland's `omarchy/themes/`.

## What's here

| Path | What | Installed as |
|---|---|---|
| `scottland/flavorings.ini` | Touchpad, file manager, browser and transparency-toggle keys for Scottland | `/usr/share/gooarchy-flavorings/scottland.ini` |
| `scottland/widgets/weather/` | Weather rail widget package | `/usr/share/scottland/widgets/gooarchy-weather/` |
| `scottland/widgets/system-stats/` | System Stats rail widget package | `/usr/share/scottland/widgets/gooarchy-system-stats/` |
| `scottland/config.d/`, `autostart.d/`, `accent.d/` | Scottland hooks: append the config above, start the wallpaper and the per-user defaults, give halos the theme's accent | `/usr/lib/scottland/<hook dir>/` |
| `bin/gooarchy-theme` | Switch between the light and dark theme | `/usr/bin/gooarchy-theme` |
| `bin/gooarchy-flavorings-apply` | Fill in per-user defaults, once each, only where nothing is set | `/usr/bin/gooarchy-flavorings-apply` |
| `libexec/gooarchy-wallpaper` | The theme's wallpaper, following light and dark | `/usr/lib/gooarchy-flavorings/gooarchy-wallpaper` |
| `libexec/gooarchy-theme-integrations` | One Strata Watercolor theme entry and Chromium managed color, updated with the session color-scheme | `/usr/lib/gooarchy-flavorings/gooarchy-theme-integrations` |
| `libexec/gooarchy-browser-policy` | Root-owned writer for Chromium's fixed managed-policy path | `/usr/lib/gooarchy-flavorings/gooarchy-browser-policy` |
| `etc/sudoers.d/90-gooarchy-browser-policy` | Passwordless permission for the color-only writer | `/etc/sudoers.d/90-gooarchy-browser-policy` (installed only after `visudo` validation) |
| systemd user enablement | Enables Agentd and the attention bridge in the user's default target | `/usr/lib/systemd/user/default.target.wants/` |
| `themes/watercolor-dream-light/`, `watercolor-dream-dark/` | The Watercolor Dream themes as complete Omarchy theme directories, exactly as Scottland had them | each directory as it is, links kept, at `/usr/share/gooarchy-flavorings/themes/<theme>/`, with `background.webp` and `ghostty` generated from the theme beside it |
| `themes/ghostty-theme.py` | Builds a Ghostty theme from a theme's `colors.toml` (at install) | not installed |
| `tmux/tmux.conf`, `profile.d/`, `xdg/` | tmux titles, mosh titles, default apps | `/etc/tmux.conf`, `/etc/profile.d/`, `/etc/xdg/` |
| `tests/flavorings-apply-test.py` | Tests `gooarchy-flavorings-apply` in throwaway home directories | not installed |
| `tests/widget-packages-test.py` | Checks both WG7 manifests and the staged widget install tree | not installed |
| `tests/theme-integrations-test.py` | Tests Strata preservation, Chromium policy refresh, Omarchy inertness and staged install | not installed |
| `tests/agentd-attention-package-test.py` | Checks the staged Agentd unit enablement links and package boundary | not installed |
| `LICENSES/omarchy-browser-policy-MIT.txt` | Retained notice for the Omarchy-derived Chromium policy integration | `/usr/share/licenses/gooarchy-flavorings/omarchy-browser-policy-MIT.txt` |

## On Omarchy

Installed by Scottland's Omarchy adapter, the flavorings keep Omarchy's own look and keys:

- The Agentd attention bridge is enabled for user sessions on both Gooarchy and the Omarchy adapter.

- The look stays Omarchy's. The wallpaper hook starts nothing, and `gooarchy-flavorings-apply` neither
  sets the color scheme nor touches Chromium or Ghostty (those steps aren't marked as applied either).
- Super+Shift+F and Super+Shift+B stay Omarchy's file manager and browser: the config hook leaves
  those two bindings out. The touchpad and screenshot settings are appended as on Gooarchy.
- Super+Backspace adds Scottland's focused-window transparency toggle; the adapter keeps skipping
  Omarchy's Hyprland-only native toggle.
- Everything else that takes effect over what the user had is listed in Scottland's override report,
  with what it was and what it is now: the Claude Code and Codex bells Gooarchy set (while
  they're still set that way), the tmux and mosh titles where the user's own config doesn't set
  them, and each default app from `/etc/xdg/scottland-mimeapps.list` that wins over the one the
  user had. The list is a per-user fragment,
  `~/.config/scottland/override-report.d/gooarchy-flavorings.txt`, which the config hook and
  `gooarchy-flavorings-apply` bring up to date (rewriting it only when it changes, removing it when
  nothing is left). Strata opens folders only where it's installed; without it, folders open as
  before and the report doesn't mention it.

Omarchy is recognized by its directory, `$OMARCHY_PATH` or `/usr/share/omarchy`.

## Installing and packaging

    make install DESTDIR=<root>

A package builds from a pinned commit of this repository by running that command into its package
root. It needs make, Python and `visudo`; installation validates the narrowly scoped sudoers rule
before placing it in the package root. The package's runtime dependencies and backup files stay with
the package recipe. The installed paths are fixed because the scripts refer to them directly.

## Testing

    make test
    python3 tests/widget-packages-test.py

It needs Python and a POSIX shell: the desktop commands it calls, and Omarchy, are stand-ins. The
tests use temporary homes and policy directories; they do not invoke the privileged writer or modify
a live browser profile. They cover catalogue selection and refresh, app theme integration and
preservation, and Omarchy's inert behavior. Staged-install tests use a `visudo` stand-in so sudoers
parsing does not gate product behavior checks. A real `make install` still requires `visudo` and
validates the narrowly scoped sudoers rule before installing it; that is an installation safety
control.

The widget package test checks the two canonical app IDs from Scottland core and stages
`make install` into a temporary directory. It verifies only the two widget packages appear under
Scottland's widget root; it does not install into the running system.

## Choices so far
- File browser: [Strata](https://github.com/lgse/strata) (Mike, 2026-10-04), installed and set as the file manager.

## Creating a subproject

Commit the component’s executable journey at `components/<name>/tests/e2e/run`.
For example, an editor component can commit `components/editor/tests/e2e/run`.
That file declares the component in a fresh checkout. The native command runs
from the root of the staged revision and can call the component’s existing suite.

On a fleet client, set `ORG_E2E_RUNNER` to the shared Python runner or put
`org-e2e` on PATH. The normal `make test` now prepares the package root and
each declared component before running its product checks. Use `make setup`
to prepare the same harnesses without running the checks. The existing
hosted fast-check continues to install and exercise the package on its VM.

### Running the installed-package journey

Flavorings and its Sunlight hooks share the installed-package journey at the
repository root. Initial setup can run before reserving a VM. Before execution,
set `GOOARCHY_TEST_IMAGE` to the fleet’s read-only Arch image filename and
`GOOARCHY_VM_IMAGE_SHA256` to its checksum, then repeat `make setup`.
From the repository root, run
`sh org-e2e/run linux-vm --memory-mib 4608 --cpus 2`. The VM boots a fresh
overlay, installs the package and desktop dependencies, and runs
`make test-installed` as an unprivileged guest user. Its allocation retains
the serial log.

The source revision defaults to HEAD. Set `FLAVORINGS_REVISION` to stage
another locally available commit. The VM driver comes from the committed
checkout HEAD. The staged invocation records both revisions. Rerunning setup
refreshes the staged source, command and fixture values, and preserves custom
journey scripts, launchers and extra input files.

For a one-off run in a scratch directory, use
`tools/setup-subproject DIRECTORY -- COMMAND [ARG ...]`.
