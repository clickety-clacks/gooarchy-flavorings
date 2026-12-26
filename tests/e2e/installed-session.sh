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
enabled=true
if [ "$1" = apply-disabled ]; then
    enabled=false
fi
printf '[solar]\nenabled = %s\n' "$enabled" > "$solar"

case "$1" in
    refresh-failure-manual|refresh-failure-session)
        current="$XDG_CONFIG_HOME/gooarchy/current-theme"
        mkdir -p "$current"
        echo 'keep' > "$current/user-file"
        status=0
        if [ "$1" = refresh-failure-manual ]; then
            gooarchy-flavorings-apply 2>"$XDG_RUNTIME_DIR/errors" || status=$?
            expect "$status" 1
        else
            "$autostart" 2>"$XDG_RUNTIME_DIR/errors" || status=$?
            expect "$status" 0
        fi
        grep -Fq 'unexpected current-theme entry: user-file' "$XDG_RUNTIME_DIR/errors"
        expect "$(cat "$current/user-file")" keep
        expect "$(gsettings get org.gnome.desktop.interface color-scheme)" "'prefer-light'"
        gooarchy-flavorings-apply --list | grep -Fx 'ghostty: not yet'
        rm "$current/user-file"
        "$autostart"
        test -s "$XDG_CONFIG_HOME/ghostty/config"
        echo "PASS installed defaults and recovery after $1"
        exit 0
        ;;
    apply-enabled|apply-disabled)
        gooarchy-flavorings-apply > "$XDG_RUNTIME_DIR/apply-message"
        expect "$(gsettings get org.gnome.desktop.interface color-scheme)" "'prefer-light'"
        notice=false
        if grep -Fq 'next scheduled sunrise or sunset' "$XDG_RUNTIME_DIR/apply-message"; then
            notice=true
        fi
        expect "$notice" "$enabled"
        echo "PASS installed apply notice with Sunlight enabled=$enabled"
        exit 0
        ;;
esac

if [ "$1" = omarchy ]; then
    gsettings set org.gnome.desktop.interface color-scheme prefer-dark
    mkdir -p "$XDG_CONFIG_HOME/ghostty"
    printf 'theme = Dracula\n' > "$XDG_CONFIG_HOME/ghostty/config"
    cp "$XDG_CONFIG_HOME/ghostty/config" "$XDG_RUNTIME_DIR/original-ghostty"
    "$autostart"
    gooarchy-flavorings-apply --list | grep -Fx "color-scheme: Omarchy's own"
    test ! -e "$XDG_CONFIG_HOME/gooarchy/current-theme"
    stored_mode=$(dconf read /org/gnome/desktop/interface/color-scheme)
    expect "$stored_mode" "'prefer-dark'"
    cmp "$XDG_RUNTIME_DIR/original-ghostty" "$XDG_CONFIG_HOME/ghostty/config"
    echo 'PASS installed session preserves Omarchy appearance'
else
    "$autostart"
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

# A repeated manual pick still reports the schedule and respects session ownership.
for pick in light light; do
    gooarchy-theme "$pick" 2>"$XDG_RUNTIME_DIR/pick-message"
    expect "$(gsettings get org.gnome.desktop.interface color-scheme)" "'prefer-light'"
    if [ "$1" = omarchy ]; then
        grep -Fq 'next scheduled sunrise or sunset' "$XDG_RUNTIME_DIR/pick-message"
        cmp "$XDG_RUNTIME_DIR/original-ghostty" "$XDG_CONFIG_HOME/ghostty/config"
        test ! -e "$XDG_CONFIG_HOME/gooarchy/current-theme"
    elif grep -Fq 'next scheduled sunrise or sunset' "$XDG_RUNTIME_DIR/pick-message"; then
        echo 'Unexpected Sunlight notice on repeated pick' >&2
        exit 1
    fi
done
if [ "$1" = gooarchy ]; then
    /usr/bin/python3 "$(dirname "$0")/installed-integrations.py"
fi
