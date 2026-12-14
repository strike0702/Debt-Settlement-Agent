# Hosting on AWS

The voice demo runs on one small EC2 instance. Text works on any host; voice needs real CPU,
because Pipecat decodes the mic, runs the Silero VAD, resamples for Deepgram and encodes the
agent's audio in Python for every 20 ms frame. On Render's free instance (0.1 CPU) the agent's
speech came out slow and choppy and transcripts lagged. On EC2 one call peaked at about 0.7 of a
CPU (35% of a t3.small) and averaged 12%, and it sounded the same as on a laptop
([D20](history/DECISIONS.md)).

## What runs where

| Piece | Choice | Why |
|---|---|---|
| Instance | `t3.small` (2 vCPU burstable, 2 GB), Ubuntu 24.04, `ap-southeast-2` | 0.4 vCPU sustained plus burst credits, which covers a call's 0.7 vCPU peaks. `CpuCredits=standard`, so it slows down instead of billing extra when credits run out. |
| Disk | 20 GB gp3, 2 GB swap file | About 600 MB of Python packages plus the web build; the SQLite audit log and voice budget live here and survive restarts. |
| Address | Elastic IP, served as `https://<ip-with-dashes>.sslip.io` | A stable IP keeps the hostname and certificate valid across stop/start; sslip.io resolves the name to the IP without buying a domain. |
| HTTPS | Caddy, automatic Let's Encrypt certificate | Browsers only allow the microphone on HTTPS. Caddy forwards to the app on `127.0.0.1:8000` (WebSockets included), so the app is never exposed directly. |
| App | systemd unit `dsa`: `uv run --no-dev uvicorn app.main:app --host 127.0.0.1 --port 8000` | Starts at boot, restarts on crash, logs to `journalctl -u dsa`. Non-secret settings (same as `render.yaml`, plus `VOICE_SERVER_TURN=false`) are `Environment=` lines in the unit; secrets are in `/opt/dsa/.env` (mode 600). |
| Instance metadata | IMDSv2 required | Blocks the classic SSRF path to instance credentials. |
| Admin access | AWS Systems Manager Session Manager; instance role `dsa-ec2-ssm` with only `AmazonSSMManagedInstanceCore` | No inbound SSH port. The SSM Agent (preinstalled on Ubuntu) keeps an outbound HTTPS link to AWS; a session is allowed by the admin's AWS sign-in, not by an IP rule or a reachable key, and each session start is recorded in CloudTrail ([D26](history/DECISIONS.md)). |

## Network rules (security group)

Only web traffic is open. There is no inbound rule for SSH (port 22): administration goes through
Session Manager (see Operate).

| Port | From | Why |
|---|---|---|
| TCP 80 | anywhere | Let's Encrypt's HTTP challenge; Caddy redirects to HTTPS. |
| TCP 443 | anywhere | The site, its WebSocket and WebRTC signalling. |
| UDP | **no inbound rule** | Voice audio is UDP on a random port per call. Security groups are stateful: once the server sends to the browser during ICE, the browser's replies are let back in, so a direct path usually opens without opening about 64,000 ports. When it does not (strict networks), the browser relays through Cloudflare TURN and the server still only sends outward. |

The server's own ICE uses STUN only (`VOICE_SERVER_TURN=false`): it has a public IP, so it needs
no relay of its own, and aioice's TURN channel bind against Cloudflare fails with a 401 anyway.
The browser still gets short-lived Cloudflare TURN credentials from `GET /voice/ice`. Add
`?ice=relay` to the page URL to force the relay and check it works.

## Deploy

One-time setup on the admin's machine: the AWS CLI signed in to the project, the Session Manager
plugin (`brew install --cask session-manager-plugin` on macOS) and this `~/.ssh/config` entry, so
plain `ssh` runs through Session Manager:

```
Host dsa
    HostName <instance-id>
    User ubuntu
    IdentityFile ~/.ssh/dsa-aws.pem
    ProxyCommand sh -c "aws ssm start-session --region ap-southeast-2 --target %h --document-name AWS-StartSSHSession --parameters portNumber=%p"
```

Push to `main`, then:

```bash
scripts/deploy_aws.sh
```

It pulls `origin/main` on the server, rebuilds `web/dist`, syncs Python packages, restarts the
service and waits for `/healthz` over HTTPS. It never reads or copies secrets.

## The NLU first stage (off by default)

`NLU_FIRST_STAGE=semantic_jev` puts a small local model and TypeSafe Jev in front of Claude Haiku
([D29](history/DECISIONS.md)). Check the server before turning it on:

```bash
cd /opt/dsa
EMBED_CACHE_DIR=/opt/dsa/.cache/fastembed ~/.local/bin/uv run --no-dev \
  python -m eval.semantic_report --footprint --jev-probe 20
```

It downloads the model files the first time (67 MB from Hugging Face), then prints load time, memory,
time per line and Jev's round trip (needs `TYPESAFE_API_KEY` in `.env`; under $0.01). Run it twice: the
first load includes the download. What to look for:

- **Memory:** about +260 MB on a Mac, so an eighth of the 2 GB. The check loads its own copy beside the
  running app; compare with `free -m`.
- **Jev p95 well under 600 ms.** A slower call is dropped and Haiku reads the line, so a server far
  from Jev would only add delay. `JEV_TIMEOUT_MS` moves the limit.

To turn it on, add these to `/opt/dsa/.env` and restart the service:

```
NLU_FIRST_STAGE=semantic_jev
EMBED_CACHE_DIR=/opt/dsa/.cache/fastembed
```

The model loads in the background, so the site is up at once and Haiku reads every line until
`NLU first stage ready` appears in `journalctl -u dsa`. If the load fails or the key is missing, the log
says so and calls go on with Haiku. Jev's spend counts against `CLAUDE_DAILY_BUDGET_USD`. To turn it
off, set `NLU_FIRST_STAGE=off` and restart. Deploys keep the model files.

## Operate

```bash
ssh dsa                            # shell through Session Manager (after `aws login`)
sudo journalctl -u dsa -f          # app log
sudo systemctl restart dsa         # restart the app
top                                # CPU during a call
```

Without the plugin, the EC2 console also opens a browser shell (instance → Connect → Session
Manager). If Session Manager itself is broken, add a temporary TCP 22 rule for your own `/32`,
use `ssh -i`, and remove the rule afterwards.

Secrets: edit `/opt/dsa/.env` on the server (`sudo TERM=xterm-256color nano /opt/dsa/.env` if the
terminal type is unknown there), then `sudo systemctl restart dsa`. For a production
service they would come from AWS Secrets Manager or SSM Parameter Store through an instance role
instead of a file.

Cost: about $19 a month for the instance plus about $3.60 for the public IPv4 address. Stopping
the instance stops the compute charge (the Elastic IP is still billed); terminating it and
releasing the address ends both.
