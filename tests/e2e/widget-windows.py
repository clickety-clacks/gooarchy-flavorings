#!/usr/bin/env python3
"""Real Quickshell journey; run under dbus-run-session in a disposable X11 guest."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time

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


class Publisher:
    def __init__(self):
        self.data = '{}'
        self.opens = 0
        self.connection = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        reply = self.connection.call_sync('org.freedesktop.DBus', '/org/freedesktop/DBus',
            'org.freedesktop.DBus', 'RequestName', GLib.Variant('(su)', ('org.scottland.Widgets', 4)),
            None, Gio.DBusCallFlags.NONE, 3000, None)
        assert reply.unpack()[0] == 1, 'Use a fresh private session bus'
        info = Gio.DBusNodeInfo.new_for_xml(XML).interfaces[0]
        self.registration = self.connection.register_object('/org/scottland/widget/test', info,
            self.method, lambda *_: GLib.Variant('s', self.data), None)

    def method(self, connection, sender, path, interface, name, parameters, invocation):
        assert name == 'Open'
        self.opens += 1
        invocation.return_value(GLib.Variant('()', ()))

    def publish(self, value):
        self.data = value if isinstance(value, str) else json.dumps(value)
        self.connection.emit_signal(None, '/org/scottland/widget/test', PROPERTIES,
            'PropertiesChanged', GLib.Variant('(sa{sv}as)',
                (INTERFACE, {'Data': GLib.Variant('s', self.data)}, [])))


def journey(package, kind, route, publisher, palette, output):
    shell = package / 'shell.qml'
    original = shell.read_text()
    shell.write_text(original[:original.rfind('}')] + PROBE + '\n}\n')
    publisher.publish({})
    palette.write_text('{}')
    log_path = output / f'{route}-{kind}.log'
    environment = dict(os.environ, SCOTTLAND_WIDGET_ID='test', SCOTTLAND_PALETTE=str(palette),
                       QT_QPA_PLATFORM='xcb')
    started = time.monotonic()
    with log_path.open('w') as log:
        process = subprocess.Popen(['quickshell', '-p', str(shell)], env=environment,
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
                expect(['-12°C', 'Updated Earlier today'])
            else:
                publisher.publish({'cpu': 37, 'memory': 62})
                normal = expect(['CPU 37%', 'Mem 62%'])
                publisher.publish({'cpu': 0, 'memory': 100})
                expect(['CPU 0%', 'Mem 100%'])
            palette.write_text(json.dumps({'background': '#123456', 'foreground': '#fedcba', 'text_scale': 2}))
            enlarged = expect(['-12°C', 'Updated Earlier today'] if kind == 'weather' else ['CPU 0%', 'Mem 100%'], '#123456')
            assert enlarged['foreground'] == '#fedcba', enlarged
            assert enlarged['height'] > normal['height'], (normal, enlarged)
            windows = until(lambda: subprocess.run(['xdotool', 'search', '--pid', str(process.pid), '--name',
                'Scottland widget:'], capture_output=True, text=True).stdout.split(), 'native window')
            window = windows[-1]
            subprocess.run(['xwd', '-silent', '-id', window, '-out',
                str(output / f'{route}-{kind}.xwd')], check=True)
            before = publisher.opens
            subprocess.run(['xdotool', 'mousemove', '--window', window, '20', '20', 'click', '1'], check=True)
            until(lambda: publisher.opens > before, 'Open method from real pointer click')
            subprocess.run(['wmctrl', '-ic', hex(int(window))], check=True)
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
    for tool in ('quickshell', 'xdotool', 'wmctrl', 'make', 'visudo', 'xwd'):
        assert shutil.which(tool), f'Missing required tool: {tool}'
    assert os.environ.get('DISPLAY'), 'Requires an isolated X11 display with a window manager'
    publisher = Publisher()
    with tempfile.TemporaryDirectory(prefix='widget-journey-') as directory:
        scratch = Path(directory)
        source = scratch / 'source'
        shutil.copytree(args.root.resolve(), source, symlinks=True, ignore=shutil.ignore_patterns('.git'))
        installed = scratch / 'installed'
        subprocess.run(['make', 'install', f'DESTDIR={installed}'], cwd=source, check=True)
        packages = installed / 'usr/share/scottland/widgets'
        independent = scratch / 'copies'
        shutil.copytree(packages, independent)
        # Separate copies must not need the installation or source to resolve resources.
        for route in ('source', 'installed', 'independent'):
            if route == 'independent':
                shutil.rmtree(source)
                shutil.rmtree(installed)
                assert not any(p.is_symlink() for p in independent.rglob('*'))
            for kind in ('weather', 'system-stats'):
                package = source / 'scottland/widgets' / kind if route == 'source' else (
                    packages if route == 'installed' else independent) / f'gooarchy-{kind}'
                journey(package, kind, route, publisher, scratch / 'palette.json', args.output)


if __name__ == '__main__':
    main()
