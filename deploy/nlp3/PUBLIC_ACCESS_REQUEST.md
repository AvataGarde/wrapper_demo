# Public Access Request For Gatekeeper Dashboard

The Gatekeeper Streamlit dashboard is deployed and running on `nlp3`:

```text
Project path: /LOCAL2/thz501/gatekeeper
Owner/write-capable service: http://127.0.0.1:8501
Collaborator-safe read-only service: http://127.0.0.1:8502
Current public quick tunnel target: http://127.0.0.1:8502
Owner service bind: 0.0.0.0:8501 on nlp3
Read-only service bind: 127.0.0.1:8502 by default, configurable with ADDRESS=0.0.0.0 for an approved internal reverse proxy
Host interface: 10.3.48.3
```

Current verified status:

```bash
cd /LOCAL2/thz501/gatekeeper
bash deploy/nlp3/status.sh
```

Expected status output includes:

```text
Streamlit owner dashboard running on 0.0.0.0:8501
Streamlit read-only dashboard running on 127.0.0.1:8502
Cloudflared tunnel target: http://127.0.0.1:8502
PostgreSQL running locally on 127.0.0.1:55432
Owner Streamlit health: ok
Read-only Streamlit health: ok
Database table count: 24
```

## What Is Blocked

The app is healthy locally, but direct inbound public access is blocked by the
network path:

```text
http://10.3.48.3:8501                  -> not reachable from workstation
http://138.253.184.201:8501           -> not reachable from workstation
http://ssh1.csc.liv.ac.uk:8501        -> not reachable from workstation
ssh1.csc.liv.ac.uk:22                 -> reachable
ssh1 can curl http://10.3.48.3:8501   -> ok
```

This means the Streamlit process is working, but a firewall/NAT/reverse-proxy
change is needed for a stable public address.

The write-capable owner dashboard is intentionally not the preferred public
target. The production public route should expose the read-only dashboard unless
an authenticated admin surface is added later.

## Requested Stable Production Option

Please provide one of the following:

1. A public HTTPS reverse proxy route to the read-only dashboard. Preferred:
   run the reverse proxy or tunnel agent on `nlp3` and forward to
   `http://127.0.0.1:8502`.
2. If the reverse proxy runs on a different internal host, approve binding the
   read-only dashboard to `0.0.0.0:8502` or `10.3.48.3:8502`, then proxy to
   `http://10.3.48.3:8502`.
3. Permission/credentials for a managed named tunnel under an approved domain.

Preferred public route shape:

```text
https://gatekeeper.<institution-domain>/
```

or, if only a port is available:

```text
https://<approved-host>:<approved-port>/
```

## Temporary Review URL

A Cloudflare quick tunnel is currently used only as a temporary review path:

```text
https://conditions-fighter-differential-imposed.trycloudflare.com
```

This URL currently points to the read-only dashboard on `127.0.0.1:8502`. It is
not stable and should not be treated as production infrastructure.

After a quick-tunnel restart, read the current URL with:

```bash
cd /LOCAL2/thz501/gatekeeper
bash deploy/nlp3/current_tunnel_url.sh
```

The latest URL is also cached in:

```text
logs/current_tunnel_url.txt
```

Named-tunnel setup notes are in:

```text
deploy/nlp3/NAMED_TUNNEL_SETUP.md
```

## Collaborator Access Without Public Ports

Collaborators who have their own nlp3 account can access the read-only
dashboard without using the project owner's account:

```bash
ssh -N -L 8502:127.0.0.1:8502 THEIR_USER@nlp3
```

If ssh1 is required:

```bash
ssh -N -J THEIR_USER@ssh1.csc.liv.ac.uk -L 8502:127.0.0.1:8502 THEIR_USER@nlp3
```

Then open:

```text
http://127.0.0.1:8502
```
