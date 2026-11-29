#!/usr/bin/env python3
# Network Sweep for the Ethernet Gateway: find the hosts that answer on a
# network, look up their names, and list the common TCP ports they have
# open.  Standard library only, plus the system's own ping (an ICMP echo
# needs no special rights that way).
#
# A host counts as up if it answers a ping, accepts a connection on one of
# the ports, or (on Linux) appears in the gateway's ARP table afterwards -
# many phones and PCs ignore pings but must still answer ARP.
#
# Only private networks may be swept unless settings.conf in this folder
# says  allow_public = yes.
import concurrent.futures
import ipaddress
import os
import socket
import subprocess
import sys

PORTS = {
    21: "ftp", 22: "ssh", 23: "telnet", 25: "smtp", 53: "dns",
    80: "http", 139: "netbios", 443: "https", 445: "smb", 548: "afp",
    631: "ipp", 1883: "mqtt", 2323: "telnet-alt", 3389: "rdp",
    5900: "vnc", 6400: "bbs", 8080: "http-alt", 9100: "printer",
}
MAX_HOSTS = 1024
# What counts as "this network": the private ranges themselves, listed
# rather than taken from ipaddress's is_private, which also passes some
# addresses that route on the internet (6to4, Teredo, parts of 192.0.0.0/22).
PRIVATE = [ipaddress.ip_network(n) for n in (
    "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.0/8",
    "169.254.0.0/16", "::1/128", "fe80::/10", "fc00::/7")]


def read_settings():
    s = {"allow_public": "no", "timeout_ms": "300"}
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
    timeout = int(s["timeout_ms"]) if s["timeout_ms"].isdigit() else 300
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


