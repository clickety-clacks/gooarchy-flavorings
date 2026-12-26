"""Trace the shipped WG9 reader's initial Get and a later property change on a private bus."""
import json
import os
from pathlib import Path
import selectors
import subprocess
import sys
import time

from gi.repository import Gio, GLib

PATH = "/org/scottland/widget/trace"
NAME = "org.scottland.Widgets"
INTERFACE = "org.scottland.Widget"
PROPERTIES = "org.freedesktop.DBus.Properties"


def serve():
    bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    node = Gio.DBusNodeInfo.new_for_xml(
        f'<node><interface name="{INTERFACE}"><property name="Data" type="s" access="read"/></interface></node>'
    )
    state = {"status": "no-location"}

    def change():
        state.update(status="current", temperature="17°", icon="weather-clear")
        value = GLib.Variant("s", json.dumps(state))
        bus.emit_signal(None, PATH, PROPERTIES, "PropertiesChanged",
                        GLib.Variant("(sa{sv}as)", (INTERFACE, {"Data": value}, [])))
        print("PropertiesChanged sent", flush=True)
        return False

    def get(connection, sender, path, interface, name):
        print(f"Get {path} {interface}.{name}", flush=True)
        GLib.timeout_add(400, change)
        return GLib.Variant("s", json.dumps(state))

    bus.register_object(PATH, node.interfaces[0], None, get, None)
    Gio.bus_own_name_on_connection(bus, NAME, Gio.BusNameOwnerFlags.NONE,
                                   lambda *_: print("Ready", flush=True), None)
    GLib.MainLoop().run()


def observe(script):
    env = dict(os.environ, SCOTTLAND_WIDGET_ID="trace", PYTHONUNBUFFERED="1")
    children = []
    with selectors.DefaultSelector() as events:
        def start(command, label):
            process = subprocess.Popen(command, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            children.append(process)
            events.register(process.stdout, selectors.EVENT_READ, label + " stdout")
            events.register(process.stderr, selectors.EVENT_READ, label + " stderr")
        try:
            start([sys.executable, __file__, "--publish"], "publisher")
            end = time.monotonic() + 6
            while time.monotonic() < end:
                for key, _ in events.select(max(0, end-time.monotonic())):
                    chunk = os.read(key.fd, 65536)
                    if not chunk:
                        events.unregister(key.fileobj)
                        continue
                    print(f"{key.data}: {chunk.decode(errors='replace').rstrip()}", flush=True)
                    if key.data == "publisher stdout" and b"Ready" in chunk and len(children) == 1:
                        start([sys.executable, str(script)], "reader")
        finally:
            for process in reversed(children):
                process.terminate()
                process.wait()


if __name__ == "__main__":
    if sys.argv[1] == "--publish":
        serve()
    else:
        observe(Path(sys.argv[1]))
