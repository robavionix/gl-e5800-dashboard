#!/bin/sh
# Which screen UI is on the panel: GL-Link's (on) or GL's (off). The choice lasts across
# restarts: the two services' enable flags are kept opposite.
#
#   toggle.sh on|off|status
wait_gone() {
    # GL's screen ignores SIGTERM: don't sit out procd's 5 s grace, kill what's left.
    n=0
    while pgrep -f "$1" >/dev/null 2>&1 && [ "$n" -lt 6 ]; do sleep 0.2; n=$((n + 1)); done
    pids=$(pgrep -f "$1" 2>/dev/null)
    [ -n "$pids" ] && kill -9 $pids 2>/dev/null
    return 0
}
case "$1" in
on)
    /etc/init.d/gl_screen stop
    wait_gone /usr/bin/gl_screen
    /etc/init.d/gl_screen disable
    /etc/init.d/gl-link-screen enable
    /etc/init.d/gl-link-screen start
    ;;
off)
    /etc/init.d/gl-link-screen stop 2>/dev/null
    wait_gone "python3 -m glscreen"
    /etc/init.d/gl-link-screen disable 2>/dev/null
    /etc/init.d/gl_screen enable
    /etc/init.d/gl_screen start
    ;;
status)
    if [ -n "$(ls /etc/rc.d/S*gl-link-screen 2>/dev/null)" ]; then echo gl-link; else echo gl; fi
    ;;
*)
    echo "usage: $0 on|off|status" >&2; exit 2 ;;
esac
