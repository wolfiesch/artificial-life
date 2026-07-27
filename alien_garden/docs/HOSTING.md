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
