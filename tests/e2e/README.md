# Installed Flavorings journey

In a disposable Linux guest, install the checkout with the ordinary package entry point and run the journey as the guest's unprivileged user.

```sh
sudo make install
make test-installed
```

The guest needs Make, Python 3.11 or later, visudo, D-Bus, GNOME desktop schemas, GSettings with the dconf backend, the dconf CLI, procps and xdg-user-dirs. The install writes system package files and the theme integration may update the guest's Chromium policy. Discard the guest after the run.

The PR and merge-group fast checks install the checkout and run this target on a fresh Linux runner.

The runner creates a fresh home and session bus for each case, invokes the installed Scottland autostart hook and reads the resulting desktop settings. On Gooarchy it checks both installed theme variants, a manual change across a second startup and the CLI response to enabling and disabling Sunlight. The second session uses the documented OMARCHY_PATH directory setting to select Omarchy behavior. It checks that login preserves an existing dark preference and Ghostty configuration. Two additional fresh homes run the installed `gooarchy-flavorings-apply` command directly and check that it reports the next scheduled change only when Sunlight is enabled. In the first session the installed Weather and System Stats readers each read a test publisher of Scottland's widget data on the session bus: they print its first reading, a changed reading and a re-read after the data is invalidated. Scottland's scheduler and graphical session tests run in their respective suites.

## Widget windows

The graphical widget journey is an additional acceptance run. It requires a disposable
Linux guest with Quickshell, Python GObject/Gio bindings, a private Wayfire compositor with the
`ipc`, `ipc-rules` and `stipc` plugins enabled, grim, and the install dependencies above. Run it on a fresh private
session bus; do not run it on a daily desktop:

```sh
dbus-run-session -- python3 tests/e2e/widget-windows.py --output /tmp/widget-evidence
```

It stages the ordinary install and launches Weather and System Stats from source,
staged packages and independent package copies. A WG9 D-Bus publisher supplies initial,
malformed, invalid, current and updated readings. An observation-only QML timer records
visible text, window geometry and palette values from the actual scene. The journey
checks palette reload and scaling, clicks each native window and verifies the Open
method reaches the publisher, then closes its final window and checks both Quickshell
and its actual data reader exit. Full window logs and JSON results include startup time
and process RSS for paired baseline/candidate evidence. These instrumented timings are
functional-run observations, not a substitute for uninstrumented performance analysis.
Missing graphical dependencies fail the run; hosted fast checks do not imply that this
acceptance journey passed.

Use `--root /path/to/exact-checkout` to run the same harness against a separate
baseline or candidate checkout. Use a fresh output directory for each run. Each
successful journey appends a record to `results.jsonl` and saves an PNG window
screenshot alongside its log (six records, logs and screenshots per full run).
The runner supplies `WAYLAND_DISPLAY` and `WAYFIRE_SOCKET`; the journey launches
Qt with the Wayland platform. It uses manifest exec commands and package working
directories. Independent packages are archived with links preserved, then launched
one at a time with source, install and peer package directories absent. Retained
links fail the standalone-package assertion rather than being silently dereferenced.

Before each launch the journey checks WG9 Get through `busctl`, independently
observes a real PropertiesChanged signal, and runs the unmodified packaged reader
against that publisher. It retains `*-get.log`, `*-bus.json`, `*-reader.stdout` and
`*-reader.stderr`, including on a failed reader update. Publisher registration uses
the same current/legacy GLib selection as Scottland. These checks do not replace
the rendered-text update assertions. Wayfire float geometry is rounded outward
for grim crops and to integer center coordinates for native pointer input.
