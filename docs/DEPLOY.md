# Putting AstroIdentify on the internet

This guide takes you from nothing to a public HTTPS site. The usual setup is Docker Compose on
one Linux machine. [astroidentify.space](https://astroidentify.space) runs this way.

```text
visitor ──HTTPS──> Caddy ──> astroidentify serve ──> one worker process per analysis ──> solve-field
                                                          └──HTTPS──> Gaia archive, SIMBAD
```

Everything runs on one machine: the site, the API and the analysis. A static host such as Vercel
can serve the pages but can't run an analysis, which needs Astrometry.net, about 0.9 GB of index
files and minutes of CPU time.

## What the machine needs

| | Minimum | Why |
| --- | --- | --- |
| Memory | 4 GB | A 5-megapixel image peaks at about 0.8 GB, a 24-megapixel one at about 1.7 GB before solving |
| CPU | 2 cores, x86-64 or ARM | One analysis runs at a time; more cores don't add more at once |
| Disk | 40 GB | About 3 GB for the image (more while building), and about 80 MB per 5-megapixel job for 24 hours |
| Network | Outbound HTTPS | Gaia archive and SIMBAD |

Measured with the container limited to 2 cores and 3 GB: an M57 image (2560×1920) took 64 s from
upload to result. On the live site (a rented server with 4 cores and 8 GB), a test image takes
about 2 minutes.

Uploads are refused with a clear message when less than 1 GB of disk is free.

## 1. Get a machine

Any of these works with the steps below.

- **Oracle Cloud Always Free** (no monthly cost): an Ampere A1 (ARM) instance with Ubuntu, 2 cores
  and 12 GB. It needs a payment card to sign up, free capacity is often sold out, and Oracle can
  reclaim instances that stay idle for 7 days.
- **A small rented server** with Ubuntu, 2 cores, 4 GB and 40 GB of disk, such as Contabo's Cloud VPS
  (used for the live site), OVHcloud's VPS-1 or Hetzner's CX23. Cheap plans are sometimes sold out.
- **A computer at home** through Cloudflare Tunnel (step 3b). The site is only up while the
  computer is, and strangers' files are processed on it.

Check the provider's own page for current prices and limits.

Open TCP ports 80 and 443 (and UDP 443, optional) in the provider's firewall. Oracle's Ubuntu
images also block them on the machine itself:

```bash
sudo iptables -I INPUT -p tcp -m multiport --dports 80,443 -j ACCEPT
sudo netfilter-persistent save
```

Before going public, secure a rented server:

1. Log in with an SSH key, and back up the private key.
2. Once the key works, turn off password logins. Create
   `/etc/ssh/sshd_config.d/00-keys-only.conf` with the lines below, run
   `sudo sshd -t && sudo systemctl reload ssh`, and test a **second** login before closing the first.

   ```text
   PasswordAuthentication no
   KbdInteractiveAuthentication no
   PermitRootLogin prohibit-password
   ```
3. Install the system updates and restart.

## 2. Get a host name

Point an **A record** at the machine's IPv4 address. A free subdomain (for example from DuckDNS)
works as well as a bought domain. Don't add an AAAA (IPv6) record: with Docker's default network,
all IPv6 visitors would share one address and one set of limits.

**Moving a domain from another host** (such as Vercel): test the new server first (below), then
replace the old records for both the bare domain and `www`. Keep both names working, because
browsers remember the old host's redirect between them. Start Caddy with the real `SITE_ADDRESS` only
once the names point at the new machine, or it can't get certificates. Afterwards, remove the domain
from the old host.

## 3. Start the site

Install [Docker Engine](https://docs.docker.com/engine/install/) with the Compose plugin, then:

```bash
git clone https://github.com/Adrit-3001/AstroIdentify.git
cd AstroIdentify
cp .env.example .env
nano .env                       # set SITE_ADDRESS=astro.example.com
docker compose up -d --build    # the first build downloads about 1.5 GB
```

To answer on `www` too, add an A record for it and list both names:
`SITE_ADDRESS=astro.example.com, www.astro.example.com`.

Caddy gets the HTTPS certificate by itself and renews it. The host name must already point at the
machine.

To test the site before it is public, leave `SITE_ADDRESS` empty and set
`HTTP_PORT=127.0.0.1:8080` and `HTTPS_PORT=127.0.0.1:8443` in `.env`. Then only the machine itself can
open it. From your computer, `ssh -L 8080:127.0.0.1:8080 <server>` makes it available at
<http://127.0.0.1:8080/>. To go live, undo the port lines, set `SITE_ADDRESS` and run
`docker compose up -d`.

### 3b. From a computer at home: Cloudflare Tunnel

No open ports and no fixed address needed, but the domain must use Cloudflare's name servers. In
the Cloudflare dashboard create a tunnel, add a public host name whose service is
`http://caddy:80`, and copy the tunnel's token. In `.env`, leave `SITE_ADDRESS` empty and set
`TUNNEL_TOKEN`, then:

```bash
docker compose --profile tunnel up -d --build
```

## 4. Check it before telling anyone

```bash
python3 scripts/smoke_test_site.py https://astro.example.com my-telescope-image.jpg
```

This checks the pages, that developer files are hidden, `/healthz`, and one complete analysis of a
real image. Then:

- [ ] Open the site on a phone and upload an image there.
- [ ] A third upload while two are unfinished is refused with "You already have 2 images…".
- [ ] If the site isn't at astroidentify.space, change the address at `SITE URL` in
      `web/index.html` and `web/analyze.html` (used by link previews and search engines).
- [ ] Read `web/privacy.html` and make sure it is still true for your setup.
- [ ] Point a free uptime monitor at `https://astro.example.com/healthz`.

## Running it

| Task | Command |
| --- | --- |
| Update to the newest version | see [Updating](#updating) |
| Logs | `docker compose logs -f app` |
| Health | `curl https://astro.example.com/healthz` (200 when images can be analysed, else 503) |
| One job's log | `docker compose exec app cat /data/jobs/<job id>/worker.log` |
| Stop | `docker compose down` (add `-v` to also delete jobs, the catalogue cache and certificates) |
| Free old build files | `docker image prune` |

### Updating

Merging into `main` doesn't change a running site. On the server, in the repository's directory:

```bash
git pull --ff-only
docker compose build
curl https://astro.example.com/healthz    # wait until "waiting" and "running" are both 0
docker compose up -d
docker compose up -d --force-recreate --no-deps caddy
```

The site is down for a few seconds, and an analysis in progress is marked failed. The last command is
needed when `deploy/Caddyfile` changed: Docker doesn't notice that by itself. Then run the check from
step 4 again.

### Good to know

- **System updates:** Ubuntu installs security updates by itself, but some need a restart (the file
  `/var/run/reboot-required` then exists). The site starts again by itself afterwards.
- **Bots** find a new site within minutes and try many addresses. 404 and 400 lines in the log are
  normal.
- **Proxy connections:** `deploy/Caddyfile` turns off connection reuse between Caddy and the app
  (`keepalive off`). Keep that, also with another proxy: it is a second safeguard against one
  visitor's request being mixed into another's.
- **Backups:** none needed. Jobs expire after 24 hours and the catalogue cache rebuilds itself.
- **Catalogue cache:** it is never trimmed. If it gets large, empty it with
  `docker compose exec app sh -c 'rm -rf /data/cache/*'`.
- **Settings:** the limits are listed in `.env.example`. Every `astroidentify serve` option also has
  an `ASTROIDENTIFY_…` variable (`astroidentify serve --help`).
- **Large images:** an analysis that needs more than `APP_MEMORY` is stopped and reported as failed.
  The site stays up.

### Index files

The image includes the Tycho-2 (scales 07–19) and 2MASS (06–19) index files, for fields of about
0.3° and wider. To keep them outside the image, for example to add narrower scales, set
`INDEXES=none` and `INDEX_DIR=/path/to/index/files` in `.env` and rebuild. The image then shrinks
by about 0.9 GB, and that directory must hold every index file you want to use.

### Python package versions

`deploy/constraints.txt` pins what the image installs. To update it, install the dependencies from
`pyproject.toml` in a clean `ubuntu:26.04` container, run `pip freeze`, and test the new image.

## Without Docker

On Ubuntu 26.04 with `astrometry.net` and its index packages, Caddy and `python3-venv` installed:

```bash
sudo git clone https://github.com/Adrit-3001/AstroIdentify.git /opt/astroidentify
sudo python3 -m venv /opt/astroidentify/.venv
sudo /opt/astroidentify/.venv/bin/pip install -c /opt/astroidentify/deploy/constraints.txt /opt/astroidentify
sudo useradd --system astroidentify
sudo cp /opt/astroidentify/deploy/astroidentify.service /etc/systemd/system/
sudo cp /opt/astroidentify/deploy/Caddyfile /etc/caddy/Caddyfile
sudo sed -i 's/{$SITE_ADDRESS::80}/astro.example.com/' /etc/caddy/Caddyfile
sudo systemctl daemon-reload
sudo systemctl enable --now astroidentify
sudo systemctl reload caddy
```

Extra settings go in `/etc/astroidentify.env`, one `NAME=value` per line. This route has had less
testing than Docker.

## Adding machine learning later

Nothing in the site depends on a model today. The parts that keep that option open:

- **Steps are separate commands** that read the earlier steps' saved files and write their own. A
  verification step would read the image, objects and evidence, and write its own output directory.
  It must not change what earlier steps saved.
- **The browser takes the list of steps from the server** (`/api/config`), so a new step shows up in
  the progress list without page changes.
- **Analyses run in a separate process**, so a model's libraries never load into the web server.
- **Heavy libraries stay optional:** put them in an `ml` dependency group in `pyproject.toml` and
  build with `EXTRAS=ml` in `.env`. The normal image stays small.
