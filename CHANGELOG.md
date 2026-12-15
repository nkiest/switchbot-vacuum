# Changelog

## 0.7.1

- The device page now shows the robot's new firmware version after an update. The version was set only when the integration loaded, so it kept the old one until a reload or restart. The integration now updates the device registry whenever the reported firmware changes, whichever entities are enabled.
- Diagnostics now shows S10 firmware versions such as `1.1.062.260319`, which end in a 6-digit build number the version rule did not accept (they showed as `<str>`). Exactly 6 digits are accepted there, after exactly three short parts.
- The integration now polls the robot even when all of its entities are disabled (the firmware sync is a coordinator listener). Disable the config entry to stop polling.

## 0.7.0

- Add an S10 `last_job` sensor and a `last_job_failed` problem sensor. They read the app's cleaning history, which records why a job ended (`result`, error codes); the live error code (property 1019) did not change when the robot got stuck. Four report codes are named from the app's text: 2006, 2034, 3002, 3019.
- Add a diagnostics download: robot status, the last job and the newest 20 cleaning reports, with the login, names, MAC address, rooms, map and positions left out.
- The cleaning history is read about every 90 seconds even before the map loads (it was only read with a map).
- The live error table (property 1019) is unchanged: its names for 2003 and 2006 differ from what the app shows for the same codes in a report, but nothing shows the two tables share codes.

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
