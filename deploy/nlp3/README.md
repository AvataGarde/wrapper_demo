# nlp3 Dashboard Deployment

These scripts manage the package-first Streamlit dashboard deployed at:

```text
/LOCAL2/thz501/gatekeeper
```

Use them from `nlp3`:

```bash
cd /LOCAL2/thz501/gatekeeper
bash deploy/nlp3/start_dashboard.sh
bash deploy/nlp3/start_readonly_dashboard.sh
bash deploy/nlp3/restart_streamlit.sh
bash deploy/nlp3/start_tunnel.sh
bash deploy/nlp3/restart_tunnel.sh
bash deploy/nlp3/status.sh
```

The owner/write-capable dashboard listens internally on `0.0.0.0:8501`. The
collaborator-safe read-only dashboard listens on `127.0.0.1:8502`.

Direct inbound access to `nlp3:8501` and `ssh1:8501` is currently blocked by
network/firewall policy, so the public review URL is provided by Cloudflare
quick tunnel. The quick tunnel defaults to the read-only dashboard
(`http://127.0.0.1:8502`). The quick-tunnel hostname can change after restart;
read it with:

```bash
bash deploy/nlp3/current_tunnel_url.sh
```

The same URL is saved to:

```text
logs/current_tunnel_url.txt
```

When `start_tunnel.sh` starts a new quick tunnel, it sends the current URL by
email. The default recipients are:

```text
Georgia.Jenkins@liverpool.ac.uk
thz501@liverpool.ac.uk
```

Override the recipients:

```bash
TUNNEL_NOTIFY_EMAILS="person1@example.com person2@example.com" bash deploy/nlp3/restart_tunnel.sh
```

Disable email notification for one start/restart:

```bash
TUNNEL_NOTIFY=0 bash deploy/nlp3/restart_tunnel.sh
```

Send the current URL manually:

```bash
bash deploy/nlp3/notify_tunnel_url.sh --force
```

For production, replace the quick tunnel with an institutional reverse proxy,
an opened firewall port, or a named Cloudflare tunnel under an owned domain.

To intentionally expose the owner/write-capable dashboard instead, override the
tunnel target explicitly:

```bash
TUNNEL_URL=http://127.0.0.1:8501 bash deploy/nlp3/start_tunnel.sh
```

PostgreSQL connection details and the current public table/view list are in:

```text
deploy/nlp3/POSTGRES_CONNECTION.md
deploy/nlp3/postgres_tables.tsv
```

The database is bound to local nlp3 loopback (`127.0.0.1:55432`) and is not
exposed by the public Streamlit URL.

For collaborators with their own nlp3 accounts, prefer the read-only dashboard
on `127.0.0.1:8502` plus SSH local port forwarding. See:

```text
deploy/nlp3/ACCESS_MATRIX.md
deploy/nlp3/SSH_TUNNEL_ACCESS.md
```
