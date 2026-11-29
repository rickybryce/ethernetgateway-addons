#!/bin/sh
# Trace the route to a host from the gateway machine.  Debian-family
# systems often have tracepath rather than traceroute, so either will do.
if [ "$EG_COLOR" = 1 ]; then
    Y=$(printf '\033[1;33m'); C=$(printf '\033[1;36m'); N=$(printf '\033[0m')
else
    Y= C= N=
fi
echo "${Y}TRACEROUTE${N}"
echo
if command -v traceroute >/dev/null 2>&1; then
    tool=traceroute
elif command -v tracepath >/dev/null 2>&1; then
    tool=tracepath
else
    echo "Neither traceroute nor tracepath is"
    echo "installed on this gateway."
    exit 0
fi
while :; do
    printf '%sTrace to which host?%s (Enter quits) ' "$C" "$N"
    read -r host || exit 0
    [ -z "$host" ] && exit 0
    # A name or an address, nothing else: no spaces, and no leading
    # dash, which the tool would take as an option.
    case $host in
        -*|*[!A-Za-z0-9.:-]*)
            echo "Letters, digits, dots, colons and"
            echo "dashes only."
            continue ;;
    esac
    echo "Up to 20 hops; * is a router that"
    echo "did not answer."
    # -n: addresses only (no name lookups, shorter lines); one probe per
    # hop, two seconds each, so a silent router costs little time.
    if [ $tool = traceroute ]; then
        # GNU inetutils' traceroute has no -n (it does not look names
        # up unless asked); the usual Linux and BSD ones need it.
        if traceroute --version 2>&1 | grep -qi inetutils; then
            set -- traceroute -q 1 -w 2 -m 20 "$host"
        else
            set -- traceroute -n -q 1 -w 2 -m 20 "$host"
        fi
    else
        set -- tracepath -n -m 20 "$host"
    fi
    # tracepath holds its output until it ends when writing to a pipe;
    # stdbuf makes it hand over each hop as it is found.
    command -v stdbuf >/dev/null 2>&1 && set -- stdbuf -oL "$@"
    last=
    "$@" 2>&1 | while IFS= read -r line; do
        # Squeeze the runs of spaces both tools pad with, so a hop fits
        # 40 columns: "3  10.0.0.1  12.4 ms".
        set -f
        set -- $line
        set +f
        case $1 in
            traceroute|'') ;;
            [0-9]*) h=${1%:}; h=${h%\?}; shift
                    case $1 in pmtu|\[LOCALHOST\]) continue ;; esac
                    # tracepath can report a hop twice (once per probe size)
                    [ "$h" = "$last" ] && continue
                    last=$h
                    printf '%2s  %s\n' "$h" "$*" ;;
            *) echo "$*" ;;
        esac
    done
    echo
done
