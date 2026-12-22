# Network services: short guide

Every computer (node) shows its own active web services and those of approved Tailscale
nodes. There is no central server. A node that goes offline usually disappears within half a
minute and comes back by itself. [Versione italiana](RETE.md).

Examples use a Windows PC `home-pc`, a Linux server `server` and the user `user`. Use your own
names.

## 1. Requirements

- Tailscale connected on every node, in the same tailnet.
- Windows: DEV HUB, see the [README](../README.md).
- Linux or macOS: Python 3.8 or newer and the single file `node.py`, no other libraries.

## 2. Add a Linux node

On the server, as your normal user, without `sudo`:

```bash
curl -fsSL https://github.com/Mats324/dev-hub/releases/latest/download/install.sh -o install.sh
sh install.sh
devhub-node nodes                # must list home-pc
devhub-node approve home-pc
devhub-node docker on            # share containers' web services automatically
```

The script verifies the checksum and starts the node with your user's systemd. If it prints a
`loginctl enable-linger` command, run it: it keeps the node running after logout and at boot.

Without internet access, or without the script, the single file is enough. From the PC:

```powershell
scp src\devhub\node.py install.sh user@server:
```

Then `sh install.sh` uses the `node.py` next to it. You can also run `python3 node.py` directly:
in this guide `python3 node.py` and `devhub-node` are the same command.

Commands also have Italian names (`nodi`, `approva`, `avvia`...). Messages follow the system
language; `DEVHUB_LANG=en` or `it` forces one.

## 3. Approve from the PC

In DEV HUB: **Overview**, **Network**, **Sharing** tab: tick the node, **Save**. Approval must
be mutual. To share Windows containers, tick the Docker option too.

## 4. Node settings

In the **Network** window, **Settings** tab, or from the command line:

```bash
python3 node.py settings
python3 node.py set tags tag:home          # only nodes with this Tailscale tag
python3 node.py set tailscale /usr/bin/tailscale
```

| Setting | Default | Limits | Purpose |
|---|---|---|---|
| `port` | 47800 | 1024-65535 | the same on every node |
| `every` | 5 s | 2-600 | time between checks |
| `timeout` | 3 s | 0.5-30 | longest wait for an answer |
| `misses` | 3 | 1-20 | failed checks before a node or service is hidden |
| `status_every` | 30 s | 5-3600 | how often the node list is read from Tailscale |
| `docker_every` | 15 s | 5-3600 | how often containers are read |
| `tailscale` | empty | | program to use; empty: searched in PATH and the usual places |
| `names` | yes | | MagicDNS names in addresses; no: IP addresses |
| `tags` | empty | | only nodes with at least one of these ACL tags |
| `scan` | no | | see section 6 |
| `scan_ports` | 17 common web ports | max 64 | ports tried by the scan |
| `scan_every` | 300 s | 60-86400 | time between scans |

Values outside the limits are brought back inside; unreadable ones fall back to the default. A
running node applies changes within a few seconds, without restarting.

## 5. System service by hand

`install.sh` already starts the node automatically. This is the alternative with a system service,
more isolated, which needs `sudo`. Use one or the other, not both. The service runs as your user,
not root:

```bash
sudo tee /etc/systemd/system/devhub-node.service >/dev/null <<EOF
[Unit]
Description=DEV HUB node
Wants=network-online.target
After=network-online.target tailscaled.service

[Service]
User=$USER
ExecStart=/usr/bin/python3 $HOME/node.py start
Restart=on-failure
RestartSec=5
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=read-only
PrivateTmp=yes
ProtectKernelTunables=yes
ProtectControlGroups=yes
RestrictAddressFamilies=AF_INET AF_INET6 AF_UNIX
LockPersonality=yes

[Install]
WantedBy=multi-user.target
EOF
sudo systemctl daemon-reload
sudo systemctl enable --now devhub-node
systemctl status devhub-node --no-pager
```

