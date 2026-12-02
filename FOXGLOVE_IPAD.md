# Wireless teleop and visualisation from an iPad with Foxglove

This guide shows how to drive the robot and view its sensors from an iPad (or any other device with a browser) using [Foxglove](https://foxglove.dev/). The iPad connects to `foxglove_bridge` running on the robot or laptop over an encrypted WebSocket (`wss://`). Safari requires `wss://` when the page itself is served over HTTPS.

Throughout this guide, `<HOST_IP>` is the IP address of the machine running ROS (`hostname -I`). Giving that machine a fixed IP in your router makes life easier, because the certificate is tied to the IP.

## How the commands reach the robot

```
Foxglove Teleop panel ─► /cmd_vel_foxglove (Twist)
        ─► twist_stamper ─► /cmd_vel_ipad (TwistStamped)
        ─► twist_mux (priority 50) ─► /cmd_vel ─► diff_drive_controller
```

`twist_stamper` is needed because Foxglove publishes an unstamped `Twist`, while `twist_mux` and the controller expect `TwistStamped`. `launch_sim.launch.py` already starts both `twist_stamper` and `twist_mux`.

## Every session

Terminal 1: simulation (or the real robot)
```bash
source ~/dev_ws/install/setup.bash
ros2 launch my_bot launch_sim.launch.py
```

Terminal 2: Foxglove bridge with TLS
```bash
ros2 launch foxglove_bridge foxglove_bridge_launch.xml tls:=true \
  certfile:=$HOME/foxglove_certs/cert.pem keyfile:=$HOME/foxglove_certs/key.pem
```

On the iPad: Safari → [app.foxglove.dev](https://app.foxglove.dev) → **Open connection** → **Foxglove WebSocket** → `wss://<HOST_IP>:8765`.
Add a **Teleop** panel, set its topic to `/cmd_vel_foxglove` and its publish rate to about 10 Hz.

## One-time setup

### 1. Packages
```bash
sudo apt install ros-jazzy-foxglove-bridge ros-jazzy-twist-stamper
```

### 2. Create a self-signed certificate for `<HOST_IP>`
```bash
mkdir -p ~/foxglove_certs && cd ~/foxglove_certs
openssl req -x509 -newkey rsa:2048 -nodes -days 825 \
  -keyout key.pem -out cert.pem -subj "/CN=<HOST_IP>" \
  -addext "subjectAltName=IP:<HOST_IP>" \
  -addext "basicConstraints=critical,CA:TRUE" \
  -addext "extendedKeyUsage=serverAuth"
```
iOS accepts certificates that are valid for at most 825 days. Repeat this step if the certificate expires or the host IP changes.

### 3. Install and trust the certificate on the iPad
Serve **only the public certificate** (never `key.pem`):
```bash
mkdir -p ~/cert_share && cp ~/foxglove_certs/cert.pem ~/cert_share/foxglove.crt
cd ~/cert_share && python3 -m http.server 8000      # Ctrl+C when done
```
On the iPad:
1. In Safari, open `http://<HOST_IP>:8000/foxglove.crt` and tap **Allow**.
2. Go to **Settings → Profile Downloaded → Install** (within a few minutes, or the download expires).
3. Go to **Settings → General → About → Certificate Trust Settings** and switch the new certificate **on**.
4. Restart Safari.

If you are replacing an old certificate, first remove the old profile under **Settings → General → VPN & Device Management**.

### 4. Screen Time (only if web restrictions are enabled)
If Screen Time limits web content, add `http://<HOST_IP>` as an allowed website. Otherwise Safari reports the page as blocked by device restrictions.

## Troubleshooting

The bridge terminal usually tells you what's wrong.

| Bridge log / iPad shows | Meaning | Fix |
|---|---|---|
| Nothing in the log | The iPad isn't reaching the host | Same network? Bridge running? Correct IP (`hostname -I`)? Firewall allowing port 8765? |
| "Blocked by device restrictions" | Screen Time web filter | Allow `<HOST_IP>` in Screen Time |
| `handshake failed` | Plain `ws://`/`http://` sent to the TLS bridge | Use `wss://` in Foxglove |
| `CertificateUnknown` | The iPad doesn't trust the certificate | Install the profile, enable it in Certificate Trust Settings, restart Safari |
| Connects, but the robot doesn't move | The command isn't reaching the controller | `ros2 topic echo /cmd_vel_ipad`. Is `twist_stamper` running? Is a higher-priority `twist_mux` input (keyboard, Nav2) active? |
