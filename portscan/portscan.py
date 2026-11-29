#!/usr/bin/env python3
# Port Scanner for the Ethernet Gateway: try a TCP connection to each port
# and list the ones that answer.  Standard library only.
#
# A caller could otherwise scan anyone's machine from the gateway's
# address, so only private addresses are allowed unless settings.conf in
# this folder says  allow_public = yes.
import concurrent.futures
import ipaddress
import os
import socket
import sys

# Ports tried when the caller just presses Enter, with names for the ones
# the system's services list may not know.
COMMON = {
    21: "ftp", 22: "ssh", 23: "telnet", 25: "smtp", 53: "dns",
    80: "http", 110: "pop3", 139: "netbios", 143: "imap", 443: "https",
    445: "smb", 548: "afp", 631: "ipp", 1883: "mqtt", 2323: "telnet-alt",
    3306: "mysql", 3389: "rdp", 5000: "upnp", 5432: "postgres",
    5900: "vnc", 6400: "bbs", 8000: "http-alt", 8080: "http-alt",
    8443: "https-alt", 9100: "printer",
}
MAX_PORTS = 4096
# What counts as "this network": the private ranges themselves, listed
# rather than taken from ipaddress's is_private, which also passes some
# addresses that route on the internet (6to4, Teredo, parts of 192.0.0.0/22).
PRIVATE = [ipaddress.ip_network(n) for n in (
    "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.0/8",
    "169.254.0.0/16", "::1/128", "fe80::/10", "fc00::/7")]
WORKERS = 100


def read_settings():
    s = {"allow_public": "no", "timeout_ms": "500"}
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "settings.conf")) as f:
            for line in f:
                line = line.split("#", 1)[0].strip()
                if "=" in line:
                    k, v = (x.strip().lower() for x in line.split("=", 1))
                    if k in s:
                        s[k] = v
    except OSError:
        pass
    timeout = int(s["timeout_ms"]) if s["timeout_ms"].isdigit() else 500
    return s["allow_public"] in ("yes", "true", "1"), max(50, min(timeout, 5000)) / 1000.0


ALLOW_PUBLIC, TIMEOUT = read_settings()
COLOR = os.environ.get("EG_COLOR") == "1"
YELLOW, CYAN, GREEN, OFF = ("\033[1;33m", "\033[1;36m", "\033[1;32m", "\033[0m") if COLOR else ("",) * 4


def say(text=""):
    print(text, flush=True)


def ask(prompt):
    sys.stdout.write(CYAN + prompt + OFF)
    sys.stdout.flush()
    line = sys.stdin.readline()
    if not line:
        raise EOFError
    return line.strip()


def allowed(ip):
    a = ipaddress.ip_address(ip.split("%")[0])
    if a.version == 6 and a.ipv4_mapped:      # ::ffff:8.8.8.8 is 8.8.8.8
        a = a.ipv4_mapped
    return ALLOW_PUBLIC or any(a in n for n in PRIVATE if n.version == a.version)


def resolve(host):
    """The host's first address, or None."""
    try:
        return socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)[0][4][0]
    except (OSError, UnicodeError):
        return None


def parse_ports(text):
    """'' -> the common list; '1-1024', '22,80,443' or a mix -> those."""
    if not text:
        return sorted(COMMON)
    ports = set()
    for part in text.replace(" ", "").split(","):
        lo, _, hi = part.partition("-")
        if not (lo.isascii() and lo.isdigit()) or (hi and not (hi.isascii() and hi.isdigit())):
            return None
        lo, hi = int(lo), int(hi or lo)
        if not (1 <= lo <= hi <= 65535):
            return None
        ports.update(range(lo, hi + 1))
        if len(ports) > MAX_PORTS:
            return None
    return sorted(ports)


def is_open(ip, port):
    family = socket.AF_INET6 if ":" in ip else socket.AF_INET
    with socket.socket(family, socket.SOCK_STREAM) as s:
        s.settimeout(TIMEOUT)
        return s.connect_ex((ip, port)) == 0


def name_of(port):
    if port in COMMON:
        return COMMON[port]
    try:
        return socket.getservbyport(port, "tcp")
    except OSError:
        return ""


def scan(ip, ports):
    found = []
    with concurrent.futures.ThreadPoolExecutor(WORKERS) as pool:
        for port, up in zip(ports, pool.map(lambda p: is_open(ip, p), ports)):
            if up:
                found.append(port)
    return found


def main():
    # A caller's byte that is not UTF-8 (a C64's shifted space is A0h)
    # must not end the program with a traceback.
    sys.stdin.reconfigure(errors="replace")
    sys.stdout.reconfigure(errors="replace")
    say(YELLOW + "PORT SCANNER" + OFF)
    say()
    say("Give a host, then ports: a list like")
    say("22,80,443, a range like 1-1024, or")
    say("Enter for the common ones.")
    if not ALLOW_PUBLIC:
        say("Hosts on this network only.")
    say()
    while True:
        host = ask("Scan which host? (Enter quits) ")
        if not host:
            return
        ip = resolve(host)
        if ip is None:
            say("No such host.")
            continue
        if not allowed(ip):
            say(ip + " is not on this network.")
            continue
        text = ask("Ports? (Enter = common ones) ")
        ports = parse_ports(text)
        if ports is None:
            say("Ports 1-65535, like 22,80 or 1-1024")
            say("(at most %d at a time)." % MAX_PORTS)
            continue
        say("Trying %d port%s on %s..." % (len(ports), "" if len(ports) == 1 else "s", ip))
        found = scan(ip, ports)
        if not found:
            say("No open ports found.")
        for port in found:
            say(GREEN + "%5d" % port + OFF + "  " + name_of(port))
        say()


if __name__ == "__main__":
    try:
        main()
    except (EOFError, KeyboardInterrupt, BrokenPipeError):
        # the caller has gone: leave quietly (nothing is listening for a
        # traceback, and the gateway's log has no use for one)
        try:
            sys.stdout = open(os.devnull, "w")
        except OSError:
            pass