## 6. Docker services and scanning

**Docker.** Running containers with a published port appear by themselves, tagged **Docker**
with the right port, within about 15 seconds. Only what answers as a website appears; database
and mail ports are skipped.

| Command | Effect |
|---|---|
| `docker list` | containers found and their state |
| `hide NAME` / `unhide NAME` | hide or show again a container |
| `docker off` | turn automatic sharing off |
| `share Photos http://localhost:2283` | better name, or a service without Docker |

**Scanning.** Optional and off by default. It looks for web pages on the chosen ports of this
computer and of the nodes you pick, which helps with a NAS, a router or a phone where DEV HUB
is not installed. The page title becomes the name. It only sends GET requests, never tries
database or mail ports, and what it finds stays on this computer: it is not shared with other
nodes. In the **Network** window, **Scan** tab, a service found on this computer can be shared
with one click.

```bash
python3 node.py set scan yes
python3 node.py scanning add nas            # a node without DEV HUB
python3 node.py scan                        # right now, results on screen
```

Every command starts with `python3 node.py` and applies at once, without restarting the node.

**Docker permissions.** The node only runs `docker ps`, but your user must be able to use
Docker without `sudo`. Adding it to the `docker` group is equivalent to admin rights: if it is
not an admin already, consider staying with `share`, which needs no Docker.

## 7. Use it from other programs

`python3 node.py list --json` prints the active services as JSON: name, node, address and
whether they come from Docker or from the scan. Example for Home Assistant
(`configuration.yaml`, on a machine where Tailscale runs):

```yaml
command_line:
  - sensor:
      name: DEV HUB services
      command: "python3 /config/node.py --config /config/devhub.json list --json"
      value_template: "{{ value_json.services | length }}"
      json_attributes: [services]
      scan_interval: 60
```

For Homepage, Dashy and similar dashboards, a timer can write the file they read:

```bash
*/5 * * * * python3 ~/node.py list --json > ~/dashboard/devhub.json
```

The node opens no port for this: the list stays where you put it.

## 8. Update a Linux node

Since 0.4.0 each node tells approved nodes its version. The **Network** window shows it, marks
nodes that **need an update** and copies the command to run on the server. DEV HUB never updates
another node by itself. Different versions keep working together.

Run `sh install.sh` again. With the service from section 5: copy `node.py` again, then
`sudo systemctl restart devhub-node`. Configuration files from previous versions stay valid.

## 9. Troubleshooting

| Message | What to do |
|---|---|
| `has not approved this node yet` | approve from the other side too |
| `unreachable` | the other node is off, DEV HUB is not open there, or the port is blocked or different |
| `answers only on this computer` | the service listens on localhost only: publish it on the Tailscale address too |
| `This user cannot use Docker` | see Docker permissions, section 6 |
| `Sharing is off, port 47800` | another DEV HUB node already runs on the same computer |
| `Tailscale program not found` | check the `tailscale` setting |
| a node does not appear | check the `tags` setting |

Linux log: `journalctl --user -u devhub-node -n 30 --no-pager`, without `--user` for the service
from section 5.

## 10. Security

- Until a node is approved, DEV HUB opens no port. Then it listens only on the Tailscale
  address and answers only approved nodes, recognized by their Tailscale address.
- Only the node version, name, web address and the Docker tag travel. Never paths, files or commands.
- Another node cannot start, stop or change anything.
- Received data is checked: only `http` and `https`, valid ports and paths, at most 200
  services and 256 KB.
- Sharing shows an address, it does not protect the service: its password is still needed.

## 11. Remove a Linux node

`sh install.sh --uninstall` keeps the configuration in `~/.config/devhub`. With the service from
section 5:

```bash
sudo systemctl disable --now devhub-node
sudo rm /etc/systemd/system/devhub-node.service
sudo systemctl daemon-reload
rm ~/node.py ~/.config/devhub/network.json
```

Your services and containers are not touched.
