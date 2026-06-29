# nlp3 SSH Tunnel Access

This is the recommended access path when a collaborator has their own nlp3
account but should not use the project owner's Linux account.

## Read-Only Dashboard

Start the read-only dashboard from the project owner's account:

```bash
cd /LOCAL2/thz501/gatekeeper
bash deploy/nlp3/start_readonly_dashboard.sh
curl http://127.0.0.1:8502/_stcore/health
```

The read-only process sets:

```text
LLM_AUDIT_DASHBOARD_READ_ONLY=1
```

In this mode, package browsing, filters, charts, downloads, and annotation CSV
validation remain available. Server-side weekly jobs and `domains.yaml` writes
are blocked in both the UI and backend helper functions.

## Collaborator Command

From the collaborator's local machine:

```bash
ssh -N -L 8502:127.0.0.1:8502 THEIR_USER@nlp3
```

Then open:

```text
http://127.0.0.1:8502
```

If access requires the ssh1 jump host:

```bash
ssh -N -J THEIR_USER@ssh1.csc.liv.ac.uk -L 8502:127.0.0.1:8502 THEIR_USER@nlp3
```

If local port 8502 is already in use, change only the left side:

```bash
ssh -N -L 8510:127.0.0.1:8502 THEIR_USER@nlp3
```

Then open:

```text
http://127.0.0.1:8510
```

## Write-Capable Dashboard

The write-capable owner dashboard remains on port 8501. Do not point
collaborators at port 8501 unless they are trusted to start server-side jobs and
apply domain-registry updates under the project owner's process permissions.

The Cloudflare quick tunnel should also target the read-only dashboard by
default. Use `TUNNEL_URL=http://127.0.0.1:8501` only when the public URL is
intentionally meant to expose owner/write-capable controls.
