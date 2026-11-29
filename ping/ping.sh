#!/bin/sh
# Ping a host from the gateway machine.  The system's own ping does the
# work; this script only asks for the host and keeps the lines short.
if [ "$EG_COLOR" = 1 ]; then
    Y=$(printf '\033[1;33m'); C=$(printf '\033[1;36m'); N=$(printf '\033[0m')
else
    Y= C= N=
fi
echo "${Y}PING${N}"
echo
while :; do
    printf '%sPing which host?%s (Enter quits) ' "$C" "$N"
    read -r host || exit 0
    [ -z "$host" ] && exit 0
    # A name or an address, nothing else: no spaces, and no leading
    # dash, which ping would take as an option.
    case $host in
        -*|*[!A-Za-z0-9.:-]*)
            echo "Letters, digits, dots, colons and"
            echo "dashes only."
            continue ;;
    esac
    ping -c 4 "$host" 2>&1 | while IFS= read -r line; do
        case $line in
            PING*|'') ;;
            *" bytes from "*time=*)
                from=${line#* from }; from=${from%%: *}
                echo "Reply from $from: ${line##*time=}" ;;
            *transmitted*)
                set -- $line
                loss=
                for w; do case $w in *%) loss=$w ;; esac; done
                echo "Sent $1, received $4, $loss lost" ;;
            *min/avg/max*)
                set -- $(echo "${line#*= }" | tr / ' ')
                echo "Time min $1 avg $2 max $3 ms" ;;
            *"statistics ---"*) ;;
            *) echo "$line" ;;
        esac
    done
    echo
done
