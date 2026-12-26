"""Exercise installed integration commands in the journey's private desktop session."""
import fcntl
import json
import os
import selectors
import subprocess
import time
import tomllib
from pathlib import Path

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib

runtime = Path(os.environ["XDG_RUNTIME_DIR"])
config = Path(os.environ["XDG_CONFIG_HOME"])
commands = Path("/usr/lib/gooarchy-flavorings")
themes = Path("/usr/share/gooarchy-flavorings/themes")
light = themes / "watercolor-dream-light"
(config / "gooarchy/theme").write_text("nonexistent-theme\n")

# An unresponsive portal falls back to the desktop's selected light mode.
portal = runtime / "gdbus"
portal.write_text("#!/bin/sh\nexec sleep 15\n")
portal.chmod(0o755)
result = subprocess.run(
    [commands / "gooarchy-theme-lookup"], capture_output=True, text=True, check=True,
    timeout=8, env=dict(os.environ, PATH=f"{runtime}:{os.environ['PATH']}"),
)
assert result.stdout.strip() == str(light), result
assert "using watercolor-dream" in result.stderr, result

palette = json.loads(subprocess.check_output(["/usr/lib/scottland/accent.d/20-gooarchy-theme", "--palette"]))
colors = tomllib.loads((light / "colors.toml").read_text())
keys = dict(background="lighter_background", foreground="foreground", muted="light_foreground",
            accent="accent", alert="red", attention="yellow")
assert palette == {key: colors[source] for key, source in keys.items()}, palette

widgets = Path("/usr/share/scottland/widgets")
readers = [widgets / f"gooarchy-{name}/data.py" for name in ("weather", "system-stats")]
assert readers[0].read_bytes() == readers[1].read_bytes()
for reader in readers:
    # A valid widget ID with no publisher on this session bus gives an empty reading.
    with subprocess.Popen(["/usr/bin/python3", reader], stdout=subprocess.PIPE,
                          env=dict(os.environ, SCOTTLAND_WIDGET_ID="fixture")) as process:
        try:
            with selectors.DefaultSelector() as selector:
                selector.register(process.stdout, selectors.EVENT_READ)
                assert selector.select(5), reader
            assert process.stdout.readline() == b"{}\n", reader
        finally:
            process.kill()

# A WG9 publisher on this session bus: each reader shows its first reading, then every update.
INTERFACE = "org.scottland.Widget"
PROPERTIES = "org.freedesktop.DBus.Properties"
FIXTURE = "/org/scottland/widget/fixture"
bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
owned = bus.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
                      "RequestName", GLib.Variant("(su)", ("org.scottland.Widgets", 4)),
                      None, Gio.DBusCallFlags.NONE, 3000, None)
assert owned.unpack()[0] == 1, owned
published = {"data": "{}"}
interface = Gio.DBusNodeInfo.new_for_xml(
    '<node><interface name="org.scottland.Widget">'
    '<property name="Data" type="s" access="read"/></interface></node>').interfaces[0]
# Match Scottland's WG9 publisher on both current and older GLib.
register = getattr(bus, "register_object_with_closures2", bus.register_object)
register(FIXTURE, interface, None, lambda *args: GLib.Variant("s", published["data"]), None)


def publish(reading, invalidate=False):
    published["data"] = json.dumps(reading)
    changed = {} if invalidate else {"Data": GLib.Variant("s", published["data"])}
    bus.emit_signal(None, FIXTURE, PROPERTIES, "PropertiesChanged", GLib.Variant(
        "(sa{sv}as)", (INTERFACE, changed, ["Data"] if invalidate else [])))
    bus.flush_sync(None)


def next_reading(process, label):
    """Serve the reader's Get calls on this bus until it prints its next line."""
    context = GLib.MainContext.default()
    deadline = time.monotonic() + 5
    with selectors.DefaultSelector() as selector:
        selector.register(process.stdout, selectors.EVENT_READ)
        while not selector.select(0.02):
            while context.pending():
                context.iteration(False)
            assert process.poll() is None and time.monotonic() < deadline, label
    return json.loads(process.stdout.readline())


for reader in readers:
    first = {"reader": reader.parent.name, "temperature": 21}
    publish(first)
    with subprocess.Popen(["/usr/bin/python3", reader], stdout=subprocess.PIPE,
                          env=dict(os.environ, SCOTTLAND_WIDGET_ID="fixture")) as process:
        try:
            assert next_reading(process, f"{reader} initial Get") == first
            update = dict(first, temperature=22)
            publish(update)
            assert next_reading(process, f"{reader} Data update") == update
            refreshed = dict(first, temperature=23)
            publish(refreshed, invalidate=True)
            assert next_reading(process, f"{reader} invalidated Data") == refreshed
        finally:
            process.kill()

request = runtime / "gooarchy-wallpaper.request"
ack = runtime / "gooarchy-wallpaper.ack"
with (runtime / "gooarchy-wallpaper.lock").open("w") as lock:
    fcntl.flock(lock, fcntl.LOCK_EX)
    for response in ("legacy", "confirmed", "unconfirmed", "timeout"):
        request.unlink(missing_ok=True)
        with subprocess.Popen([commands / "gooarchy-theme-refresh"], stderr=subprocess.PIPE,
                              text=True, env=dict(os.environ, WAYLAND_DISPLAY="wayland-test")) as refresh:
            try:
                deadline = time.monotonic() + 4
                while not request.exists():
                    assert refresh.poll() is None and time.monotonic() < deadline, response
                    time.sleep(0.02)
                token = request.read_text().strip()
                if response != "timeout":
                    applied = "/image" if response == "confirmed" else None
                    payload = token if response == "legacy" else json.dumps(
                        dict(token=token, requested="/image", applied=applied))
                    pending = ack.with_suffix(".tmp")
                    pending.write_text(payload)
                    pending.replace(ack)
                _, error = refresh.communicate(timeout=8)
                assert refresh.returncode == 0, error
                assert ("live application is unconfirmed" in error) == (response != "confirmed"), error
                assert ("within five seconds" in error) == (response == "timeout"), error
                assert "wallpaper refresh failed" not in error, error
            finally:
                if refresh.poll() is None:
                    refresh.kill()
print("PASS installed catalogue fallback, widget palette, readers and their live updates, wallpaper refresh outcomes")
