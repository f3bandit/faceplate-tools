"""Hears logind's PrepareForSleep / PrepareForShutdown and holds a short delay lock so the panel
can be switched off before the system actually sleeps or powers down."""

import os
import subprocess
import threading

ENV = {k: v for k, v in os.environ.items()
       if not k.startswith(("LD_", "PYTHON", "_MEI", "PYI_")) and k not in ("SSL_CERT_FILE", "SSL_CERT_DIR")}
ENV["PATH"] = "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
ENV["LANG"] = "C.UTF-8"


class PowerWatch:
    def __init__(self, on_sleep, on_wake, on_shutdown, log):
        self.on_sleep, self.on_wake, self.on_shutdown, self.log = on_sleep, on_wake, on_shutdown, log
        self.monitor = None
        self.lock_proc = None
        self.stopping = False
        self.thread = None

    def _take_lock(self):
        if self.lock_proc and self.lock_proc.poll() is None:
            return
        try:
            self.lock_proc = subprocess.Popen(
                ["systemd-inhibit", "--what=sleep:shutdown", "--mode=delay", "--who=Faceplate Tools",
                 "--why=Turning the faceplate off", "sleep", "infinity"],
                env=ENV, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError as e:
            self.log("couldn't take the delay lock: %s" % e)

    def _drop_lock(self):
        p, self.lock_proc = self.lock_proc, None
        if p and p.poll() is None:
            p.terminate()
            try:
                p.wait(2)
            except subprocess.TimeoutExpired:
                p.kill()

    def _safe(self, fn):
        try:
            fn()
        except Exception as e:  # the panel may be unplugged; never block sleep over it
            self.log("power hook: %s" % e)

    def _run(self):
        self._take_lock()
        try:
            self.monitor = subprocess.Popen(
                ["gdbus", "monitor", "--system", "--dest", "org.freedesktop.login1",
                 "--object-path", "/org/freedesktop/login1"],
                env=ENV, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        except OSError as e:
            self.log("can't watch for sleep/shutdown: %s" % e)
            self._drop_lock()
            return
        for line in self.monitor.stdout:
            if "PrepareForSleep (true" in line:
                self._safe(self.on_sleep)
                self._drop_lock()
            elif "PrepareForSleep (false" in line:
                self._take_lock()
                self._safe(self.on_wake)
            elif "PrepareForShutdown (true" in line:
                self._safe(self.on_shutdown)
                self._drop_lock()
            elif "PrepareForShutdown (false" in line:  # shutdown called off
                self._take_lock()
                self._safe(self.on_wake)
        if not self.stopping:
            self.log("logind monitor ended")

    def start(self):
        self.thread = threading.Thread(target=self._run, name="faceplate-power", daemon=True)
        self.thread.start()

    def stop(self):
        self.stopping = True
        if self.monitor and self.monitor.poll() is None:
            self.monitor.terminate()
        self._drop_lock()
