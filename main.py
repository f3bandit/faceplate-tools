import asyncio
import json
import os
import time

import decky

from faceplate import render
from faceplate.link import Panel, PanelBusy, PanelError
from faceplate.power import PowerWatch
from faceplate.stats import Stats

SETTINGS_FILE = os.path.join(decky.DECKY_PLUGIN_SETTINGS_DIR, "settings.json")
STATE_FILE = os.path.join(decky.DECKY_PLUGIN_SETTINGS_DIR, "state.json")

DEFAULTS = {
    "display_on": True,
    "brightness": 50,
    "dark_when_off": True,
    "stats": True,
    "live_sec": 5,        # RAM panels: seconds between updates
    "interval_min": 5,    # flash panels: minutes between updates
    "daily_cap": 48,      # flash panels: most stored screens per day
    "rounding": True,
    "pixel_shift": True,
    "colour": "red",
}
CHOICES = {
    "live_sec": (2, 5, 10, 30),
    "interval_min": (2, 5, 10, 15, 30, 60),
    "daily_cap": (12, 24, 48, 96),
    "colour": tuple(render.COLOURS),
}
SHIFTS = ((0, 0), (1, 0), (1, 1), (0, 1))
SHIFT_EVERY = 300   # seconds between pixel shifts in live mode
RAM_MS = 60         # a picture confirmed faster than this was not written to flash
TICK = 1.0


def _load(path, base):
    data = dict(base)
    try:
        with open(path) as f:
            data.update(json.load(f))
    except (OSError, ValueError):
        pass
    return data


def _save(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f, indent=1)
    os.replace(tmp, path)


