# Installed Flavorings journey

In a disposable Linux guest, install the checkout with the ordinary package entry point and run the journey as the guest's unprivileged user.

```sh
sudo make install
make test-installed
```

The guest needs Make, Python 3.11 or later, visudo, D-Bus, GNOME desktop schemas, GSettings with the dconf backend, the dconf CLI, procps and xdg-user-dirs. The install writes system package files and the theme integration may update the guest's Chromium policy. Discard the guest after the run.

The PR and merge-group fast checks install the checkout and run this target on a fresh Linux runner.

The runner creates a fresh home and session bus for each case, invokes the installed Scottland autostart hook and reads the resulting desktop settings. On Gooarchy it checks both installed theme variants, a manual change across a second startup and the CLI response to enabling and disabling Sunlight. The second session uses the documented OMARCHY_PATH directory setting to select Omarchy behavior. It checks that login preserves an existing dark preference and Ghostty configuration. Two additional fresh homes run the installed `gooarchy-flavorings-apply` command directly and check that it reports the next scheduled change only when Sunlight is enabled. In the first session the installed Weather and System Stats readers each read a test publisher of Scottland's widget data on the session bus: they print its first reading, a changed reading and a re-read after the data is invalidated. Scottland's scheduler and graphical session tests run in their respective suites.
