import {
  ButtonItem,
  DropdownItem,
  Field,
  PanelSection,
  PanelSectionRow,
  SliderField,
  ToggleField,
  staticClasses,
} from "@decky/ui";
import { callable, definePlugin } from "@decky/api";
import { useEffect, useRef, useState } from "react";
import { FaTh } from "react-icons/fa";

type Settings = {
  display_on: boolean;
  brightness: number;
  dark_when_off: boolean;
  stats: boolean;
  live_sec: number;
  interval_min: number;
  daily_cap: number;
  rounding: boolean;
  pixel_shift: boolean;
  colour: string;
};

type State = {
  settings: Settings;
  connected: boolean;
  port: string | null;
  error: string;
  firmware: "new" | "old" | null;
  storage: "ram" | "flash" | null;
  done_ms: number | null;
  updates_total: number;
  writes_today: number;
  writes_total: number;
  skipped_same: number;
  last_write: number;
  choices: { live_sec: number[]; interval_min: number[]; daily_cap: number[]; colour: string[] };
  result?: string;
};

const getState = callable<[], State>("get_state");
const setSetting = callable<[key: string, value: unknown], State>("set_setting");
const updateNow = callable<[], State>("update_now");
const retest = callable<[], State>("retest");

function firmwareText(st: State): string {
  if (!st.connected || !st.firmware) return "Not tested yet";
  return st.firmware === "new" ? "New (V1.2 or later)" : "Original (V1.1)";
}

function storageText(st: State): string {
  if (!st.connected || !st.firmware) return "Not tested yet";
  if (st.storage === "ram") return `RAM, no flash wear (${st.done_ms} ms)`;
  if (st.storage === "flash") return `Flash, limits on (${st.done_ms} ms)`;
  return "Checked on the next update (limits on until then)";
}

const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

function ago(ts: number): string {
  if (!ts) return "never";
  const s = Math.max(0, Math.round(Date.now() / 1000 - ts));
  if (s < 60) return `${s} s ago`;
  if (s < 3600) return `${Math.round(s / 60)} min ago`;
  return `${Math.round(s / 3600)} h ago`;
}