def local_network():
    """The gateway's own /24, found by asking which address it would use
    to reach the outside (a UDP 'connect' sends nothing)."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", 9))
            ip = s.getsockname()[0]
        return ipaddress.ip_network(ip + "/24", strict=False)
    except OSError:
        return None


def allowed(net):
    """The WHOLE network must lie inside a private range: checking only its
    first address let 192.0.0.0/22 reach public hosts."""
    return ALLOW_PUBLIC or any(net.subnet_of(n) for n in PRIVATE if n.version == net.version)


def pings(ip):
    if sys.platform.startswith("win"):
        cmd = ["ping", "-n", "1", "-w", "1000", ip]
    elif sys.platform == "darwin":
        cmd = ["ping", "-c", "1", "-t", "1", ip]
    else:
        cmd = ["ping", "-c", "1", "-W", "1", ip]
    try:
        r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                           timeout=5, text=True, errors="replace")
    except (OSError, subprocess.TimeoutExpired):
        return False
    # Windows answers "Destination host unreachable" with exit code 0, so
    # look for a real echo reply: only that carries a TTL.
    return "ttl=" in r.stdout.lower()


def is_open(ip, port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(TIMEOUT)
        return s.connect_ex((ip, port)) == 0


def arp_table():
    """Addresses the gateway has a hardware address for (Linux only)."""
    seen = set()
    try:
        with open("/proc/net/arp") as f:
            next(f)
            for line in f:
                parts = line.split()
                if len(parts) >= 4 and parts[3] != "00:00:00:00:00:00":
                    seen.add(parts[0])
    except (OSError, StopIteration):
        pass
    return seen


def dns_name(data, pos):
    """A (possibly compressed) DNS name at pos in data."""
    labels, jumps = [], 0
    while pos < len(data) and jumps < 20 and sum(map(len, labels)) < 255:
        n = data[pos]
        if n == 0:
            break
        if n & 0xC0 == 0xC0:
            pos = ((n & 0x3F) << 8) | data[pos + 1]
            jumps += 1
            continue
        labels.append(data[pos + 1:pos + 1 + n].decode("ascii", "replace"))
        pos += 1 + n
    return ".".join(labels)


def mdns_name(ip):
    """Ask the host itself, over mDNS, what it is called (Apple devices,
    Linux with Avahi, most printers).  Sent straight to the host: a query
    from a port other than 5353 gets a plain unicast answer."""
    rev = ".".join(reversed(ip.split("."))) + ".in-addr.arpa"
    q = b"\x12\x34\x00\x00\x00\x01\x00\x00\x00\x00\x00\x00"
    for label in rev.split("."):
        q += bytes([len(label)]) + label.encode()
    q += b"\x00\x00\x0c\x00\x01"
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.settimeout(0.5)
            s.connect((ip, 5353))          # only that host's answer counts
            s.send(q)
            data = s.recv(1500)
        if int.from_bytes(data[6:8], "big") == 0:
            return ""
        pos = 12
        for _ in range(int.from_bytes(data[4:6], "big")):   # skip questions
            while data[pos] != 0 and data[pos] & 0xC0 != 0xC0:
                pos += 1 + data[pos]
            pos += (2 if data[pos] & 0xC0 == 0xC0 else 1) + 4
        while data[pos] != 0 and data[pos] & 0xC0 != 0xC0:      # answer name
            pos += 1 + data[pos]
        pos += (2 if data[pos] & 0xC0 == 0xC0 else 1)
        if int.from_bytes(data[pos:pos + 2], "big") != 12:      # not a PTR
            return ""
        name = dns_name(data, pos + 10)
        return name[:-6] if name.endswith(".local") else name
    except (OSError, IndexError):
        return ""


def netbios_name(ip):
    """Ask the host for its NetBIOS name (Windows, Samba)."""
    q = (b"\x43\x21\x00\x00\x00\x01\x00\x00\x00\x00\x00\x00"
         b"\x20CKAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA\x00\x00\x21\x00\x01")
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.settimeout(0.5)
            s.connect((ip, 137))           # only that host's answer counts
            s.send(q)
            data = s.recv(1500)
        pos = 56                      # header, name, type, class, TTL, length
        for _ in range(data[pos]):
            entry = data[pos + 1:pos + 19]
            name = entry[:15].decode("ascii", "replace").strip()
            if entry[15] == 0 and not entry[16] & 0x80 and name:   # a workstation, not a group
                return name
            pos += 18
    except (OSError, IndexError):
        pass
    return ""


def printable(name):
    """A device on the network chose this name: keep plain printable ASCII
    only (no ESC sequences for the caller's terminal), and keep it short."""
    return "".join(c for c in name if " " <= c <= "~")[:40]


def name_of(ip):
    try:
        return printable(socket.gethostbyaddr(ip)[0])
    except (OSError, UnicodeError):
        pass
    return printable(mdns_name(ip) or netbios_name(ip))


def width():
    try:
        return max(32, min(int(os.environ.get("EG_COLUMNS") or 80), 80)) - 1
    except ValueError:
        return 79


def wrapped(words, indent="   "):
    """Lines of words, each fitting the caller's screen."""
    lines, line = [], indent
    for w in words:
        if line.strip() and len(line) + 1 + len(w) > width():
            lines.append(line)
            line = indent
        line += ("" if not line.strip() else " ") + w
    if line.strip():
        lines.append(line)
    return lines


def sweep(net):
    hosts = [str(h) for h in net.hosts()]
    up, open_ports = set(), {}
    with concurrent.futures.ThreadPoolExecutor(64) as pool:
        for ip, ok in zip(hosts, pool.map(pings, hosts)):
            if ok:
                up.add(ip)
    say("Pings done; trying ports...")
    jobs = [(ip, p) for ip in hosts for p in PORTS]
    with concurrent.futures.ThreadPoolExecutor(200) as pool:
        for (ip, p), ok in zip(jobs, pool.map(lambda j: is_open(*j), jobs)):
            if ok:
                up.add(ip)
                open_ports.setdefault(ip, []).append(p)
    up |= arp_table() & set(hosts)
    found = sorted(up, key=ipaddress.ip_address)
    say("Looking up names...")
    with concurrent.futures.ThreadPoolExecutor(32) as pool:
        names = dict(zip(found, pool.map(name_of, found)))
    return found, names, open_ports


def main():
    # A caller's byte that is not UTF-8 (a C64's shifted space is A0h)
    # must not end the program with a traceback.
    sys.stdin.reconfigure(errors="replace")
    sys.stdout.reconfigure(errors="replace")
    say(YELLOW + "NETWORK SWEEP" + OFF)
    say()
    say("Finds the hosts that answer, their")
    say("names, and their common open ports.")
    if not ALLOW_PUBLIC:
        say("Private networks only.")
    say()
    default = local_network()
    while True:
        if default:
            say("Enter sweeps %s." % default)
        else:
            say("Give one like 192.168.1.0/24.")
        text = ask("Network? (Q quits) ")
        if text.lower() == "q":
            return
        if not text and not default:
            return
        try:
            net = ipaddress.ip_network(text, strict=False) if text else default
        except ValueError:
            say("Write it as an address/size, like")
            say("192.168.1.0/24.")
            continue
        if net.version != 4:
            say("IPv4 networks only.")
            continue
        if net.num_addresses > MAX_HOSTS + 2:
            say("At most %d addresses (a /22)." % MAX_HOSTS)
            continue
        if not allowed(net):
            say("%s is not a private network." % net)
            continue
        say("Sweeping %s..." % net)
        found, names, open_ports = sweep(net)
        say()
        for ip in found:
            say(GREEN + ip + OFF + "  " + (names[ip] or "(no name)"))
            ports = open_ports.get(ip)
            if ports:
                for line in wrapped(["%d %s" % (p, PORTS[p]) for p in sorted(ports)]):
                    say(line)
        say("%d host%s up." % (len(found), "" if len(found) == 1 else "s"))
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
