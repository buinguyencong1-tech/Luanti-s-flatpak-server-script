#!/usr/bin/env python3
import os
import platform
import re
import shutil
import signal
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

# ===============================
#        LUANTI SERVER PANEL
# ===============================

IS_WINDOWS = platform.system() == "Windows"


def clear_screen():
    os.system("cls" if IS_WINDOWS else "clear")


def get_base_dir() -> Path:
    if IS_WINDOWS:
        # Standard Windows Luanti/Minetest user data path (or portable folder next to script)
        local_portable = Path(__file__).resolve().parent / "luanti"
        if local_portable.exists():
            return local_portable
        appdata = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
        return appdata / "Minetest"
    return Path.home() / ".var" / "app" / "org.luanti.luanti" / ".minetest"


def get_port(conf_path: Path) -> int:
    if conf_path.is_file():
        for line in conf_path.read_text(encoding="utf-8", errors="ignore").splitlines():
            match = re.match(r"^\s*port\s*=\s*(\d+)", line)
            if match:
                return int(match.group(1))
    return 30000


def get_local_ips() -> tuple[str, str]:
    wlan_ip = "Unavailable"
    eth_ip = "Unavailable"

    if not IS_WINDOWS:
        try:
            out = subprocess.check_output(["ip", "-4", "-o", "addr", "show"], text=True)
            for line in out.splitlines():
                parts = line.split()
                if len(parts) >= 4:
                    iface, ip_cidr = parts[1], parts[3]
                    ip_addr = ip_cidr.split("/")[0]
                    if iface.startswith("wl") and wlan_ip == "Unavailable":
                        wlan_ip = ip_addr
                    elif iface.startswith(("en", "eth")) and eth_ip == "Unavailable":
                        eth_ip = ip_addr
        except Exception:
            pass
    else:
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.connect(("8.8.8.8", 80))
                eth_ip = s.getsockname()[0]
        except Exception:
            pass

    return wlan_ip, eth_ip


def get_public_ip() -> str:
    try:
        with urllib.request.urlopen("https://ipify.org", timeout=3) as resp:
            return resp.read().decode("utf-8").strip()
    except Exception:
        return "Unavailable"


def check_port_listening(port: int) -> bool:
    if not IS_WINDOWS and shutil.which("ss"):
        out = subprocess.run(["ss", "-lun"], capture_output=True, text=True).stdout
        return f":{port}" in out
    # Fallback cross-platform UDP bind test (if bind fails, port is in use)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.bind(("0.0.0.0", port))
            return False
        except OSError:
            return True


def select_from_menu(title: str, items: list[str]) -> str:
    print(f"\n{title}:")
    for idx, item in enumerate(items, start=1):
        print(f"{idx}) {item}")
    while True:
        choice = input("#? ").strip()
        if choice.isdigit() and 1 <= int(choice) <= len(items):
            return items[int(choice) - 1]
        print("Invalid choice.")


def main():
    base_dir = get_base_dir()
    conf_file = base_dir / "minetest.conf"
    game_dir = base_dir / "games"
    world_dir = base_dir / "worlds"
    log_file = base_dir / "server.log"
    port = get_port(conf_file)

    clear_screen()
    print("Starting Luanti Server...")

    # ===== CHECK DIRECTORIES =====
    if not game_dir.is_dir() or not world_dir.is_dir():
        print(f"Game or world directory not found in: {base_dir}")
        sys.exit(1)

    # ===== DETECT IP =====
    wlan_ip, eth_ip = get_local_ips()
    public_ip = get_public_ip()

    # ===== AUTO OPEN FIREWALL (UFW on Linux) =====
    if not IS_WINDOWS and shutil.which("ufw"):
        subprocess.run(
            ["sudo", "-n", "ufw", "allow", f"{port}/udp"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    # ===== GAME SELECTION =====
    games = sorted([d.name for d in game_dir.iterdir() if d.is_dir()])
    if not games:
        print("No games installed.")
        sys.exit(1)

    game = select_from_menu("Available Games", games)

    # ===== WORLD FILTER =====
    worlds = []
    for w in sorted(world_dir.iterdir()):
        world_mt = w / "world.mt"
        if w.is_dir() and world_mt.is_file():
            for line in world_mt.read_text(encoding="utf-8", errors="ignore").splitlines():
                if line.strip().startswith("gameid"):
                    _, val = line.split("=", 1)
                    if val.strip() == game:
                        worlds.append(w.name)
                    break

    if not worlds:
        print("\nNo worlds found for this game.")
        input("\nPress Enter to exit...")
        sys.exit(1)

    world = select_from_menu("Available Worlds", worlds)

    clear_screen()
    print("======================================")
    print("           LUANTI SERVER              ")
    print("======================================")
    print(f" Game        : {game}")
    print(f" World       : {world}")
    print(f" Port        : {port}")
    print("--------------------------------------")
    if IS_WINDOWS:
        print(f" Local Join  : {eth_ip}:{port}")
    else:
        print(f" WLAN Join   : {wlan_ip}:{port}")
        print(f" LAN Join    : {eth_ip}:{port}")
    print(f" Public Join : {public_ip}:{port}")
    print("--------------------------------------")
    print(f" Log File    : {log_file}")
    print("======================================\n")

    # ===== START SERVER =====
    if IS_WINDOWS:
        luanti_exe = shutil.which("luanti.exe") or shutil.which("minetest.exe") or "luanti.exe"
        cmd = [
            luanti_exe,
            "--server",
            "--world", str(world_dir / world),
            "--gameid", game,
            "--port", str(port),
        ]
    else:
        cmd = [
            "flatpak", "run", "org.luanti.luanti",
            "--server",
            "--world", str(world_dir / world),
            "--gameid", game,
            "--port", str(port),
        ]

    server_proc = None

    def handle_sigint(sig, frame):
        print("\nStopping server...")
        if server_proc and server_proc.poll() is None:
            server_proc.terminate()
        sys.exit(0)

    signal.signal(signal.SIGINT, handle_sigint)

    with open(log_file, "w", encoding="utf-8") as lf:
        server_proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )

        time.sleep(2)
        if check_port_listening(port):
            print("Server is running successfully.\n")
        else:
            print(f"Warning: Server may not be listening on port {port}.\n")

        # Stream output to both terminal and server.log (replaces tee)
        assert server_proc.stdout is not None
        for line in server_proc.stdout:
            sys.stdout.write(line)
            lf.write(line)
            lf.flush()

        exit_code = server_proc.wait()

    print("\n======================================")
    print("           SERVER STOPPED             ")
    print(f" Exit Code : {exit_code}")
    print("======================================")


if __name__ == "__main__":
    main()
