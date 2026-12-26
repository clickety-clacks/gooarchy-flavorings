#!/usr/bin/env python3
"""Real Quickshell journey; run under dbus-run-session in a disposable Wayfire guest."""
import argparse
import json
import math
import os
from pathlib import Path
import shlex
import socket
import shutil
import subprocess
import tarfile
import tempfile
import time
import tomllib

import gi

gi.require_version('Gio', '2.0')
from gi.repository import Gio, GLib

ROOT = Path(__file__).resolve().parents[2]
INTERFACE = 'org.scottland.Widget'
PROPERTIES = 'org.freedesktop.DBus.Properties'
XML = '''<node><interface name="org.scottland.Widget">
<property name="Data" type="s" access="read"/><method name="Open"/>
</interface></node>'''
# Observe the actual scene; retain each widget's unmodified data reader and layout.
PROBE = '''
    Timer {
        interval: 100; running: true; repeat: true
        onTriggered: {
            const texts = [];
            function walk(item) {
                if (item.visible && typeof item.text === "string") texts.push(item.text);
                if (item.children) for (const child of item.children) walk(child);
            }
            walk(root.contentItem);
            console.log("WIDGET_SNAPSHOT " + JSON.stringify({width: root.width,
                height: root.height, background: String(root.background),
                foreground: String(root.foreground), texts: texts}));
        }
    }
'''


def pump():
    context = GLib.MainContext.default()
    while context.pending():
        context.iteration(False)


def until(predicate, description, timeout=12):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        pump()
        value = predicate()
        if value:
            return value
        time.sleep(.02)
    raise AssertionError('Timed out: ' + description)


def ipc(method, **data):
    """Wayfire's length-prefixed JSON IPC, without an extra client dependency."""
    with socket.socket(socket.AF_UNIX) as client:
        client.settimeout(5)
        client.connect(os.environ['WAYFIRE_SOCKET'])
        payload = json.dumps(dict(method=method, data=data)).encode()
        client.sendall(len(payload).to_bytes(4, 'little') + payload)

        def receive(size):
            result = b''
            while len(result) < size:
                part = client.recv(size - len(result))
                if not part:
                    raise RuntimeError('Wayfire IPC disconnected')
                result += part
            return result

        reply = json.loads(receive(int.from_bytes(receive(4), 'little')))
        assert not isinstance(reply, dict) or 'error' not in reply, reply
        return reply


class Publisher:
    def __init__(self):
        self.data = '{}'
        self.opens = 0
        self.events = []
        self.connection = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        reply = self.connection.call_sync('org.freedesktop.DBus', '/org/freedesktop/DBus',
            'org.freedesktop.DBus', 'RequestName', GLib.Variant('(su)', ('org.scottland.Widgets', 4)),
            None, Gio.DBusCallFlags.NONE, 3000, None)
        assert reply.unpack()[0] == 1, 'Use a fresh private session bus'
        info = Gio.DBusNodeInfo.new_for_xml(XML).interfaces[0]
        # Match Scottland's WG9 publisher on both current and older GLib.
        register = getattr(self.connection, 'register_object_with_closures2',
                           self.connection.register_object)
        self.events.append(dict(event='Registration', closures2=hasattr(
            self.connection, 'register_object_with_closures2')))
        self.registration = register('/org/scottland/widget/test', info,
            self.method, self.get, None)
        self.connection.signal_subscribe('org.scottland.Widgets', PROPERTIES,
            'PropertiesChanged', '/org/scottland/widget/test', None,
            Gio.DBusSignalFlags.NONE, self.changed)

    def get(self, *args):
        self.events.append(dict(event='Get', arguments=len(args), data=self.data))
        return GLib.Variant('s', self.data)

    def changed(self, *args):
        # Record callback arity without assuming an optional user_data argument.
        self.events.append(dict(event='PropertiesChanged', arguments=len(args),
                                parameters=args[5].unpack()))

    def method(self, connection, sender, path, interface, name, parameters, invocation):
        assert name == 'Open'
        self.opens += 1
        invocation.return_value(GLib.Variant('()', ()))

    def publish(self, value):
        self.data = value if isinstance(value, str) else json.dumps(value)
        self.events.append(dict(event='Publish', data=self.data))
        self.connection.emit_signal(None, '/org/scottland/widget/test', PROPERTIES,
            'PropertiesChanged', GLib.Variant('(sa{sv}as)',
                (INTERFACE, {'Data': GLib.Variant('s', self.data)}, [])))


