import { FC, useCallback, useEffect, useState } from "react";
import {
  ButtonItem,
  DropdownItem,
  Field,
  PanelSection,
  PanelSectionRow,
  SliderField,
  ToggleField,
} from "@decky/ui";
import { getState, getSteamLanguage, reinitHardware, updateSettings } from "../api";
import { pickLang, setLang, t } from "../i18n";
import type {
  Direction,
  LanguagePref,
  PluginState,
  RgbColor,
  RgbMode,
  RgbSettings,
  Speed,
} from "../types";
import { ColorEditor } from "./ColorEditor";
import { JoystickPreview } from "./JoystickPreview";

const ZONE_LABELS = [
  "Left Stick (Left Half)",
  "Left Stick (Right Half)",
  "Right Stick (Left Half)",
  "Right Stick (Right Half)",
];

export const QuickPanel: FC = () => {
  const [state, setState] = useState<PluginState | null>(null);
  const [selectedZone, setSelectedZone] = useState<number>(0);
  const [reinitBusy, setReinitBusy] = useState<boolean>(false);
  const [steamLang, setSteamLang] = useState<string | undefined>(undefined);

  const refresh = useCallback(async () => {
    try {
      const next = await getState();
      setState(next);
      setLang(pickLang(navigator.language, steamLang, next.settings.language));
    } catch {
      // Ignore transient bridge errors
    }
  }, [steamLang]);

  useEffect(() => {
    getSteamLanguage()
      .then((res) => {
        setSteamLang(res.language);
        return getState().then((next) => {
          setState(next);
          setLang(pickLang(navigator.language, res.language, next.settings.language));
        });
      })
      .catch(() => refresh());
  }, [refresh]);

  const patch = useCallback(
    async (partial: Partial<RgbSettings>) => {
      if (!state) return;
      const optimistic: PluginState = {
        ...state,
        settings: { ...state.settings, ...partial },
      };
      setState(optimistic);
      if (partial.language) {
        setLang(pickLang(navigator.language, steamLang, partial.language));
      }
      try {
        const res = await updateSettings(partial);
        setState((prev) =>
          prev
            ? {
                ...prev,
                settings: res.settings,
                hardware: res.hardware,
              }
            : prev
        );
      } catch {
        refresh();
      }
    },
    [state, steamLang, refresh]
  );

  if (!state) {
    return (
      <PanelSection title={t("LED Lighting")}>
        <PanelSectionRow>
          <Field label={t("Loading RGB controller...")} />
        </PanelSectionRow>
      </PanelSection>
    );
  }

  const { settings, hardware, battery } = state;

  const modeOptions: { data: RgbMode; label: string }[] = [
    { data: "solid", label: t("Static") },
    { data: "breathing", label: t("Breathing") },
    { data: "color_cycle", label: t("Color Cycle") },
    { data: "rainbow", label: t("Rainbow") },
    { data: "strobing", label: t("Strobing") },
    { data: "zones", label: t("4 Zones") },
    { data: "battery", label: t("Battery") },
    { data: "disabled", label: t("Off") },
  ];

  const speedOptions: { data: Speed; label: string }[] = [
    { data: "low", label: t("Slow") },
    { data: "medium", label: t("Medium") },
    { data: "high", label: t("High") },
  ];

  const directionOptions: { data: Direction; label: string }[] = [
    { data: "left", label: t("Left") },
    { data: "right", label: t("Right") },
  ];

  const languageOptions: { data: LanguagePref; label: string }[] = [
    { data: "auto", label: t("Auto (Steam)") },
    { data: "pl", label: t("Polish") },
    { data: "en", label: t("English") },
  ];

  const showPrimaryColor =
    settings.enabled &&
    (settings.mode === "solid" ||
      settings.mode === "breathing" ||
      settings.mode === "strobing");

  const showSecondaryColor = settings.enabled && settings.mode === "breathing";

  const showSpeed =
    settings.enabled &&
    (settings.mode === "breathing" ||
      settings.mode === "color_cycle" ||
      settings.mode === "rainbow" ||
      settings.mode === "strobing");

  const showDirection = settings.enabled && settings.mode === "rainbow";

  const handleZoneChange = (nextColor: RgbColor) => {
    const nextZones: [RgbColor, RgbColor, RgbColor, RgbColor] = [
      ...settings.zones,
    ] as [RgbColor, RgbColor, RgbColor, RgbColor];
    nextZones[selectedZone] = nextColor;
    patch({ zones: nextZones });
  };

  const copyLeftToRight = () => {
    const nextZones: [RgbColor, RgbColor, RgbColor, RgbColor] = [
      settings.zones[0],
      settings.zones[1],
      settings.zones[0],
      settings.zones[1],
    ];
    patch({ zones: nextZones });
  };

  const handleReinit = async () => {
    setReinitBusy(true);
    try {
      const res = await reinitHardware();
      setState((prev) => (prev ? { ...prev, hardware: res.hardware } : prev));
    } finally {
      setReinitBusy(false);
    }
  };

  return (
    <>
      <PanelSection title={t("LED Lighting")}>
        <PanelSectionRow>
          <JoystickPreview
            enabled={settings.enabled}
            mode={settings.mode}
            brightness={settings.brightness}
            color={settings.color}
            color2={settings.color2}
            zones={settings.zones}
            batteryCapacity={battery.capacity}
            selectedZone={selectedZone}
            onSelectZone={(idx) => setSelectedZone(idx)}
          />
        </PanelSectionRow>

        <PanelSectionRow>
          <ToggleField
            label={t("Enable thumbstick RGB rings")}
            checked={settings.enabled}
            onChange={(val) => patch({ enabled: val })}
          />
        </PanelSectionRow>

        <PanelSectionRow>
          <SliderField
            label={t("Brightness")}
            value={settings.brightness}
            min={0}
            max={100}
            step={5}
            showValue
            disabled={!settings.enabled || settings.mode === "disabled"}
            onChange={(val) => patch({ brightness: val })}
          />
        </PanelSectionRow>

        <PanelSectionRow>
          <DropdownItem
            label={t("Mode")}
            rgOptions={modeOptions}
            selectedOption={settings.mode}
            onChange={(opt) => patch({ mode: opt.data })}
          />
        </PanelSectionRow>

        {showSpeed && (
          <PanelSectionRow>
            <DropdownItem
              label={t("Speed")}
              rgOptions={speedOptions}
              selectedOption={settings.speed}
              onChange={(opt) => patch({ speed: opt.data })}
            />
          </PanelSectionRow>
        )}

        {showDirection && (
          <PanelSectionRow>
            <DropdownItem
              label={t("Direction")}
              rgOptions={directionOptions}
              selectedOption={settings.direction}
              onChange={(opt) => patch({ direction: opt.data })}
            />
          </PanelSectionRow>
        )}

        {showPrimaryColor && (
          <PanelSectionRow>
            <ColorEditor
              label={t("Primary Color")}
              color={settings.color}
              onChange={(next) => patch({ color: next })}
            />
          </PanelSectionRow>
        )}

        {showSecondaryColor && (
          <PanelSectionRow>
            <ColorEditor
              label={t("Secondary Color")}
              color={settings.color2}
              onChange={(next) => patch({ color2: next })}
            />
          </PanelSectionRow>
        )}

        {settings.enabled && settings.mode === "zones" && (
          <>
            <PanelSectionRow>
              <DropdownItem
                label={t("Selected Zone")}
                rgOptions={ZONE_LABELS.map((lbl, idx) => ({
                  data: idx,
                  label: t(lbl),
                }))}
                selectedOption={selectedZone}
                onChange={(opt) => setSelectedZone(opt.data)}
              />
            </PanelSectionRow>
            <PanelSectionRow>
              <ColorEditor
                label={t(ZONE_LABELS[selectedZone])}
                color={settings.zones[selectedZone]}
                onChange={handleZoneChange}
              />
            </PanelSectionRow>
            <PanelSectionRow>
              <ButtonItem layout="below" onClick={copyLeftToRight}>
                {t("Copy Left Stick to Right")}
              </ButtonItem>
            </PanelSectionRow>
          </>
        )}

        {settings.enabled && settings.mode === "battery" && (
          <>
            <PanelSectionRow>
              <Field
                label={t("Battery Status")}
                description={t("Smooth red → yellow → green gradient")}
              >
                {t("{0}% — {1}", [battery.capacity, t(battery.status)])}
              </Field>
            </PanelSectionRow>
            <PanelSectionRow>
              <ToggleField
                label={t("Pulse while charging")}
                checked={settings.battery_charging_pulse}
                onChange={(val) => patch({ battery_charging_pulse: val })}
              />
            </PanelSectionRow>
          </>
        )}
      </PanelSection>

      <PanelSection title={t("Sleep & Power")}>
        <PanelSectionRow>
          <ToggleField
            label={t("Sleep animation (sysfs)")}
            checked={settings.sleep_animation}
            onChange={(val) => patch({ sleep_animation: val })}
          />
        </PanelSectionRow>
        <PanelSectionRow>
          <ToggleField
            label={t("Boot / shutdown animation")}
            checked={settings.boot_animation}
            onChange={(val) => patch({ boot_animation: val })}
          />
        </PanelSectionRow>
        <PanelSectionRow>
          <ToggleField
            label={t("Charging animation while asleep")}
            checked={settings.charging_animation}
            onChange={(val) => patch({ charging_animation: val })}
          />
        </PanelSectionRow>
      </PanelSection>

      <PanelSection title={t("Device & Diagnostics")}>
        <PanelSectionRow>
          <Field
            label={t("HID Controller")}
            description={
              hardware.hid_ready
                ? `${hardware.vid ?? ""}:${hardware.pid ?? ""} (${hardware.hid_path ?? ""})`
                : undefined
            }
          >
            {hardware.hid_ready ? t("Connected") : t("Not found")}
          </Field>
        </PanelSectionRow>
        <PanelSectionRow>
          <Field
            label={t("Sysfs LED")}
            description={hardware.sysfs_path ?? undefined}
          >
            {hardware.sysfs_ready ? t("Available") : t("Unavailable")}
          </Field>
        </PanelSectionRow>
        <PanelSectionRow>
          <ButtonItem
            layout="below"
            disabled={reinitBusy}
            onClick={handleReinit}
          >
            {reinitBusy ? t("Re-initializing...") : t("Re-initialize HID Controller")}
          </ButtonItem>
        </PanelSectionRow>
        <PanelSectionRow>
          <DropdownItem
            label={t("Language")}
            rgOptions={languageOptions}
            selectedOption={settings.language}
            onChange={(opt) => patch({ language: opt.data })}
          />
        </PanelSectionRow>
      </PanelSection>
    </>
  );
};
