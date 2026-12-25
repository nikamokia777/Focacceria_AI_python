# Putting the app on the DigitalOcean server

You do this once. After that, each new version goes to the server with one click: **Actions → Deploy → Run workflow** in GitHub.

Below, `app.example.ge` stands for your subdomain and `203.0.113.10` for the droplet's IP address. Use your own values instead.

## 1. Create the droplet (this costs money: $24 a month, plus $4.80 for weekly backups)

In DigitalOcean, choose **Create → Droplets**:

| Setting | Choose |
|---|---|
| Region | Frankfurt, **FRA1** |
| Image | **Ubuntu 24.04 (LTS) x64** |
| Size | Basic → Regular → **2 vCPU / 4 GB / 80 GB SSD** ($24/mo) |
| Backups | **Weekly** |
| Authentication | **SSH Key** (not a password). To make a key on your PC, run `ssh-keygen -t ed25519` in PowerShell and paste the contents of `C:\Users\Pc\.ssh\id_ed25519.pub` |
| Monitoring | on (free) |
| Hostname | `focacceria` |

Why this size: the app, PostgreSQL and Caddy together use about 1 GB of memory. 4 GB leaves room for the nightly copy, updates and later growth. 2 CPUs keep the site quick while the timers (bank, waybills, Gmail) run. If it is ever too small, **Resize** grows the droplet in a few minutes.

## 2. Point the subdomain at the droplet

Where you bought the domain, open its DNS settings and add one record:

| Type | Name | Value | TTL |
|---|---|---|---|
| A | `app` (the part before your domain) | the droplet's IP | 3600 |

## 3. Prepare the server (once)

Run these in PowerShell on your PC, one block at a time.

```powershell
ssh root@203.0.113.10
```

The rest runs on the server:

```bash
# updates, Docker, firewall
apt update && apt -y upgrade
curl -fsSL https://get.docker.com | sh
ufw allow OpenSSH && ufw allow 80/tcp && ufw allow 443/tcp && ufw allow 443/udp && ufw --force enable

# a user for deployments (not root)
adduser --disabled-password --gecos "" deploy
usermod -aG docker deploy
install -d -m 700 -o deploy -g deploy /home/deploy/.ssh
cp /root/.ssh/authorized_keys /home/deploy/.ssh/ && chown deploy:deploy /home/deploy/.ssh/authorized_keys

# the app's folder
install -d -o deploy -g deploy /opt/focacceria /opt/focacceria/backups
```

The database port is only opened on `127.0.0.1` inside the server, so it can never be reached from the internet. pgAdmin gets to it through SSH (step 7).

## 4. The server's settings file (`.env`)

Still on the server, as the `deploy` user:

```bash
su - deploy
nano /opt/focacceria/.env
```

Paste your local `.env` (the same values as the Cloudflare secrets), then add or change these lines:

```
IMAGE_REPO=ghcr.io/nikamokia777/focacceria_ai_python
SITE_ADDRESS=foca.ge, www.foca.ge
PUBLIC_URL=https://foca.ge
POSTGRES_PASSWORD=<a long new password, used only here>
RUN_JOBS=false
```

Save with Ctrl+O, Enter, Ctrl+X. Then:

```bash
chmod 600 /opt/focacceria/.env
```

`GROUP_CHAT_ID` must be filled in: the bot works only in that group. `TELEGRAM_STAFF_IDS` is optional (people who may write to the bot privately).

The Gemini key must belong to a Google project with billing on (the paid tier): data sent with a free key may be used to improve Google's products.

Keep `RUN_JOBS=false` until the switch-over from Cloudflare. Otherwise both sites would write to Telegram, Gmail and the bank at the same time.

## 5. Let GitHub reach the server

On your PC, make a key that is used only by GitHub:

```powershell
ssh-keygen -t ed25519 -f $HOME\.ssh\focacceria_deploy -N '""' -C github-deploy
```

```powershell
type $HOME\.ssh\focacceria_deploy.pub | ssh deploy@203.0.113.10 "cat >> ~/.ssh/authorized_keys"
```

```powershell
ssh-keyscan -t ed25519 203.0.113.10
```

In GitHub, go to **Focacceria_AI_python → Settings → Secrets and variables → Actions → New repository secret** and add:

| Name | Value |
|---|---|
| `DEPLOY_HOST` | the droplet's IP |
| `DEPLOY_USER` | `deploy` |
| `DEPLOY_SSH_KEY` | everything in `C:\Users\Pc\.ssh\focacceria_deploy` (the file **without** .pub) |
| `DEPLOY_KNOWN_HOSTS` | the line `ssh-keyscan` printed |

No other secrets go to GitHub. The app's own secrets stay in the server's `.env`.

## 6. First deploy

1. Push to `main`. The **CI** workflow checks the code, runs the tests and builds the two images. This takes about 5 minutes.
2. Open **Actions → Deploy → Run workflow → Run workflow**. That click is the approval.
3. The workflow then:
   - copies `deploy/docker-compose.prod.yml` to the server;
   - pulls the new images and starts them (database upgrades run on their own);
   - checks that `https://app.example.ge/api/health` answers.
4. The https certificate is fetched automatically on the first visit. If it fails, check that the DNS record from step 2 already points at the droplet.

To go back to an older version, run **Deploy** again and put that commit's ID in "Commit to deploy".

> **About "Approve":** on a free private GitHub repository, the approval is this manual "Run workflow" button. With GitHub Pro ($4/month) you could instead get an approval button on every new version (Settings → Environments → required reviewers). Ask Claude to switch if you want that.

## 7. pgAdmin on your PC → the server's database (SSH tunnel)

In pgAdmin choose **Register → Server**:

- **General**: Name `Focacceria (server)`
- **Connection**: Host `127.0.0.1`, Port `5432`, Maintenance database `focacceria`, Username `focacceria`, Password = `POSTGRES_PASSWORD` from the server's `.env`
- **SSH Tunnel**: Use SSH tunneling **on**, Tunnel host = the droplet's IP, Port `22`, Username `deploy`, Authentication **Identity file** → `C:\Users\Pc\.ssh\id_ed25519`

For the database on this PC (Docker), register a second server: Host `localhost`, Port `5434`, user and database `focacceria`, password `focacceria` (or your local `POSTGRES_PASSWORD`). Port 5432 on your PC stays your installed PostgreSQL 18.

## 8. Backups

- **Every night at 03:00** the `backup` container saves a copy of the database to `/opt/focacceria/backups`. It keeps the last 14 copies.
- **Every week** DigitalOcean saves a copy of the whole droplet.
- To copy the newest backup to your PC:

  ```powershell
  scp "deploy@203.0.113.10:/opt/focacceria/backups/*.dump" $HOME\Downloads\
  ```

- To restore a backup, in pgAdmin right-click the database → **Restore…** and choose the `.dump` file. Ask Claude first: a restore replaces the data.

## Everyday commands on the server

```bash
cd /opt/focacceria
export IMAGE_TAG=$(cat deployed-version)                # the live version (needed by every compose command)
docker compose -f docker-compose.prod.yml ps            # what runs
docker compose -f docker-compose.prod.yml logs -f backend   # what the app does
cat deployed-version                                    # which commit is live
```
