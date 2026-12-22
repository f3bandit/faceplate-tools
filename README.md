# Faceplate Tools

A Decky plugin for the **JSAUX Pixel Matrix faceplate** on the Steam Machine. It shows live system stats on the 64×54 panel, works out by itself whether your panel is the original or the revised version, and only uses as much flash as the panel actually needs.

No JSAUX software is needed. The plugin talks to the panel directly over USB.

## What it does

- **Stats screen:** CPU and GPU load with temperatures, RAM (percent and GB), fan speed and GPU power, in a choice of colours.
- **Panel test:** on every connect, the plugin checks which firmware the panel runs and where it keeps pictures (see below). The results show in the plugin, with a **Test Panel Again** button.
- **Live updates on revised panels:** panels that keep pictures in RAM update every 2, 5, 10 or 30 seconds with no flash wear and exact values.
- **Flash limits on original panels:** panels that write every picture to flash update every few minutes, with a daily cap, values rounded to 5% steps, and no upload when nothing changed.
- **Dark when off:** the panel switches off before the Steam Machine sleeps or shuts down and comes back on wake.
- **Pixel shift:** the screen moves by one pixel now and then against burn-in.
- **Unplug and replug:** the plugin notices when the panel disappears or comes back on a new port, and redraws it.

## Original or revised panel?

JSAUX revised the Pixel Matrix in November 2026. On the original panels **every picture uploaded is written to the panel's flash**, with no wear levelling. A clock or stats screen that redraws every second can wear the chip out quickly.

The plugin tells the two apart without writing anything extra:

| Check | Original (V1.1 firmware) | Revised (V1.2 firmware) |
|---|---|---|
| Command `0x0A` | no answer | answers (`00`) |
| Time for the panel to confirm a picture | 130 ms or more (flash erase) | about 5 ms |
| Picture after a power cut | still there | gone (blank panel) |

The firmware check runs on connect. The storage check is the timing of the first picture sent on each connection: under 60 ms means RAM. Until that's measured, the plugin uses the flash limits, so an original panel never gets live updates.

What the plugin shows:

- **Firmware:** "New (V1.2 or later)" or "Original (V1.1)".
- **Pictures stored in:** "RAM, no flash wear" or "Flash, limits on", with the measured time.

The details behind this are in [docs/panel-notes.md](docs/panel-notes.md).

## Install

1. Install [Decky Loader](https://decky.xyz) on the Steam Machine.
2. Download `faceplate-tools-<version>.zip` from [Releases](../../releases).
3. In Game Mode, open Decky, then **Settings → Developer → Install Plugin From ZIP File**, and pick the ZIP.
4. Connect the faceplate's USB cable. A USB-C port is best; see the power note below.

Don't run another faceplate app at the same time (JSAUX PIXEL, Pixel Faceplate, GabeCubeAura's faceplate output). Only one program can talk to the panel. The plugin says so if another one holds it.

## Settings

| Setting | What it does |
|---|---|
| Display on | Panel on or off |
| Brightness | 5–100%. Sent once the slider stops moving |
| Dark when off | Switch the panel off for sleep and shutdown |
| Show stats | Draw the stats screen |
| Update every | Revised panels: 2–30 seconds. Original panels: 2–60 minutes |
| Daily limit | Original panels only: most pictures stored per day |
| Colour | Red, orange, amber, green, cyan, blue, purple, white |
| Round values | Original panels only: 5% steps so small changes don't need a new picture |
| Pixel shift | Move the screen one pixel against burn-in |
| Update Now | Send the stats screen now (still counted and capped on original panels) |

## Power

Large bright-white pictures can draw more than a USB port supplies, and the panel can drop off USB. The stats screen is mostly black, so it stays well inside the limit. If you show your own bright pictures with another tool, keep brightness moderate.

## Safety

The plugin only sends these commands: power (`01`), brightness (`02`), picture upload (`04`, data `02`, `0B`) and the firmware check (`0A`, empty). It never sends command `0x03`, a hidden download channel that could damage the panel's firmware.

## Building

```
pnpm install
pnpm run build
```

The plugin is `plugin.json`, `package.json`, `main.py`, `py_modules/` and `dist/index.js`, zipped inside a `faceplate-tools/` folder.

## Credits

- The panel's serial protocol was worked out by Eli Hodapp in [hodapp/pixel-faceplate](https://github.com/hodapp/pixel-faceplate) ([PROTOCOL.md](https://github.com/hodapp/pixel-faceplate/blob/main/PROTOCOL.md)), including the flash behaviour of the original panels. This plugin is its own implementation, written from that documentation.
- JSAUX published the host connection protocol in [JSAUX-Open-Source/JSAUX-PIXEL](https://github.com/JSAUX-Open-Source/JSAUX-PIXEL).
- The board details in [MisterAnderson91/jsaux-pixel-matrix-controller](https://github.com/MisterAnderson91/jsaux-pixel-matrix-controller) helped explain the panel's hardware.

JSAUX and Pixel Matrix are JSAUX's names. Steam Machine is Valve's. This project isn't affiliated with either.

## License

MIT, see [LICENSE](LICENSE).
