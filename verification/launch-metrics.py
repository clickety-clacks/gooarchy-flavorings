"""Time real WG7 package launches under headless Wayfire, in the hosted comparison only."""
import contextlib
import json
import os
from pathlib import Path
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import time
import tomllib

def publish(runtime):
    from gi.repository import Gio, GLib
    interface = 'org.scottland.Widget'
    bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    info = Gio.DBusNodeInfo.new_for_xml(f'<node><interface name="{interface}"><property name="Data" type="s" access="read"/></interface></node>')
    for name, data in [('weather', {'status':'current', 'temperature':'17°', 'icon':'weather-clear'}),
                       ('stats', {'cpu':23, 'memory':56})]:
        def get(connection, sender, path, iface, prop, payload=json.dumps(data)):
            (runtime / (path.rsplit('/', 1)[-1] + '.read')).touch()
            return GLib.Variant('s', payload)
        bus.register_object(f'/org/scottland/widget/{name}', info.interfaces[0], None, get, None)
    Gio.bus_own_name_on_connection(bus, 'org.scottland.Widgets', Gio.BusNameOwnerFlags.NONE,
                                   lambda *_: (runtime/'bus-ready').touch(), None)
    GLib.MainLoop().run()

def wait_for(get, proc, label):
    deadline = time.monotonic() + 12
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            raise RuntimeError(f'{label}: process exited {proc.returncode}')
        value = get()
        if value:
            return value
        time.sleep(0.005)
    raise TimeoutError(label)

@contextlib.contextmanager
def owned(cmd, env, log, cwd=None):
    with open(log, 'ab') as output:
        p = subprocess.Popen(cmd, env=env, cwd=cwd, stdout=output, stderr=output, start_new_session=True)
        try:
            yield p
        finally:
            if p.poll() is None:
                os.killpg(p.pid, signal.SIGTERM)
                try:
                    p.wait(5)
                except subprocess.TimeoutExpired:
                    os.killpg(p.pid, signal.SIGKILL)
                    p.wait()

def ipc(endpoint, method, data=None):
    body = json.dumps({'method':method, 'data':data or {}}).encode()
    with socket.socket(socket.AF_UNIX) as s:
        s.settimeout(3)
        s.connect(str(endpoint))
        s.sendall(struct.pack('<I',len(body)) + body)
        with s.makefile('rb') as stream:
            size, = struct.unpack('<I',stream.read(4))
            reply = json.loads(stream.read(size))
    return reply

def rss(pid):
    return int(next(x for x in Path(f'/proc/{pid}/status').read_text().splitlines() if x.startswith('VmRSS:')).split()[1])

def measure(package, name, rev, turn, env, endpoint, runtime, out):
    app_id = 'stats' if name == 'system-stats' else 'weather'
    title = 'Scottland widget: ' + ('System Stats' if app_id == 'stats' else 'Weather')
    read = runtime / (app_id + '.read')
    read.unlink(missing_ok=True)
    launch_env = dict(env, SCOTTLAND_WIDGET_ID=app_id)
    manifest = tomllib.loads((package/'widget.toml').read_text())
    cmd = [part.replace('%d',str(package)) for part in manifest['exec'].split()]
    def mapped():
        return next((v for v in ipc(endpoint,'window-rules/list-views') if v.get('title')==title and v.get('mapped',True)), None)
    start = time.monotonic_ns()
    with owned(cmd, launch_env, out/f'{rev}-{name}.log', cwd=package) as client:
        view = wait_for(mapped, client, title)
        elapsed = (time.monotonic_ns()-start)/1e6
        wait_for(read.is_file, client, 'WG9 Data read')
        time.sleep(0.20)
        pid = int(view['pid'])
        children = {int(c) for task in Path(f'/proc/{pid}/task').iterdir()
                    for c in (task/'children').read_text().split()}
        readers = [p for p in children if str(package/'data.py').encode() in Path(f'/proc/{p}/cmdline').read_bytes().split(b'\0')]
        assert len(readers)==1, (pid, children, readers)
        row = dict(round=turn,widget=name,revision=rev,launch_to_map_ms=elapsed,
                   shell_rss_kib=rss(pid),reader_rss_kib=rss(readers[0]),geometry=view['geometry'])
        ipc(endpoint,'window-rules/close-view',{'id':view['id']})
        assert client.wait(8)==0, 'Quickshell final-window exit'
        for child in readers:
            for _ in range(200):
                if not Path(f'/proc/{child}').exists():
                    break
                time.sleep(.01)
            else:
                raise AssertionError(f'reader survived window: {child}')
        return row

def run(base, candidate, out):
    with tempfile.TemporaryDirectory(prefix='widget-timing-') as temp:
        work = Path(temp)
        runtime = work/'runtime'
        runtime.mkdir(mode=0o700)
        (work/'home').mkdir()
        palette = work/'palette.json'
        palette.write_text('{"text_scale":1,"background":"#2e3440","foreground":"#d8dee9"}')
        env = dict(os.environ, HOME=str(work/'home'),XDG_RUNTIME_DIR=str(runtime),
                   WLR_BACKENDS='headless', WLR_HEADLESS_OUTPUTS='1', WLR_RENDERER='pixman', WLR_LIBINPUT_NO_DEVICES='1',
                   QT_QPA_PLATFORM='wayland',QT_QUICK_BACKEND='software',SCOTTLAND_PALETTE=str(palette))
        config = work/'wayfire.ini'
        config.write_text('[core]\nplugins = ipc ipc-rules\nxwayland = false\n')
        with owned(['wayfire','-c',str(config)],env,out/'timing-wayfire.log') as wf, owned(
                [sys.executable,__file__,'--publish',str(runtime)],env,out/'timing-bus.log') as server:
            wait_for((runtime/'bus-ready').is_file, server, 'service acquisition')
            endpoint = wait_for(lambda:next(runtime.glob('wayfire-*.socket'),None),wf,'Wayfire IPC')
            env['WAYLAND_DISPLAY'] = wait_for(lambda:next((f.name for f in runtime.glob('wayland-*') if f.is_socket()),None),wf,'Wayland display')
            with (out/'timing.jsonl').open('w') as f:
                for turn in range(12):
                    legs = [('baseline',base),('candidate',candidate)]
                    for name in ('weather','system-stats'):
                        for rev,root in (reversed(legs) if turn%2 else legs):
                            row = measure(root / ('gooarchy-'+name),name,rev,turn,env,endpoint,runtime,out)
                            print(json.dumps(row),file=f,flush=True)

if __name__=='__main__':
    if sys.argv[1]=='--publish':
        publish(Path(sys.argv[2]))
    else:
        run(*(Path(arg).resolve() for arg in sys.argv[1:]))
