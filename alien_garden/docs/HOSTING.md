# Hosting the tank

Date: 2026-07-27

What it takes to put a continuously running world on a public address, and the
one number that decides the architecture.

## The number

A 512x512 two-channel frame with its trait plane is 768 KB raw. gzip takes that
to **83 KB on the wire**, a factor of 8.7, because quantised matter fields are
smooth and highly redundant.

At the default 8 frames per second that is 0.67 MB/s for a single viewer, or
about 1.7 TB a month watched continuously. Served naively, per viewer:

| viewers | origin egress, GB/day |
|---|---|
| 1 | 58 |
| 10 | 576 |
| 100 | 5,764 |
| 1,000 | 57,644 |

A tank that falls over precisely when people show up is not hosted.

## Why a cache fixes it completely

Every viewer watching live wants the *same frame* within a second of every other
viewer. Frames are numbered and immutable: frame 683 is the same bytes forever.
So the origin only has to produce each frame once, no matter how many people are
watching.

| viewers | origin egress behind a shared cache, GB/day |
|---|---|
| 1 | 58 |
| 1,000 | 58 |

Origin egress is flat. Audience size stops being an infrastructure question.

This needed one change. The server already had an immutable route,
`/frames/<seq>.bin`, serving `public, max-age=31536000, immutable`, and the
client was not using it: it fetched `/api/frame?seq=N`, which is `no-store` and
uncacheable by design. Pointing the client at the numbered route moved 98
percent of frame traffic onto the cacheable path. Measured on a live page: 126
requests to `/frames/`, 2 to `/api/frame`.

The two routes return byte-identical payloads and matching 409s for both expired
and not-yet-produced frames, so the client's catch-up path is unaffected.

## The cache contract

| route | Cache-Control | why |
|---|---|---|
| `/frames/<seq>.bin` | `public, max-age=31536000, immutable` | a numbered frame never changes |
| `/api/state` | `public, max-age=1` | identical for every viewer; a one-second-old age counter is imperceptible |
| `/api/frame` | `no-store` | means "whatever is newest", so it must reach the tank; a viewer needs it once, on arrival |

A cache in front must be allowed to serve `/frames/` and `/api/state` from
storage. Nothing else needs configuring: the headers carry the whole policy.

## What the origin actually costs

The origin serves only what is requested, so an unwatched tank costs nothing
beyond its own CPU. With a viewer, and with a cache absorbing the crowd, it is
about 58 GB/day of egress and one core of compute at 512x512.

Halving `publish_fps` to 4 halves the egress. The renderer interpolates between
frames, so this may be invisible; it has not been tested and is the obvious
first lever if bandwidth is tight.

## Running it

The tank persists itself, so it can be restarted freely:

```
python -m alien_garden.tank \
  --host 0.0.0.0 --port 8770 \
  --stock configs/tank_stock_forms_v1.json \
  --state-dir /var/lib/alien-garden
```

Under a service manager, SIGTERM is handled: a planned restart saves the world
first and resumes at the exact step. The state directory must be writable and
must survive deploys, since it holds the world.

Nothing in the tank terminates TLS or serves a domain. Put a reverse proxy in
front and let the cache honour the headers above.

## The live deployment

`garden.wolfie.gg`, on the Hostinger VPS.

| Piece | Where |
|---|---|
| Checkout | `/srv/vps-jobs/alien-garden/repo` |
| World and journal | `/srv/vps-data/alien-garden` |
| Service | `alien-garden.service`, systemd, `User=wolfie` |
| Reverse proxy | Caddy in Docker, `/srv/agent-webhook-hub/Caddyfile` |

The service runs the tank directly rather than through Docker, which departs
from the sibling apps on this host. Those wrap `docker run` in a unit; this one
builds a Rust extension against the project venv, and a container would add a
multi-stage build for no supervision benefit, since systemd is the supervisor
either way.

Verified in place: a `systemctl restart` resumes the same world at the same
step with nothing lost, and the snapshot lands at 6.3 MB.

The VPS runs the world at about **8.6 steps/s** against 34.6 on an M4 Pro, at
141 percent CPU. Roughly four times slower for this FFT-bound work, which is
expected and does not matter much: 8.6 steps/s is still three quarters of a
million steps a day, and nobody watches a tank for hours. It does mean the
world advances about one step per published frame, so `publish_fps` is the
first thing to lower if the frames turn out to be near-identical.

### Cloudflare

Two settings, and the cache depends on the second:

1. An A record for `garden.wolfie.gg` to the VPS, **proxied**. Some sites on
   this zone are proxied and some are not; an unproxied record works but gives
   up the shared cache, which is the entire reason the frame route exists.
2. A cache rule for `/frames/*`, eligible for cache, respecting origin TTL.
   Cloudflare decides default cacheability by file extension and `.bin` is not
   on that list, so without this rule the immutable header is ignored and every
   viewer's frames come from the origin.

Caddy obtains its own certificate and will keep failing the ACME challenge with
NXDOMAIN until the record exists. Nothing else is waiting on it.
