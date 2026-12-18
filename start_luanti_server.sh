
#!/bin/bash
# ===============================
#        LUANTI SERVER PANEL
# ===============================

CONF="$HOME/.var/app/org.luanti.luanti/.minetest/minetest.conf"
PORT=$(grep "^port =" "$CONF" | awk '{print $3}')
BASE_DIR="$HOME/.var/app/org.luanti.luanti/.minetest"
GAME_DIR="$BASE_DIR/games"
WORLD_DIR="$BASE_DIR/worlds"
LOG_FILE="$BASE_DIR/server.log"

trap 'echo; echo "Stopping server..."; kill $SERVER_PID 2>/dev/null; exit 0' INT

clear
echo "Starting Luanti Server..."

# ===== CHECK DIRECTORIES =====
if [ ! -d "$GAME_DIR" ] || [ ! -d "$WORLD_DIR" ]; then
    echo "Game or world directory not found."
    exit 1
fi

# ===== DETECT IP =====
WLAN_IP=$(ip -4 addr show wlan0 | grep -oP '(?<=inet\s)\d+(\.\d+){3}')
ETH_IP=$(ip -4 addr show eth0 | grep -oP '(?<=inet\s)\d+(\.\d+){3}')
PUBLIC_IP=$(curl -s --max-time 3 https://api.ipify.org || echo "Unavailable")

# ===== CHECK PORT LISTEN =====
check_port() {
    ss -lun | grep -q ":$PORT"
}

# ===== AUTO OPEN FIREWALL (UFW) =====
if command -v ufw >/dev/null 2>&1; then
    sudo ufw allow $PORT/udp >/dev/null 2>&1
fi
# ===== GAME SELECTION =====
echo
echo "Available Games:"
mapfile -t GAMES < <(find "$GAME_DIR" -mindepth 1 -maxdepth 1 -type d -printf "%f\n")

select GAME in "${GAMES[@]}"; do
    [ -n "$GAME" ] && break
    echo "Invalid choice."
done

# ===== WORLD FILTER =====
WORLDS=()
for W in "$WORLD_DIR"/*; do
    if [ -f "$W/world.mt" ]; then
        GAME_ID=$(awk -F= '/^gameid/ {gsub(/ /,"",$2); print $2}' "$W/world.mt")
        [ "$GAME_ID" = "$GAME" ] && WORLDS+=("$(basename "$W")")
    fi
done

if [ ${#WORLDS[@]} -eq 0 ]; then
    echo "No worlds found for this game."
    echo
    read -n 1 -p "Press any key to exit..."
    echo
    exit 1
fi


echo
echo "Available Worlds:"
select WORLD in "${WORLDS[@]}"; do
    [ -n "$WORLD" ] && break
    echo "Invalid choice."
done

clear

echo "======================================"
echo "           LUANTI SERVER              "
echo "======================================"
echo " Game        : $GAME"
echo " World       : $WORLD"
echo " Port        : $PORT"
echo "--------------------------------------"
echo " WLAN Join   : $WLAN_IP:$PORT"
echo " LAN Join    : $ETH_IP:$PORT"
echo " Public Join : $PUBLIC_IP:$PORT"
echo "--------------------------------------"
echo " Log File    : $LOG_FILE"
echo "======================================"
echo

# ===== START SERVER =====
flatpak run org.luanti.luanti \
  --server \
  --world "$WORLD_DIR/$WORLD" \
  --gameid "$GAME" \
  --port "$PORT"
  > >(tee "$LOG_FILE") 2>&1 &

SERVER_PID=$!
sleep 2

if check_port; then
    echo "Server is running successfully."
else
    echo "Warning: Server may not be listening on port $PORT."
fi

wait $SERVER_PID
EXIT_CODE=$?

echo
echo "======================================"
echo "           SERVER STOPPED             "
echo " Exit Code : $EXIT_CODE"
echo "======================================"
