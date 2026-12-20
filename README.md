# Immich (mc) — notes

Same stack as gurga (`/volume1/docker/immich-app/compose.yml`, unchanged copy).
Differences are only in `.env`:

| What            | Where                                   |
|-----------------|-----------------------------------------|
| Photo library   | `/mnt/hd3tb/photos` (external 3 TB USB disk) |
| Postgres data   | `./postgres` (internal disk)            |
| Web UI          | `http://192.168.129.37:2283`            |

LAN access needs no extra rule: iptables already accepts `192.168.128.0/23`
in `INPUT` and `DOCKER-USER` (see `~/ufw-lan-rules.sh`).

## The external volume (`/dev/sdb1`)

- Disk: Seagate Expansion, GPT, one ext4 partition, label `hd3tb`,
  UUID `0e2e6b9a-156f-4eea-b63a-1874d9472a1e`, reserved blocks 0%.
- Mounted via `/etc/fstab` by UUID with `defaults,nofail,x-systemd.device-timeout=10`.
  `nofail` = the host still boots if the disk is unplugged.
- No Samba share: the disk is local-only by decision.
- ext4 has no data checksums: keep a second copy of the photos elsewhere.

### Protection against writing to the internal disk

The **unmounted** mount point `/mnt/hd3tb` carries the immutable flag
(`chattr +i`). If the disk is absent at boot, Docker cannot create or write
`/mnt/hd3tb/photos`, so the Immich containers fail and keep retrying
(`restart: always`) instead of filling the internal disk. Once the disk is
mounted they recover by themselves. The flag has no effect on the mounted disk.

Check: `lsattr -d /mnt/hd3tb` should show `i` while the disk is unmounted.

### Procedures

Unplug / maintenance (fsck, remount, ...):

    cd ~/immich-app && docker compose down
    sudo umount /mnt/hd3tb
    # ... work ...
    sudo mount /mnt/hd3tb
    docker compose up -d

Re-create or rename the mount point (flag must be removed first, disk unmounted):

    sudo chattr -i /mnt/hd3tb
    # change it, then:
    sudo chattr +i /mnt/hd3tb      # only while the disk is NOT mounted

Replacing the disk: new UUID -> update the `/etc/fstab` line, `chattr +i` the
empty mount point again, then restore the photos (including Immich's hidden
`.immich` marker files, otherwise the server refuses to start).

Never run `chattr +i` while the disk is mounted: it would hit the disk's root.

## Secrets

`.env` holds the database password (mode 600). Don't copy it to gurga: each
instance has its own.
