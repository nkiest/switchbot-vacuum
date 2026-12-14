# Changelog

## 0.6.0

First release from nkiest/switchbot-vacuum, a fork of cgfm/switchbot-vacuum: 0.5.0 plus the two changes below (cgfm/switchbot-vacuum#3, merged there but not released, and cgfm/switchbot-vacuum#2, still open there).

- Add the `get_last_route` response service: the S10's last completed route as a list of points in the map frame, with the values needed to place them on the map image. The points are kept out of entity state.
- Map two S10 work statuses that reported `unknown`: standby (1) is now `idle` and a pause on the way back to the dock (32) is now `paused`.
- An S10 status reply without a work status now reads as unknown instead of falling back to status 1 (which would now mean idle).

## 0.5.0

First release of the maintained cgfm fork.

- Merge the current-HA vacuum battery migration and expose a dedicated battery sensor.
- Renew S10 AWS map credentials using the app policy endpoint, keep SDK/TLS initialization off the event loop, persist discovered rooms, and retain the cache on failures.
- Preserve upstream K10+ controls, button/select platforms and privacy fixes.
- Add the authenticated S10 map image, last completed cleaning route and a timestamped last-received pose marker during active tasks.
- Reject overlays for another map and expire stale pose reports; no claim of live docked-position support.
- Use generic entity naming and retain entity unique IDs; include no personal floorplans, credentials, device identifiers or dashboards.
- Update stale test mocks/status expectations to match existing runtime behavior. Full suite: 162 passed on Home Assistant 2026.10.4 / Python 3.14.7 (plus 48 unittest subtests).