class Plugin:
    async def _main(self):
        self.loop = asyncio.get_running_loop()
        self.settings = _load(SETTINGS_FILE, DEFAULTS)
        self.state = _load(STATE_FILE, {"day": "", "writes_today": 0, "writes_total": 0,
                                        "updates_total": 0, "skipped_same": 0, "last_write": 0,
                                        "shift": 0})
        self.panel = Panel(log=decky.logger.info)
        self.stats = Stats()
        self.last_image = None      # unshifted picture last sent, to skip unchanged screens
        self.next_due = 0.0
        self.last_shift = 0.0
        self.asleep = False
        self.error = ""
        self.was_connected = False
        # What the panel turned out to be. firmware: "new" (V1.2+) / "old" (V1.1) / None.
        # storage: "ram" / "flash" / None, measured from the first upload of each connection.
        self.firmware = None
        self.storage = None
        self.done_ms = None
        self.power = PowerWatch(self._on_sleep, self._on_wake, self._on_shutdown, decky.logger.info)
        self.power.start()
        self.task = self.loop.create_task(self._run())
        decky.logger.info("Faceplate Tools started")

    async def _unload(self):
        self.task.cancel()
        self.power.stop()
        if self.settings.get("dark_when_off"):
            try:
                await self._io(self.panel.power, False)
            except Exception:
                pass
        self.panel.close()

    async def _uninstall(self):
        pass

    # ---- helpers -----------------------------------------------------

    async def _io(self, fn, *args):
        return await self.loop.run_in_executor(None, fn, *args)

    def _today(self):
        day = time.strftime("%Y-%m-%d")
        if self.state["day"] != day:
            self.state.update(day=day, writes_today=0)
        return day

    @property
    def live(self):
        """Only a panel measured to keep pictures in RAM gets live updates."""
        return self.storage == "ram"

    def _redraw_soon(self):
        self.last_image = None
        self.next_due = 0.0

    def _on_sleep(self):
        self.asleep = True
        if self.settings.get("dark_when_off"):
            self.panel.power(False)
            decky.logger.info("faceplate off for sleep")

    def _on_wake(self):
        self.asleep = False
        if self.settings.get("display_on"):
            self.panel.power(True)
            decky.logger.info("faceplate on after wake")
        if self.live:
            self._redraw_soon()   # the panel may have lost power, and a RAM panel forgets its picture

    def _on_shutdown(self):
        self.asleep = True
        if self.settings.get("dark_when_off"):
            self.panel.power(False)
            decky.logger.info("faceplate off for shutdown")

    async def _test_panel(self):
        """Firmware check (no writes). Storage is decided by the next upload's timing."""
        self.firmware = "new" if await self._io(self.panel.new_firmware) else "old"
        self.storage = None
        self.done_ms = None
        decky.logger.info("faceplate firmware: %s", self.firmware)

    async def _connect(self):
        if self.panel.connected and self.panel.stale():
            decky.logger.info("faceplate was unplugged or came back on a new port")
            self.panel.close()
            self.was_connected = False
        try:
            ok = await self._io(self.panel.open)
        except PanelBusy as e:
            self.error = str(e)
            return False
        except OSError as e:
            self.error = "couldn't open the faceplate: %s" % e
            return False
        if not ok:
            self.error = "faceplate not found"
            self.was_connected = False
            return False
        if not self.was_connected:
            # A new connection: the panel may have been power-cycled, so test it again and redraw.
            self.was_connected = True
            await self._io(self.panel.power, self.settings["display_on"])
            await self._io(self.panel.brightness, self.settings["brightness"])
            await self._test_panel()
            if self.firmware == "new":
                self._redraw_soon()   # RAM panels forget their picture when they lose power
            else:
                self.next_due = 0.0   # flash panels keep it: only send if the stats changed
        self.error = ""
        return True

    async def _push_stats(self, force=False):
        """Send the stats screen. Returns a short reason for the UI."""
        s = self.settings
        self._today()
        if not self.live and self.state["writes_today"] >= s["daily_cap"]:
            return "daily limit reached"
        reading = self.stats.read()
        # Rounding only exists to save flash writes, so RAM panels always get exact values.
        rounding = s["rounding"] and not self.live
        plain = render.stats_gif(reading, s["colour"], rounding)
        wait = s["live_sec"] if self.live else s["interval_min"] * 60
        if plain == self.last_image and not force:
            self.state["skipped_same"] += 1
            self.next_due = time.time() + wait
            if not self.live:
                _save(STATE_FILE, self.state)
            return "nothing changed"
        if s["pixel_shift"] and (not self.live or time.time() - self.last_shift >= SHIFT_EVERY):
            self.state["shift"] = (self.state["shift"] + 1) % len(SHIFTS)
            self.last_shift = time.time()
        shift = SHIFTS[self.state["shift"]] if s["pixel_shift"] else (0, 0)
        picture = render.stats_gif(reading, s["colour"], rounding, shift)
        stored = await self._io(self.panel.picture, picture)
        self.last_image = plain
        if stored:
            ms = self.panel.last_done_ms
            if self.storage is None and ms is not None:
                # The first upload of a connection decides: flash panels take 100+ ms to confirm.
                self.done_ms = round(ms)
                self.storage = "ram" if ms < RAM_MS else "flash"
                decky.logger.info("faceplate storage: %s (picture confirmed in %d ms)", self.storage, ms)
                wait = s["live_sec"] if self.live else s["interval_min"] * 60
            self.state["updates_total"] += 1
            if not self.live:
                self.state["writes_today"] += 1
                self.state["writes_total"] += 1
        self.state["last_write"] = time.time()
        self.next_due = time.time() + wait
        if not self.live or self.state["updates_total"] % 60 == 0:
            _save(STATE_FILE, self.state)
        return "sent" if stored else "panel already had it"

    async def _run(self):
        while True:
            try:
                self.stats.sample()
                if not self.asleep and await self._connect():
                    s = self.settings
                    if s["display_on"] and s["stats"] and time.time() >= self.next_due:
                        await self._push_stats()
            except asyncio.CancelledError:
                raise
            except (PanelError, OSError) as e:
                self.error = str(e)
                self.was_connected = False
                self.next_due = time.time() + 10
            except Exception as e:
                decky.logger.exception("faceplate loop")
                self.error = str(e)
                self.next_due = time.time() + 30
            await asyncio.sleep(TICK)

    # ---- called from the UI ------------------------------------------

    async def get_state(self):
        self._today()
        return {
            "settings": self.settings,
            "connected": self.panel.connected,
            "port": self.panel.port,
            "error": self.error,
            "firmware": self.firmware,
            "storage": self.storage,
            "done_ms": self.done_ms,
            "writes_today": self.state["writes_today"],
            "writes_total": self.state["writes_total"],
            "updates_total": self.state["updates_total"],
            "skipped_same": self.state["skipped_same"],
            "last_write": self.state["last_write"],
            "choices": {k: list(v) for k, v in CHOICES.items()},
        }

    async def set_setting(self, key, value):
        if key not in DEFAULTS:
            return await self.get_state()
        if key in CHOICES and value not in CHOICES[key]:
            return await self.get_state()
        if isinstance(DEFAULTS[key], bool):
            value = bool(value)
        elif isinstance(DEFAULTS[key], int):
            value = int(value)
        old = self.settings.get(key)
        self.settings[key] = value
        _save(SETTINGS_FILE, self.settings)
        try:
            if key == "display_on" and self.panel.connected:
                await self._io(self.panel.power, value)
                if value:
                    self._redraw_soon()
            elif key == "brightness" and value != old and self.panel.connected:
                await self._io(self.panel.brightness, value)
            elif key in ("colour", "rounding", "stats", "live_sec") and value != old:
                self.next_due = 0.0
        except (PanelError, OSError) as e:
            self.error = str(e)
        return await self.get_state()

    async def update_now(self):
        try:
            if await self._connect():
                result = await self._push_stats(force=True)
            else:
                result = self.error
        except (PanelError, OSError) as e:
            result = self.error = str(e)
        state = await self.get_state()
        state["result"] = result
        return state

    async def retest(self):
        """Run the panel test again: firmware check now, storage check on the next upload."""
        try:
            if await self._connect():
                await self._test_panel()
                self._redraw_soon()
        except (PanelError, OSError) as e:
            self.error = str(e)
        return await self.get_state()
