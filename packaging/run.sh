#!/bin/sh
# Runs glscreen, and restarts it if it quits. Three quick failures in a row hand the panel back
# to GL's own screen, so a bug never leaves it dark: a run of 5 minutes counts as healthy.
# (After robavionix/gl-e5800-dashboard's run.sh.)
child=""
# python3-ubus (libubox's uloop) catches SIGTERM for itself, so a TERM alone may not end
# glscreen: a second later, KILL.
stop_child() {
    [ -n "$child" ] || return 0
    kill -TERM "$child" 2>/dev/null
    n=0
    while kill -0 "$child" 2>/dev/null && [ "$n" -lt 10 ]; do sleep 0.1; n=$((n + 1)); done
    kill -KILL "$child" 2>/dev/null
}
# One glscreen at a time: any left from before (a stop that didn't end it) goes first.
strays() {
    for p in $(pgrep -f "python3 -m glscreen"); do
        [ "$p" != "$child" ] && kill -KILL "$p" 2>/dev/null
    done
    return 0
}
trap 'stop_child; exit 0' TERM INT
fails=0
while true; do
    started=$(date +%s)
    strays
    PYTHONPATH=/usr/share/gl-link-screen python3 -m glscreen &
    child=$!
    wait "$child"
    rc=$?
    [ "$rc" -eq 0 ] && exit 0
    [ $(( $(date +%s) - started )) -ge 300 ] && fails=0
    fails=$((fails + 1))
    logger -t gl-link-screen "glscreen quit (rc=$rc, failure $fails)"
    if [ "$fails" -ge 3 ]; then
        logger -t gl-link-screen "failed 3 times: GL's screen is back"
        /usr/share/gl-link-screen/toggle.sh off &
        exit 1
    fi
    sleep 2
done
