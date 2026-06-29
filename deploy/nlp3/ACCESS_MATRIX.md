# Gatekeeper Dashboard Access Matrix

Current deployment path:

```text
/LOCAL2/thz501/gatekeeper
```

## Current Working Access

| Access path | Target | Who should use it | Status |
| --- | --- | --- | --- |
| Cloudflare quick tunnel | `127.0.0.1:8502` read-only dashboard | Immediate external review | Working, temporary URL |
| SSH local tunnel | `127.0.0.1:8502` read-only dashboard | Collaborators with their own nlp3 account | Working |
| Owner SSH/local access | `127.0.0.1:8501` owner dashboard | Project owner only | Working |

Current public quick-tunnel URL:

```text
https://conditions-fighter-differential-imposed.trycloudflare.com
```

The quick-tunnel URL can change after restart. Read the current URL with:

```bash
cd /LOCAL2/thz501/gatekeeper
bash deploy/nlp3/current_tunnel_url.sh
```

The helper also refreshes:

```text
logs/current_tunnel_url.txt
```

Tunnel starts/restarts also email the current URL to:

```text
Georgia.Jenkins@liverpool.ac.uk
thz501@liverpool.ac.uk
```

Manual notification:

```bash
cd /LOCAL2/thz501/gatekeeper
bash deploy/nlp3/notify_tunnel_url.sh --force
```

## Access Commands

Start or reuse the owner dashboard:

```bash
cd /LOCAL2/thz501/gatekeeper
bash deploy/nlp3/start_dashboard.sh
```

Start or reuse the read-only dashboard:

```bash
cd /LOCAL2/thz501/gatekeeper
bash deploy/nlp3/start_readonly_dashboard.sh
```

Start or reuse the public quick tunnel. By default this targets the read-only
dashboard:

```bash
cd /LOCAL2/thz501/gatekeeper
bash deploy/nlp3/start_tunnel.sh
```

Collaborator SSH tunnel from their machine:

```bash
ssh -N -L 8502:127.0.0.1:8502 THEIR_USER@nlp3
```

With ssh1 jump host:

```bash
ssh -N -J THEIR_USER@ssh1.csc.liv.ac.uk -L 8502:127.0.0.1:8502 THEIR_USER@nlp3
```

Then open:

```text
http://127.0.0.1:8502
```

## Production-Stable Options

The direct fixed public IP/port route is currently blocked by network policy.
A stable production route needs one of these external changes:

1. Institutional HTTPS reverse proxy to the read-only dashboard.
2. Opened inbound firewall/NAT route to an approved read-only dashboard port.
3. Managed named Cloudflare tunnel under an approved institutional or project
   domain.

Recommended stable target is the read-only dashboard, not the owner dashboard.
The owner dashboard can start jobs and apply `domains.yaml` changes, so it
should remain SSH/local-only unless authentication is added.