def reader_probe(package, publisher, environment, output, label):
    """Separate real bus delivery from reader parsing, retaining both failure layers."""
    publisher.publish({})
    get_log = output / f'{label}-get.log'
    with get_log.open('w') as stream:
        probe = subprocess.Popen(['busctl', '--user', 'get-property', 'org.scottland.Widgets',
            '/org/scottland/widget/test', INTERFACE, 'Data'], stdout=stream, stderr=stream)
        try:
            until(lambda: probe.poll() is not None, 'independent WG9 Get')
            assert probe.returncode == 0 and '{}' in get_log.read_text(), get_log.read_text()
        finally:
            (output / f'{label}-bus.json').write_text(json.dumps(publisher.events, indent=2))
            if probe.poll() is None:
                probe.kill()
                probe.wait()
    stdout_path = output / f'{label}-reader.stdout'
    stderr_path = output / f'{label}-reader.stderr'
    with stdout_path.open('w') as stdout, stderr_path.open('w') as stderr:
        reader = subprocess.Popen(['python3', str(package / 'data.py')], cwd=package,
            env=environment, stdout=stdout, stderr=stderr)
        try:
            def readings():
                assert reader.poll() is None, stderr_path.read_text()
                return [json.loads(line) for line in stdout_path.read_text().splitlines()]
            until(lambda: {} in readings(), 'packaged reader initial Get')
            expected = {'status': 'no-location'}
            publisher.publish(expected)
            until(lambda: any(e['event'] == 'PropertiesChanged' and
                e['parameters'][1].get('Data') == json.dumps(expected)
                for e in publisher.events), 'independent WG9 PropertiesChanged')
            until(lambda: expected in readings(),
                f'unchanged packaged reader signal update; inspect {stderr_path.name}')
        finally:
            reader.terminate()
            reader.wait(timeout=5)
            (output / f'{label}-bus.json').write_text(json.dumps(publisher.events, indent=2))
            publisher.publish({})


