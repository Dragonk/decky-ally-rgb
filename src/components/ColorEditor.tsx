import { FC } from "react";
import { Field, Focusable, SliderField } from "@decky/ui";
import { t } from "../i18n";
import type { RgbColor } from "../types";

interface Preset {
  name: string;
  color: RgbColor;
}

const PRESETS: Preset[] = [
  { name: "ROG Cyan", color: [0, 174, 255] },
  { name: "ROG Red", color: [255, 24, 48] },
  { name: "Xbox Green", color: [16, 185, 16] },
  { name: "Purple", color: [168, 40, 255] },
  { name: "Amber", color: [255, 165, 0] },
  { name: "Magenta", color: [255, 0, 128] },
  { name: "Ice Blue", color: [120, 220, 255] },
  { name: "White", color: [255, 255, 255] },
];

interface ColorEditorProps {
  label: string;
  color: RgbColor;
  onChange: (next: RgbColor) => void;
}

export const ColorEditor: FC<ColorEditorProps> = ({ label, color, onChange }) => {
  const [r, g, b] = color;

  return (
    <div>
      <Field
        label={label}
        icon={
          <div
            style={{
              width: 18,
              height: 18,
              borderRadius: "50%",
              backgroundColor: `rgb(${r}, ${g}, ${b})`,
              border: "1px solid rgba(255,255,255,0.35)",
            }}
          />
        }
      >
        <span style={{ fontFamily: "monospace", fontSize: 12, opacity: 0.85 }}>
          #{r.toString(16).padStart(2, "0").toUpperCase()}
          {g.toString(16).padStart(2, "0").toUpperCase()}
          {b.toString(16).padStart(2, "0").toUpperCase()}
        </span>
      </Field>

      <Field label={t("Color Presets")} childrenLayout="below">
        <Focusable
          flow-children="horizontal"
          style={{
            display: "flex",
            flexWrap: "wrap",
            gap: 8,
            paddingTop: 4,
          }}
        >
          {PRESETS.map((preset) => {
            const active =
              preset.color[0] === r &&
              preset.color[1] === g &&
              preset.color[2] === b;
            return (
              <button
                key={preset.name}
                type="button"
                title={t(preset.name)}
                aria-label={t(preset.name)}
                onClick={() => onChange([...preset.color] as RgbColor)}
                style={{
                  width: 24,
                  height: 24,
                  borderRadius: "50%",
                  border: active ? "2px solid #ffffff" : "1px solid rgba(255,255,255,0.28)",
                  backgroundColor: `rgb(${preset.color[0]}, ${preset.color[1]}, ${preset.color[2]})`,
                  cursor: "pointer",
                  padding: 0,
                  boxShadow: active ? "0 0 6px rgba(255,255,255,0.65)" : "none",
                }}
              />
            );
          })}
        </Focusable>
      </Field>

      <SliderField
        label={t("Red")}
        value={r}
        min={0}
        max={255}
        step={5}
        showValue
        onChange={(val) => onChange([val, g, b])}
      />
      <SliderField
        label={t("Green")}
        value={g}
        min={0}
        max={255}
        step={5}
        showValue
        onChange={(val) => onChange([r, val, b])}
      />
      <SliderField
        label={t("Blue")}
        value={b}
        min={0}
        max={255}
        step={5}
        showValue
        onChange={(val) => onChange([r, g, val])}
      />
    </div>
  );
};
