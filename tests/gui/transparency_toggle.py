"""Graphical journey step: the shipped Super+Backspace binding toggles the focused window's transparency.

A desktop journey that has installed this package calls run(machine, out) after its other
Flavorings steps. `machine` is the journey's virtual machine: run(script) runs a guest command,
wait(what, condition, seconds) polls a guest condition, keys("meta_l+backspace") sends real key
input through QEMU, and shot(name) saves a screenshot. The step opens an ordinary (not fullscreen)
terminal, focuses it, then presses the real key combination twice. Each time it reads the
compositor's state for that window (rendered opacity and transparency override) and takes a
screenshot. It returns the observations and raises if the binding did not toggle the window and
then restore it.
"""
import json
import shlex
import time

CTL = "scottland-exec -- scottland-ctl "
APP_ID = "flavorings.transparency"
BINDING = "command/binding_window_transparency"
SETTLE = 0.25  # seconds the opacity must hold still; the frame animation lasts 180 ms


def ctl_json(machine, args):
    return json.loads(machine.run(CTL + args))


def window(machine, window_id):
    return next((view for view in ctl_json(machine, "windows --json") if view.get("id") == window_id), None)


def state(machine, window_id):
    """Rendered opacity, override and focus for the window, once its opacity has stopped moving."""
    deadline = time.monotonic() + 10
    last, since = None, None
    while time.monotonic() < deadline:
        view = window(machine, window_id)
        if view is None:
            raise RuntimeError(f"window {window_id} disappeared")
        opacity = view["opacity"]
        now = time.monotonic()
        if opacity != last:
            last, since = opacity, now
        elif now - since >= SETTLE:
            status = ctl_json(machine, f"transparency status {window_id}")
            focused = ctl_json(machine, "transparency status")["window"]
            return {"window": window_id, "opacity": opacity, "override": status["override"],
                    "focused": focused == window_id, "rect": view.get("rect"), "zone": view.get("zone")}
        time.sleep(0.05)
    raise RuntimeError(f"window {window_id} opacity kept changing (last {last})")


def live_binding(machine):
    return machine.run(CTL + "option " + BINDING, check=False)


def run(machine, out, restart_session=None):
    observations = {}
    try:
        check(machine, observations, restart_session)
        observations["status"] = "pass"
        return observations
    except Exception as err:
        observations.update(status="fail", error=str(err))
        raise
    finally:
        # Written on failure too, with whatever was observed before it.
        (out / "Flavorings-transparency.json").write_text(json.dumps(observations, indent=2) + "\n")


def check(machine, observations, restart_session):
    # The binding comes from the package's Scottland config hook. A session that started before
    # the package was installed picks it up when its config watcher rebuilds; otherwise the next
    # login does. Record which one supplied it.
    observations["binding_after_install"] = live_binding(machine)
    if "KEY_BACKSPACE" not in observations["binding_after_install"]:
        try:
            machine.wait("live transparency binding", CTL + "option " + BINDING + " | grep -q KEY_BACKSPACE", 30)
            observations["binding_source"] = "running session config rebuild"
        except RuntimeError:
            if restart_session is None:
                raise
            observations["session_restart"] = restart_session(machine)
            observations["binding_source"] = "new login"
    else:
        observations["binding_source"] = "running session"
    observations["binding"] = live_binding(machine)
    if "KEY_BACKSPACE" not in observations["binding"]:
        raise RuntimeError("the compositor has no live Super+Backspace transparency binding: "
                           + observations["binding"][:200])

    machine.run(shlex.join(["systemd-run", "--user", "--collect", "--unit=flavorings-transparency",
                            "/usr/bin/scottland-exec", "--", "foot", "--app-id=" + APP_ID,
                            "--title=Flavorings transparency", "sleep", "900"]), session=True)
    machine.wait("transparency test window", CTL + "windows --json | grep -qF " + shlex.quote(APP_ID), 40)
    window_id = next(view["id"] for view in ctl_json(machine, "windows --json") if view.get("app_id") == APP_ID)
    machine.run(CTL + "focus-app " + shlex.quote("^" + APP_ID.replace(".", r"\.") + "$"))
    machine.wait("transparency test window focused", CTL + "transparency status | python3 -c "
                 + shlex.quote(f"import json, sys; sys.exit(json.load(sys.stdin)['window'] != {window_id})"), 20)

    start = observations["start"] = state(machine, window_id)
    machine.shot("Flavorings-transparency-start")
    machine.keys("meta_l+backspace")
    deadline = time.monotonic() + 10
    while ctl_json(machine, f"transparency status {window_id}")["override"] == start["override"]:
        if time.monotonic() > deadline:
            break
        time.sleep(0.1)
    toggled = observations["toggled"] = state(machine, window_id)
    machine.shot("Flavorings-transparency-toggled")
    machine.keys("meta_l+backspace")
    deadline = time.monotonic() + 10
    while ctl_json(machine, f"transparency status {window_id}")["override"] != start["override"]:
        if time.monotonic() > deadline:
            break
        time.sleep(0.1)
    restored = observations["restored"] = state(machine, window_id)
    machine.shot("Flavorings-transparency-restored")
    machine.run("systemctl --user stop flavorings-transparency", session=True, check=False)

    problems = []
    if not start["focused"]:
        problems.append("the test window was not focused before the first press")
    if toggled["override"] == start["override"]:
        problems.append(f"the first press left the override at {start['override']}")
    if toggled["opacity"] == start["opacity"]:
        problems.append(f"the first press left the opacity at {toggled['opacity']} (start {start['opacity']})")
    if restored["override"] != start["override"]:
        problems.append(f"the second press left the override at {restored['override']}, not {start['override']}")
    # Settled values are the compositor's exact target, so restoration must match exactly.
    if restored["opacity"] != start["opacity"]:
        problems.append(f"the second press left the opacity at {restored['opacity']}, not {start['opacity']}")
    if problems:
        raise RuntimeError("; ".join(problems))
