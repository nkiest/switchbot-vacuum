# SwitchBot Vacuum for Home Assistant

> **Maintained fork:** This repository is [nkiest/switchbot-vacuum](https://github.com/nkiest/switchbot-vacuum), a fork of [cgfm/switchbot-vacuum](https://github.com/cgfm/switchbot-vacuum), which is based on [jaco/switchbot-vacuum](https://github.com/jaco/switchbot-vacuum). It carries cgfm's work plus changes not yet released there (see the changelog). Install this fork in HACS to receive its releases. It includes the current-HA battery migration, S10 room-cache/credential repairs, and S10 map/route/position features.
>
> Version 0.7.0 adds an S10 last-job sensor, a failed-job problem sensor and a diagnostics download; 0.6.0 added the `get_last_route` service and two S10 work statuses; version 0.5.0 was tested with Home Assistant 2026.10.4 and Python 3.14. Historical routes are supported; the position marker represents the last received pose during active tasks, not a guaranteed live position while docked. No account data, floorplans, robot identifiers or personal dashboards are included.

Custom [HACS](https://hacs.xyz/) integration for SwitchBot robot vacuums (S10 and compatible models) in Home Assistant.

## Why this exists

The official [SwitchBot Cloud integration](https://www.home-assistant.io/integrations/switchbot_cloud/#vacuums) provides basic vacuum controls. This custom integration uses internal cloud APIs, reverse-engineered from the mobile app, to add room-specific cleaning and automatic room name discovery.

## Features

- **Vacuum entity** with full state reporting (cleaning, docked, paused, returning, idle)
- **Error detection (S10)** — an error sensor with specific error types and a problem binary sensor for automations. K10+ error reporting is not implemented; see the model support table below.
- **Failed jobs (S10)** — a last-job sensor and a `last_job_failed` problem sensor from the app's cleaning history, which records a stuck robot that the live error code does not show
- **Room sensor entities** — one per room discovered from the vacuum's map
- **Room-aware cleaning** — clean specific rooms by name or ID. S10 supports mode, suction, water level, passes, and order; K10+ EU supports vacuum/mop mode, suction, passes, and order. K10+ uses a disposable wipe with no water tank or pump.
- **Automatic room discovery** — room names are downloaded from the vacuum's cloud map every 24 hours
- **Multi-device support** — if your account has multiple SwitchBot vacuums, the config flow lets you pick which one to add
- **Force refresh service** — manually re-download room data and device status on demand

## Model support

Available features depend on the vacuum model and region.

| Capability | S10 | K10+ (EU) |
|------------|-----|-----------|
| Account email/password setup and device selection | Supported | Supported; no manual token capture required |
| Vacuum activity and battery | Supported | Supported |
| Specific error types and problem detection | Supported | Not implemented; do not rely on these sensors for K10+ fault automations |
| Room sensors with names from the map | Supported | Supported |
| `clean_rooms` by name or ID | Supported | Supported |
| Room command mode and suction overrides | Supported | Vacuum or mop; four suction levels |
| Water output | Supported | Not applicable: disposable wipe, no water tank or pump |
| Empty dustbin button | — | Supported while docked |
| Cleaning mode select | — | Vacuum/mop; selecting a mode does not start cleaning |
| Room command passes and order | Supported | One or two passes; optional room order |
| Automatic map refresh every 24 hours | Supported | Supported |
| Multiple vacuums on one account | Supported | Supported |
| `force_refresh` for status and rooms | Supported | Supported |
| `get_last_route` response with the route's points | Supported | Not available |

K10+ room cleaning is currently limited to the EU region. K10+ Pro room cleaning is not supported.

### Tested setup

K10+ support was tested with a **SwitchBot Mini Robot Vacuum K10+ (EU)** in **Home Assistant Container (Docker) 2026.10.1**. The installation included the battery compatibility patch now integrated in this fork.

Verified through Home Assistant: email/password login and reauthentication after a password change, room discovery, device status and battery, starting a selected room with one pass, pausing, changing suction from max to quiet, quiet room cleaning, and emptying the dustbin.

Mop mode, two passes, multi-room cleaning order, multiple physical vacuums, and long-running automatic refresh have not yet been verified on hardware. Other K10+ regions and K10+ Pro have not been tested.

## Installation

### HACS (recommended)

1. Open HACS in Home Assistant
2. Click the three dots menu → **Custom repositories**
3. Add `https://github.com/nkiest/switchbot-vacuum` with category **Integration**
4. Search for "SwitchBot Vacuum" and install
5. Restart Home Assistant

Switching from cgfm/switchbot-vacuum: Home Assistant's Marketplace (2026.11 and later) won't install this repository while cgfm's copy owns the `switchbot_vacuum` folder, and won't uninstall cgfm's copy while the integration has a config entry. A switch therefore means:

1. Note the integration's options and its devices' and entities' areas, names and labels, and any automations or cards that use them.
2. Delete the SwitchBot Vacuum entry under Settings → Devices & services. This removes its devices and entities from Home Assistant.
3. Uninstall cgfm/switchbot-vacuum in the Marketplace, add `https://github.com/nkiest/switchbot-vacuum` as a custom repository and install it.
4. Restart Home Assistant, then add the integration again (your SwitchBot login).

Re-adding recreates the devices and entities, usually with the same entity IDs, but areas, names, labels, options and device-based automations need redoing. Switching on older HACS (before 2026.11) has not been tested. If you'd rather not redo this, staying on cgfm/switchbot-vacuum is fine.

### Manual

Copy `custom_components/switchbot_vacuum/` to your Home Assistant `config/custom_components/` directory and restart.

## Configuration

1. Go to **Settings → Devices & Services → Add Integration**
2. Search for **SwitchBot Vacuum**
3. Enter your SwitchBot account email and password
4. If multiple vacuums are found, select the one to add

You can add the integration multiple times for multiple vacuums.

If you change your SwitchBot password, open the integration entry menu and select **Reconfigure** to enter the current password. Authentication failures also offer a reauthentication form. Both flows keep the existing device and entities, and check that the same vacuum is still present in the account.

## Screenshots

| Device & room entities | Clean rooms service | Room sensor detail |
|---|---|---|
| ![Device entities](screenshots/device-entities.png) | ![Clean rooms service](screenshots/clean-rooms-service.png) | ![Room sensor detail](screenshots/room-sensor-detail.png) |

## Entities

### Vacuum

The main entity (`vacuum.switchbot_vacuum`) provides:

| Feature | Description |
|---------|-------------|
| **State** | idle, cleaning, docked, paused, returning |
| **Battery** | A separate battery sensor on the same device |
| **Fan speed** | quiet, standard, strong, max |
| **Start** | Start full cleaning |
| **Stop / Pause** | Stop or pause current cleaning |
| **Return to base** | Send vacuum to charging station |

#### Extra attributes

The vacuum entity exposes additional attributes you can use in automations and templates. Water and cleaning-summary attributes below describe S10. K10+ exposes the actual `clean_type` (`sweep` or `mop`), `mopping_pad_installed`, rooms and a default pass count, not the last room command's pass count:

| Attribute | Example | Description |
|-----------|---------|-------------|
| `water_level` | `1` | Current water output level (1–3) |
| `clean_type` | `sweep_mop` | Current mode: `sweep`, `mop`, or `sweep_mop` |
| `times` | `1` | Number of cleaning passes |
| `last_clean_area` | `45` | Area cleaned in last session (m²) |
| `last_clean_time` | `30` | Duration of last session (minutes) |
| `rooms` | `{"ROOM_013": "Kitchen", ...}` | All known rooms with IDs and names |

**Reading attributes in templates:**

```yaml
# Get battery level
{{ states('sensor.your_vacuum_battery') }}  {# Replace with your actual battery entity ID #}

# Get current clean type
{{ state_attr('vacuum.switchbot_vacuum', 'clean_type') }}

# Get last cleaned area
{{ state_attr('vacuum.switchbot_vacuum', 'last_clean_area') }} m²

# List all room names
{% for id, name in state_attr('vacuum.switchbot_vacuum', 'rooms').items() %}
  {{ name }} ({{ id }})
{% endfor %}
```

### Error & problem detection

| Entity | Type | Description |
|--------|------|-------------|
| `binary_sensor.*.problem` | Problem | ON when any error is active — simplest automation trigger |
| `sensor.*.error` | Sensor | Current error type as a string (e.g. `stuck`, `clean_water_tank_empty`) or `none` |

The following mappings apply to S10. K10+ currently supplies a fixed zero error code, so its error/problem entities do not provide reliable fault detection.

The S10 error sensor state is one of:

| State | Error code | Description |
|-------|-----------|-------------|
| `none` | 0 | No error |
| `stuck` | 2000 | Robot is stuck |
| `wheel_stuck` | 2001 | Wheel stuck or suspended |
| `side_brush_stuck` | 2002 | Side brush tangled |
| `main_brush_stuck` | 2003 | Main brush/roller tangled |
| `bumper_stuck` | 2004 | Bumper stuck — check for debris |
| `dust_bin_missing` | 2005 | Dust bin not installed |
| `filter_clogged` | 2006 | Filter needs cleaning |
| `cliff_sensor_error` | 2007 | Cliff/drop sensor error |
| `low_battery` | 2008 | Battery too low to continue |
| `charging_error` | 2009 | Cannot charge — check dock contacts |
| `internal_error` | 2010 | Internal system error |
| `laser_sensor_error` | 2011 | LDS/laser sensor error |
| `path_blocked` | 2012 | Navigation error — cannot find path |
| `clean_water_tank_empty` | 2728 | Clean water tank empty |
| `dirty_water_tank_full` | 2739 | Dirty water tank full |
| `dirty_water_tank_removed` | 2740 | Dirty water tank removed |
| `fault` | — | Work status is fault but no specific error code |
| `error_XXXX` | XXXX | Unknown code (logged as warning for discovery) |

Both entities expose `error_code` (raw integer) and `error_type`/`error_description` as extra attributes.

On the one S10 these were developed with, property 1019 read 6 in every state for weeks (docked, cleaning, and twice while stuck), so there `problem` stayed on and `error` never changed when the robot got stuck. If yours behaves the same, the last-job entities below catch those cases.

### Last job (S10)

The SwitchBot app's Cleaning History stores how every job ended. The integration reads the newest 20 entries about every 90 seconds (the same request it makes for the last route).

| Entity | Type | Description |
|--------|------|-------------|
| `sensor.*.last_job` | Sensor | How the newest job ended: the cloud's `result`, such as `success`, `fail`, `fault_timeout`, `check_fail` or `button_recharge` |
| `binary_sensor.*.last_job_failed` | Problem | ON when a job's result has the word `fail`, `failed`, `failure` or `fault` (not `no_fault`): the newest job, or one that failed before a newer job between two reads. OFF once a read brings new jobs and none failed |

Attributes of `last_job`: `failed`, `action`, `source`, `started`, `duration_s`, `clean_time_s`, `area_m2`, `error_codes`, `errors` (names), `messages` (the app's text, for known codes) and `error_history` (code and seconds into the job; positions are left out). `last_job_failed` carries `result`, `started`, `errors` and `messages` of the failed job. After a restart only the newest job counts, so a failure followed by another job while Home Assistant was down is not flagged.

A job's entry appears when the robot goes to standby afterwards. On the robot this was developed with, that was at once when it gave up on the way home, and about 10 minutes later in one stuck-brush case. A manual stop can carry an error code, so the problem sensor goes by the result, not the codes.

Codes seen in job reports, named from the app's text for the same job (other codes show as `code_XXXX`):

| Name | Code | App text |
|------|------|----------|
| `brush_tangled` | 2006 | Anti-Tangle Brush may be tangled with debris |
| `dock_failed` | 2034 | Failed to dock Auto-empty Station |
| `area_unreachable` | 3002 | Cannot reach the designated area |
| `station_area_unreachable` | 3019 | Unable to access the area where the Auto-empty Station is located |

2003 appeared in the error history of jobs where the app said "Robot suspended … move it to a new position", and together with 2008 when a recharge was refused ("Device error detected"); neither is named until a report pins it down.

### Diagnostics

Settings → Devices & services → SwitchBot Vacuum → ⋮ → Download diagnostics gives the robot's status, the last job and the newest 20 cleaning reports. The file is meant for bug reports, so it leaves out the login, the robot's names (the entry title and its device names), the MAC address, room names, map, positions and times of day (jobs carry their date only). It does show the names of the config entry's fields, the map's state flags and firmware version. In the reports, a field is shown only if its name is made of common field words; its value only if it is a small number, a code of up to four digits, a duration, or, under fields such as `result` or `msg`, text made only of fault words (place words like room, main or station never count). Everything else is replaced by a placeholder such as `<hidden>` or `<str>`, and unknown fields are counted, not named. Read it before you post it.

### Room sensors

Each room discovered from the vacuum's map gets a sensor entity (e.g. `sensor.kitchen`, `sensor.bedroom`). The sensor value is the room name, and the `room_id` attribute contains the internal ID (S10: e.g. `ROOM_013`; K10+: e.g. `room1`).

```yaml
# Get room ID for use in clean_rooms service
{{ state_attr('sensor.kitchen', 'room_id') }}
```

## Services

### `switchbot_vacuum.clean_rooms`

Clean specific rooms by name or ID. The example and mode/suction/water defaults below apply to S10. For K10+ EU, the same service also accepts `mode` (`sweep` or `mop`) and `fan_level` (1–4), as shown in the K10+ section. Water settings and simultaneous sweep/mop do not apply to this hardware.

```yaml
service: switchbot_vacuum.clean_rooms
target:
  entity_id: vacuum.switchbot_vacuum
data:
  rooms:
    - "Kitchen"
    - "Bedroom"
    - "ROOM_003"
  mode: "mop"
  fan_level: 2
  water_level: 2
  times: 1
  force_order: true
```

| Parameter | Required | Default | Values |
|-----------|----------|---------|--------|
| `rooms` | yes | — | List of room names or IDs (can mix) |
| `mode` | no | S10: `sweep_mop`; K10+: current mode | `sweep`, `mop`; `sweep_mop` is S10 only |
| `fan_level` | no | S10: `1`; K10+: each room's app setting | 1 (quiet), 2 (standard), 3 (strong), 4 (max) |
| `water_level` | no | S10: `1` | S10 only: 1 (low), 2 (medium), 3 (high); omit for K10+ |
| `times` | no | `1` | 1 or 2 passes |
| `force_order` | no | `true` | Clean rooms in the specified order |

### `switchbot_vacuum.force_refresh`

Force an immediate refresh of device status and room data from the vacuum's cloud map.

```yaml
service: switchbot_vacuum.force_refresh
target:
  entity_id: vacuum.switchbot_vacuum
```

### `switchbot_vacuum.get_last_route`

S10 only. Returns the points of the last completed cleaning route (the one drawn on the map image) as response data, so automations and scripts can use the route itself. The points are not stored in any entity state.

```yaml
service: switchbot_vacuum.get_last_route
target:
  entity_id: vacuum.switchbot_vacuum
data:
  max_points: 500   # optional: thin the route evenly, keeping both ends
response_variable: route
```

| Response key | Content |
|--------------|---------|
| `status` | `available`, or, while no route is loaded, the reason: `no_map`, `unavailable`, `different_map`, `empty` |
| `map_id`, `route` | The map the route belongs to and the `last_route` metadata of the map entity |
| `fields` | Names of the values in each point: `x`, `y`, `heading`, `time_offset_ms`, `segment`, `type` |
| `points` | The points, sorted by `time_offset_ms`. `x` and `y` are in the map frame, in the same length unit as `frame.resolution` (meters on the S10 this was tested with) |
| `point_count` | Number of points before thinning |
| `frame` | `origin` (`[x, y, yaw]`), `resolution`, `grid_height` and `pixels_per_cell` of the map |

To place a point on the map image, with `dx = x - origin[0]`, `dy = y - origin[1]` and `yaw = origin[2]`:

```text
pixel_x = (dx * cos(yaw) + dy * sin(yaw)) / resolution * pixels_per_cell
pixel_y = (grid_height - 1 - (-dx * sin(yaw) + dy * cos(yaw)) / resolution) * pixels_per_cell
```

`segment` separates continuous paths and `type` 1 or 2 marks cleaning (other values are travel): group the points by `segment` before connecting them, as the map image does. The names `heading` and `time_offset_ms` follow the live pose format.

The response is keyed by entity, as for every Home Assistant entity action: `route['vacuum.switchbot_vacuum'].points`. It holds every validated point, including jumps the map image does not connect. A route that belongs to another map does not replace the loaded one, so the response always matches the image. A long clean has several thousand points, and Home Assistant stores an action's response in the trace of the script or automation that called it, so set `max_points` there unless every point is needed.

## Automation examples

### Mop the kitchen every day at 10:00

```yaml
automation:
  - alias: "Daily kitchen mop"
    trigger:
      - platform: time
        at: "10:00:00"
    action:
      - service: switchbot_vacuum.clean_rooms
        target:
          entity_id: vacuum.switchbot_vacuum
        data:
          rooms:
            - "Kitchen"
          mode: "mop"
          water_level: 2
```

### Notify when water tank is empty

```yaml
automation:
  - alias: "S10 water tank empty"
    trigger:
      - platform: state
        entity_id: sensor.floor_cleaning_robot_s10_error
        to: "clean_water_tank_empty"
    action:
      - service: notify.mobile_app
        data:
          title: "SwitchBot S10"
          message: "Clean water tank is empty — refill to continue cleaning"
```

### Notify on any problem

```yaml
automation:
  - alias: "S10 any problem"
    trigger:
      - platform: state
        entity_id: binary_sensor.floor_cleaning_robot_s10_problem
        to: "on"
    action:
      - service: notify.mobile_app
        data:
          title: "SwitchBot S10 problem"
          message: >
            Error: {{ state_attr('sensor.floor_cleaning_robot_s10_error', 'error_description') }}
            (code {{ state_attr('sensor.floor_cleaning_robot_s10_error', 'error_code') }})
```

### Notify when a job fails (S10)

```yaml
automation:
  - alias: "S10 job failed"
    trigger:
      # No "to:": this also fires on a second failure in a row (the state stays on, the attributes change)
      - platform: state
        entity_id: binary_sensor.floor_cleaning_robot_s10_last_job_failed
    condition:
      - condition: template
        value_template: >
          {{ is_state(trigger.entity_id, 'on')
             and trigger.from_state.state not in ['unavailable', 'unknown'] }}
    action:
      - service: notify.mobile_app
        data:
          title: "SwitchBot S10 job failed"
          message: >
            {{ state_attr('binary_sensor.floor_cleaning_robot_s10_last_job_failed', 'messages') | join(', ')
               or states('sensor.floor_cleaning_robot_s10_last_job') }}
```

The condition keeps a restart or a cloud outage (the sensor goes from unavailable or unknown to on) from repeating an old failure. The other side of that: a job that fails while Home Assistant or the cloud is down does not notify.

### Full clean when everyone leaves

```yaml
automation:
  - alias: "Clean when away"
    trigger:
      - platform: state
        entity_id: group.family
        to: "not_home"
    action:
      - service: vacuum.start
        target:
          entity_id: vacuum.switchbot_vacuum
```

## K10+ rooms (EU region)

Room names and numeric IDs are read from the vacuum's current cloud map. Creating cleaning schedules is not required. Use `switchbot_vacuum.force_refresh` to refresh the map and room sensors.

Use the existing `switchbot_vacuum.clean_rooms` service for K10+ room cleaning:

```yaml
action: switchbot_vacuum.clean_rooms
target:
  entity_id: vacuum.switchbot_vacuum
data:
  rooms:
    - "Entry"
  mode: sweep
  fan_level: 1
  times: 1
  force_order: true
```

The action accepts room names, numeric IDs as strings, and legacy IDs such as `room1`. It supports one or two passes. Omit `fan_level` to keep each room's app settings, or supply 1–4 to override only the selected rooms for this request. Omit `mode` to keep the current device mode, or choose `sweep` / `mop`. Unknown rooms, `water_level`, and `sweep_mop` are rejected. A failed K10+ room command never falls back to whole-house cleaning.

### K10+ controls

The device also exposes a **Cleaning mode** select (`vacuum`, `mop`) and an **Empty dustbin** button. Entity IDs are generated by Home Assistant and can be found on the device page.

- Install the mop plate with its cleaning sheet before selecting `mop`; remove it before selecting `vacuum`. K10+ cannot vacuum and mop simultaneously. [SwitchBot's hardware guidance](https://support.switch-bot.com/hc/en-us/articles/14215810297879-Can-SwitchBot-Mini-Robot-Vacuum-K10-K10-Pro-K11-K11-Pro-Simultaneously-Vacuum-and-Mop).
- Changing the select sets the mode without starting cleaning. Pause an active task before changing modes. Room cleaning waits for the new mode to be confirmed before starting.
- Use the standard `vacuum.set_fan_speed` action with `quiet`, `standard`, `strong`, or `max` to set device suction. Room commands have their own `fan_level` override; when omitted, app room settings are retained.
- Press **Empty dustbin** while docked to collect dust into the base. The command is sent once and the robot's reply is checked.
- Mode and mop-plate state are refreshed with each status update. If that read fails, these extra controls become unavailable while basic vacuum status can continue through SwitchBot.

Start requests are never retried automatically. If confirmation times out, check the robot before retrying.

K10+ controls require an internet connection and use an unofficial cloud API, which may change.

## Technical notes

- The integration polls the device every 30 seconds
- Auth tokens are refreshed automatically every 1.5 hours
- Room names are refreshed from the cloud map every 24 hours (or on demand via `force_refresh`); room refresh runs as a background task so it never blocks setup
- For S10, error codes are read from device property 1019 and mapped to descriptive strings; unknown codes are logged as warnings so they can be reported and added
- S10 job results come from the app's cleaning history (`taskRecord/list`), page 0, about every 90 seconds
- Error code mappings were reverse-engineered from the SwitchBot APK's Flutter module (`feature_sweeper`, Qihoo 360 SDK)

## License

MIT

## S10 map, historical route and position

An authenticated `image` entity displays the saved cloud map, room boundaries and the latest completed cleaning task's route. The same device-map unique ID is retained when updating an existing installation; existing entity IDs are therefore preserved. New installations use the generic name **Map**. Select the actual image entity in Home Assistant rather than assuming a fixed entity ID.

- Green route lines are cleaning movements; grey lines are other recorded movements. Segments are kept separate and reports from another map UUID are not overlaid.
- The blue marker is the stored charging station. It is never used as a substitute for the robot's position.
- An orange marker and heading show the last received robot pose during an active task, polled at the coordinator's approximately 30-second interval. Unchanged pose reports expire after 60 seconds; the marker is removed and monitoring is closed when the robot becomes idle/docked.
- A reliable continuously updated position while docked has **not** been demonstrated. Old points remaining in the cloud feed do not establish a fresh position.
- Map data is refreshed on startup and daily, or with `switchbot_vacuum.force_refresh`. The latest completed cleaning report is checked about once a minute and downloaded only when the task changes. A stopped test task may therefore become the newest historical route.
- The `rooms` attribute provides pixel-space room outlines. Existing map-card/dashboard configuration can use these outlines; this repository contains no installation-specific room-selection script or dashboard.

SDK initialization, TLS loading, archive parsing and PNG generation run in executor workers. Credentials are requested on demand and never stored in the room cache.

## Fork development and release policy

HACS follows releases from **nkiest/switchbot-vacuum**. Upstream changes are not automatically installed or merged into this fork. Reviewed changes are published as explicit release tags. The focused upstream repair branches remain independent from the map/route extensions (cgfm's 0.5.0 work).

For the isolated test environment used for 0.5.0 and 0.6.0:

```sh
python -m venv .venv
.venv/bin/pip install homeassistant==2026.10.4 aiobotocore pytest pytest-asyncio
.venv/bin/python -m pytest -q
```

Tests use synthetic maps, fake HTTP responses and fake robot services; they do not require a SwitchBot account or initiate cleaning.
