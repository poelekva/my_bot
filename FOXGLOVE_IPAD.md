# Foxglove on the iPad (wireless teleop + viewing)

Laptop IP: `192.168.178.41` (fixed in the FRITZ!Box) · iPad: same Wi-Fi

## Every time

Terminal 1 – simulation (or real robot):
```bash
source ~/dev_ws/install/setup.bash
ros2 launch my_bot launch_sim.launch.py
```

Terminal 2 – Foxglove bridge with encryption (Safari needs wss://):
```bash
ros2 launch foxglove_bridge foxglove_bridge_launch.xml tls:=true \
  certfile:=$HOME/foxglove_certs/cert.pem keyfile:=$HOME/foxglove_certs/key.pem
```

Terminal 3 – convert Foxglove's Twist to TwistStamped for twist_mux:
```bash
ros2 run twist_stamper twist_stamper --ros-args \
  -r cmd_vel_in:=/cmd_vel_foxglove -r cmd_vel_out:=/cmd_vel_ipad
```

iPad – Safari → app.foxglove.dev → Open connection → **Foxglove WebSocket** →
`wss://192.168.178.41:8765` (wss, not ws). Teleop panel topic: `/cmd_vel_foxglove`, rate ~10 Hz.

## One-time setup (already done – only redo if something below changes)

- Packages: `sudo apt install ros-jazzy-foxglove-bridge ros-jazzy-twist-stamper`
- `config/twist_mux.yaml` has an input `cmd_vel_ipad` (timeout 0.5, own priority).
- iPad Skjermtid → Internett-innhold allows `http://192.168.178.41` (else "blokkert av enhetsrestriksjoner").
- Certificate in `~/foxglove_certs/` (cert.pem + key.pem), installed and trusted on the iPad:
  Innstillinger → Generelt → Om → Sertifikatgodkjenning → "192.168.178.41" ON.

### If the laptop IP changes or the certificate expires (825 days), make a new one
```bash
cd ~/foxglove_certs
openssl req -x509 -newkey rsa:2048 -nodes -days 825 \
  -keyout key.pem -out cert.pem -subj "/CN=<NEW_IP>" \
  -addext "subjectAltName=IP:<NEW_IP>" \
  -addext "basicConstraints=critical,CA:TRUE" \
  -addext "extendedKeyUsage=serverAuth"
mkdir -p ~/cert_share && cp cert.pem ~/cert_share/foxglove.crt
cd ~/cert_share && python3 -m http.server 8000      # Ctrl+C when done
```
iPad: delete old profile (Generelt → VPN og enhetsadministrasjon) → Safari
`http://<NEW_IP>:8000/foxglove.crt` → Tillat → Innstillinger → "Profil lastet ned" → Installer
(within ~8 min) → Om → Sertifikatgodkjenning → switch ON → restart Safari.
Never share key.pem – only the .crt.

## Troubleshooting (bridge terminal tells you what's wrong)

| Bridge log / iPad shows | Meaning | Fix |
|---|---|---|
| Nothing in the log | iPad isn't reaching the laptop | Same Wi-Fi? Bridge running? Right IP (`hostname -I`)? |
| "blokkert av enhetsrestriksjoner" | iPad Screen Time web filter | Allow the IP in Skjermtid |
| `handshake failed` | Plain ws/http sent to the TLS bridge (or test page) | Use `wss://` in Foxglove |
| `CertificateUnknown` | iPad doesn't trust the cert | Install profile + switch ON in Sertifikatgodkjenning, restart Safari |
| Connects, but robot doesn't move | Message didn't reach the controller | `ros2 topic echo /cmd_vel_ipad`; is twist_stamper running? twist_mux input set? |