function Content() {
  const [st, setSt] = useState<State | null>(null);
  const [result, setResult] = useState("");
  const [busy, setBusy] = useState(false);
  const [bright, setBright] = useState<number | null>(null);
  const timer = useRef<number | undefined>(undefined);

  useEffect(() => {
    let live = true;
    const poll = () => getState().then((s) => live && setSt(s)).catch(() => {});
    poll();
    const id = window.setInterval(poll, 3000);
    return () => {
      live = false;
      window.clearInterval(id);
      window.clearTimeout(timer.current);
    };
  }, []);

  if (!st) {
    return (
      <PanelSection>
        <PanelSectionRow>
          <Field label="Loading…" />
        </PanelSectionRow>
      </PanelSection>
    );
  }

  const s = st.settings;
  const live = st.storage === "ram";
  const set = async (key: keyof Settings, value: unknown) => setSt(await setSetting(key, value));

  // The panel may store brightness, so only send it once the slider settles.
  const onBright = (v: number) => {
    setBright(v);
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => {
      set("brightness", v).finally(() => setBright(null));
    }, 700);
  };

  return (
    <>
      <PanelSection title="Panel">
        <PanelSectionRow>
          <Field
            label="Faceplate"
            description={st.connected ? `Connected (${st.port})` : st.error || "Not connected"}
          />
        </PanelSectionRow>
        <PanelSectionRow>
          <Field label="Firmware" description={firmwareText(st)} />
        </PanelSectionRow>
        <PanelSectionRow>
          <Field label="Pictures stored in" description={storageText(st)} />
        </PanelSectionRow>
        <PanelSectionRow>
          <ButtonItem layout="below" disabled={!st.connected} onClick={async () => setSt(await retest())}>
            Test Panel Again
          </ButtonItem>
        </PanelSectionRow>
        <PanelSectionRow>
          <ToggleField label="Display on" checked={s.display_on} onChange={(v) => set("display_on", v)} />
        </PanelSectionRow>
        <PanelSectionRow>
          <SliderField
            label="Brightness"
            value={bright ?? s.brightness}
            min={5}
            max={100}
            step={5}
            showValue
            onChange={onBright}
          />
        </PanelSectionRow>
        <PanelSectionRow>
          <ToggleField
            label="Dark when off"
            description="Turn the panel off when the Steam Machine sleeps or shuts down"
            checked={s.dark_when_off}
            onChange={(v) => set("dark_when_off", v)}
          />
        </PanelSectionRow>
      </PanelSection>

      <PanelSection title="Stats Screen">
        <PanelSectionRow>
          <ToggleField label="Show stats" checked={s.stats} onChange={(v) => set("stats", v)} />
        </PanelSectionRow>
        {live ? (
          <PanelSectionRow>
            <DropdownItem
              label="Update every"
              rgOptions={st.choices.live_sec.map((n) => ({ data: n, label: `${n} seconds` }))}
              selectedOption={s.live_sec}
              onChange={(o) => set("live_sec", o.data)}
            />
          </PanelSectionRow>
        ) : (
          <>
            <PanelSectionRow>
              <DropdownItem
                label="Update every"
                rgOptions={st.choices.interval_min.map((m) => ({ data: m, label: m < 60 ? `${m} min` : "1 hour" }))}
                selectedOption={s.interval_min}
                onChange={(o) => set("interval_min", o.data)}
              />
            </PanelSectionRow>
            <PanelSectionRow>
              <DropdownItem
                label="Daily limit"
                description="Most screens stored on the panel per day"
                rgOptions={st.choices.daily_cap.map((n) => ({ data: n, label: `${n} updates` }))}
                selectedOption={s.daily_cap}
                onChange={(o) => set("daily_cap", o.data)}
              />
            </PanelSectionRow>
          </>
        )}
        <PanelSectionRow>
          <DropdownItem
            label="Colour"
            rgOptions={st.choices.colour.map((c) => ({ data: c, label: cap(c) }))}
            selectedOption={s.colour}
            onChange={(o) => set("colour", o.data)}
          />
        </PanelSectionRow>
        {!live && (
          <PanelSectionRow>
            <ToggleField
              label="Round values"
              description="Steps of 5% so small changes don't need a new screen"
              checked={s.rounding}
              onChange={(v) => set("rounding", v)}
            />
          </PanelSectionRow>
        )}
        <PanelSectionRow>
          <ToggleField
            label="Pixel shift"
            description={live ? "Move the screen by a pixel every 5 minutes against burn-in" : "Move the screen by a pixel each update against burn-in"}
            checked={s.pixel_shift}
            onChange={(v) => set("pixel_shift", v)}
          />
        </PanelSectionRow>
        <PanelSectionRow>
          <ButtonItem
            layout="below"
            disabled={busy || !st.connected}
            onClick={async () => {
              setBusy(true);
              try {
                const r = await updateNow();
                setSt(r);
                setResult(r.result ?? "");
              } finally {
                setBusy(false);
              }
            }}
          >
            {busy ? "Updating…" : "Update Now"}
          </ButtonItem>
        </PanelSectionRow>
        {result && (
          <PanelSectionRow>
            <Field label="Last update" description={cap(result)} />
          </PanelSectionRow>
        )}
      </PanelSection>

      <PanelSection title={live ? "Updates" : "Flash Writes"}>
        {live ? (
          <PanelSectionRow>
            <Field label="Screens sent" description={`${st.updates_total}`} />
          </PanelSectionRow>
        ) : (
          <>
            <PanelSectionRow>
              <Field label="Today" description={`${st.writes_today} of ${s.daily_cap}`} />
            </PanelSectionRow>
            <PanelSectionRow>
              <Field label="All time" description={`${st.writes_total}`} />
            </PanelSectionRow>
          </>
        )}
        <PanelSectionRow>
          <Field label="Skipped (no change)" description={`${st.skipped_same}`} />
        </PanelSectionRow>
        <PanelSectionRow>
          <Field label="Last screen sent" description={ago(st.last_write)} />
        </PanelSectionRow>
      </PanelSection>
    </>
  );
}

export default definePlugin(() => ({
  name: "Faceplate Tools",
  titleView: <div className={staticClasses.Title}>Faceplate Tools</div>,
  content: <Content />,
  icon: <FaTh />,
}));
