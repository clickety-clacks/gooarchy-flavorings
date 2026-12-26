#!/bin/sh
set -eu

expect() {
    if [ "$1" != "$2" ]; then
        printf 'Expected <%s>, got <%s>\n' "$2" "$1" >&2
        exit 1
    fi
}

autostart=/usr/lib/scottland/autostart.d/45-gooarchy-flavorings
solar="$XDG_CONFIG_HOME/scottland/solar.ini"
mkdir -p "$(dirname "$solar")"
printf '[solar]\nenabled = true\n' > "$solar"

"$autostart"
if [ -d /usr/share/omarchy ]; then
    gooarchy-flavorings-apply --list | grep -Fx "color-scheme: Omarchy's own"
    test ! -e "$XDG_CONFIG_HOME/gooarchy/current-theme"
    stored_mode=$(dconf read /org/gnome/desktop/interface/color-scheme)
    expect "$stored_mode" ""
    echo 'PASS installed session preserves Omarchy appearance'
else
    expect "$(gsettings get org.gnome.desktop.interface color-scheme)" "'prefer-light'"
    for mode in light dark; do
        test -s "$XDG_CONFIG_HOME/gooarchy/current-theme/$mode/ghostty"
    done
    expect "$(gooarchy-theme)" 'light (Sunlight schedule: on)'
    gooarchy-theme dark 2>"$XDG_RUNTIME_DIR/theme-message"
    grep -Fq 'next scheduled sunrise or sunset' "$XDG_RUNTIME_DIR/theme-message"
    "$autostart"
    expect "$(gsettings get org.gnome.desktop.interface color-scheme)" "'prefer-dark'"
    expect "$(gooarchy-theme)" 'dark (Sunlight schedule: on)'
    printf '[solar]\nenabled = false\n' > "$solar"
    gooarchy-theme toggle 2>"$XDG_RUNTIME_DIR/theme-message"
    if grep -Fq 'next scheduled sunrise or sunset' "$XDG_RUNTIME_DIR/theme-message"; then
        echo 'Unexpected schedule notice after disabling Sunlight' >&2
        exit 1
    fi
    expect "$(gsettings get org.gnome.desktop.interface color-scheme)" "'prefer-light'"
    expect "$(gooarchy-theme)" 'light (Sunlight schedule: off)'
    echo 'PASS installed defaults, manual theme across session startup and Sunlight settings'
fi