def journey(package, kind, route, publisher, palette, output):
    shell = package / 'shell.qml'
    original = shell.read_text()
    publisher.publish({})
    palette.write_text('{}')
    log_path = output / f'{route}-{kind}.log'
    environment = dict(os.environ, SCOTTLAND_WIDGET_ID='test', SCOTTLAND_PALETTE=str(palette),
                       QT_QPA_PLATFORM='wayland')
    reader_probe(package, publisher, environment, output, f'{route}-{kind}')
    shell.write_text(original[:original.rfind('}')] + PROBE + '\n}\n')
    started = time.monotonic()
    with log_path.open('w') as log:
        manifest = tomllib.loads((package / 'widget.toml').read_text())
        command = [part.replace('%d', str(package)) for part in shlex.split(manifest['exec'])]
        process = subprocess.Popen(command, cwd=package, env=environment,
                                   stdout=log, stderr=subprocess.STDOUT)
        reader = None
        try:
            def snapshots():
                found = []
                for line in log_path.read_text().splitlines():
                    if 'WIDGET_SNAPSHOT ' in line:
                        found.append(json.loads(line.split('WIDGET_SNAPSHOT ', 1)[1]))
                assert process.poll() is None, log_path.read_text()
                return found

            def expect(texts, background=None):
                def ready():
                    rows = snapshots()
                    return rows[-1] if rows and all(t in rows[-1]['texts'] for t in texts) and (
                        background is None or rows[-1]['background'] == background) else None
                result = until(ready, f'{route}/{kind}: {texts}, {background}')
                assert result['width'] > 0 and result['height'] > 0, result
                return result

            unavailable = ['Weather unavailable'] if kind == 'weather' else ['CPU unavailable', 'Mem unavailable']
            first = expect(unavailable)
            startup = time.monotonic() - started
            reader = until(lambda: next((int(p) for p in Path(
                f'/proc/{process.pid}/task/{process.pid}/children').read_text().split()
                if b'data.py' in Path(f'/proc/{p}/cmdline').read_bytes()), None), 'data reader child')
            rss = Path(f'/proc/{process.pid}/status').read_text().split('VmRSS:')[1].splitlines()[0].strip()
            for invalid in ('{malformed', '[]', 'null', {'cpu': 101, 'memory': '50', 'status': 'current', 'temperature': 12}):
                publisher.publish(invalid)
                # Require a new snapshot after each signal, not a previous matching frame.
                count = len(snapshots())
                until(lambda: len(snapshots()) > count + 2, 'updated invalid-data frame')
                expect(unavailable)
            if kind == 'weather':
                publisher.publish({'status': 'no-location'})
                expect(['No location'])
                publisher.publish({'status': 'current', 'icon': 'weather-clear', 'temperature': '23°C'})
                normal = expect(['23°C'])
                publisher.publish({'status': 'stale', 'icon': 'weather-clear', 'temperature': '-12°C', 'updated': 'Earlier today'})
                before_palette = expect(['-12°C', 'Updated Earlier today'])
            else:
                publisher.publish({'cpu': 37, 'memory': 62})
                normal = expect(['CPU 37%', 'Mem 62%'])
                publisher.publish({'cpu': 0, 'memory': 100})
                before_palette = expect(['CPU 0%', 'Mem 100%'])
            palette.write_text(json.dumps({'background': '#123456', 'foreground': '#fedcba', 'text_scale': 2}))
            enlarged = expect(['-12°C', 'Updated Earlier today'] if kind == 'weather' else ['CPU 0%', 'Mem 100%'], '#123456')
            assert enlarged['foreground'] == '#fedcba', enlarged
            assert enlarged['height'] > before_palette['height'], (before_palette, enlarged)
            view = until(lambda: next((v for v in ipc('window-rules/list-views')
                if v.get('pid') == process.pid and v.get('mapped') and
                v.get('title', '').startswith('Scottland widget:')), None), 'native Wayland view')
            geometry = view['geometry']
            crop_x, crop_y = math.floor(geometry['x']), math.floor(geometry['y'])
            crop_width = math.ceil(geometry['x'] + geometry['width']) - crop_x
            crop_height = math.ceil(geometry['y'] + geometry['height']) - crop_y
            (output / f'{route}-{kind}-view.json').write_text(json.dumps(view))
            subprocess.run(['grim', '-g', f"{crop_x},{crop_y} {crop_width}x{crop_height}",
                str(output / f'{route}-{kind}.png')], check=True)
            before = publisher.opens
            ipc('stipc/move_cursor', x=round(geometry['x'] + geometry['width']/2),
                y=round(geometry['y'] + geometry['height']/2))
            ipc('stipc/feed_button', mode='full', combo='BTN_LEFT')
            until(lambda: publisher.opens > before, 'Open method from real pointer click')
            ipc('window-rules/close-view', id=view['id'])
            until(lambda: process.poll() is not None, 'last-window process exit')
            until(lambda: not Path(f'/proc/{reader}').exists(), 'data reader exit')
            result = dict(route=route, widget=kind, initial=first, normal=normal, edited=enlarged,
                          startup_seconds=startup, rss=rss, opens=publisher.opens-before,
                          reader_exited=True, exit_code=process.returncode)
            assert process.returncode == 0, result
            with (output / 'results.jsonl').open('a') as receipt:
                receipt.write(json.dumps(result) + '\n')
            print(json.dumps(result), flush=True)
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
            shell.write_text(original)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=ROOT, help='Exact checkout to exercise (allows paired revisions)')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    args.output = args.output.resolve()
    args.output.mkdir(parents=True, exist_ok=True)
    for tool in ('quickshell', 'grim', 'make', 'visudo', 'busctl'):
        assert shutil.which(tool), f'Missing required tool: {tool}'
    assert os.environ.get('WAYLAND_DISPLAY') and os.environ.get('WAYFIRE_SOCKET'), 'Requires isolated Wayfire with ipc, ipc-rules and stipc'
    publisher = Publisher()
    with tempfile.TemporaryDirectory(prefix='widget-journey-') as directory:
        scratch = Path(directory)
        source = scratch / 'source'
        shutil.copytree(args.root.resolve(), source, symlinks=True, ignore=shutil.ignore_patterns('.git'))
        installed = scratch / 'installed'
        subprocess.run(['make', 'install', f'DESTDIR={installed}'], cwd=source, check=True)
        packages = installed / 'usr/share/scottland/widgets'
        # Preserve links so copying cannot conceal package dependencies.
        archives = scratch / 'archives'
        archives.mkdir()
        for kind in ('weather', 'system-stats'):
            with tarfile.open(archives / f'{kind}.tar', 'w') as archive:
                archive.add(packages / f'gooarchy-{kind}', arcname='package', recursive=True)
        for route in ('source', 'installed', 'independent'):
            if route == 'independent':
                shutil.rmtree(source)
                shutil.rmtree(installed)
            for kind in ('weather', 'system-stats'):
                if route == 'independent':
                    # Only this package exists in its launch tree, with no peer sibling.
                    package = scratch / 'standalone' / kind / 'package'
                    package.parent.mkdir(parents=True)
                    with tarfile.open(archives / f'{kind}.tar') as archive:
                        archive.extractall(package.parent, filter='fully_trusted')
                    assert not any(p.is_symlink() for p in package.rglob('*')), 'Standalone package retains links'
                else:
                    package = source / 'scottland/widgets' / kind if route == 'source' else packages / f'gooarchy-{kind}'
                journey(package, kind, route, publisher, scratch / 'palette.json', args.output)
                if route == 'independent':
                    shutil.rmtree(package.parent)


if __name__ == '__main__':
    main()
