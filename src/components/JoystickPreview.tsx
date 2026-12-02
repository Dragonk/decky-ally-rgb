import { FC } from "react";
import { t } from "../i18n";
import type { RgbColor, RgbMode } from "../types";

interface JoystickPreviewProps {
  enabled: boolean;
  mode: RgbMode;
  brightness: number;
  color: RgbColor;
  color2: RgbColor;
  zones: [RgbColor, RgbColor, RgbColor, RgbColor];
  batteryCapacity: number;
  selectedZone?: number;
  onSelectZone?: (index: number) => void;
}

function rgbCss(c: RgbColor, alpha: number): string {
  return `rgba(${c[0]}, ${c[1]}, ${c[2]}, ${alpha})`;
}

function batteryPreviewColor(capacity: number): RgbColor {
  const cap = Math.max(0, Math.min(100, capacity));
  if (cap <= 50) {
    return [255, Math.round(255 * (cap / 50)), 0];
  }
  return [Math.round(255 * ((100 - cap) / 50)), 255, 0];
}

export const JoystickPreview: FC<JoystickPreviewProps> = ({
  enabled,
  mode,
  brightness,
  color,
  color2,
  zones,
  batteryCapacity,
  selectedZone,
  onSelectZone,
}) => {
  const off = !enabled || mode === "disabled" || brightness <= 0;
  const alpha = off ? 0.12 : Math.max(0.25, brightness / 100);

  let zColors: [string, string, string, string];
  if (off) {
    zColors = [
      "rgba(120,120,120,0.18)",
      "rgba(120,120,120,0.18)",
      "rgba(120,120,120,0.18)",
      "rgba(120,120,120,0.18)",
    ];
  } else if (mode === "zones") {
    zColors = [
      rgbCss(zones[0], alpha),
      rgbCss(zones[1], alpha),
      rgbCss(zones[2], alpha),
      rgbCss(zones[3], alpha),
    ];
  } else if (mode === "rainbow" || mode === "color_cycle") {
    zColors = [
      `rgba(255, 60, 90, ${alpha})`,
      `rgba(60, 220, 255, ${alpha})`,
      `rgba(140, 255, 90, ${alpha})`,
      `rgba(200, 90, 255, ${alpha})`,
    ];
  } else if (mode === "battery") {
    const bc = batteryPreviewColor(batteryCapacity);
    const s = rgbCss(bc, alpha);
    zColors = [s, s, s, s];
  } else if (mode === "breathing") {
    zColors = [
      rgbCss(color, alpha),
      rgbCss(color2, alpha * 0.85),
      rgbCss(color, alpha),
      rgbCss(color2, alpha * 0.85),
    ];
  } else {
    const s = rgbCss(color, alpha);
    zColors = [s, s, s, s];
  }

  const renderStick = (
    cx: number,
    cy: number,
    leftIdx: number,
    rightIdx: number,
    label: string
  ) => {
    const r = 28;
    const isLeftSel = mode === "zones" && selectedZone === leftIdx;
    const isRightSel = mode === "zones" && selectedZone === rightIdx;

    return (
      <g key={label}>
        {/* Left semicircle */}
        <path
          d={`M ${cx} ${cy - r} A ${r} ${r} 0 0 0 ${cx} ${cy + r}`}
          fill="none"
          stroke={zColors[leftIdx]}
          strokeWidth={isLeftSel ? 7 : 5}
          strokeLinecap="round"
          style={{ cursor: onSelectZone ? "pointer" : "default" }}
          onClick={() => onSelectZone?.(leftIdx)}
        />
        {/* Right semicircle */}
        <path
          d={`M ${cx} ${cy - r} A ${r} ${r} 0 0 1 ${cx} ${cy + r}`}
          fill="none"
          stroke={zColors[rightIdx]}
          strokeWidth={isRightSel ? 7 : 5}
          strokeLinecap="round"
          style={{ cursor: onSelectZone ? "pointer" : "default" }}
          onClick={() => onSelectZone?.(rightIdx)}
        />
        {/* Stick cap */}
        <circle cx={cx} cy={cy} r={17} fill="#1b1f26" stroke="#363c48" strokeWidth={1.5} />
        <circle cx={cx} cy={cy} r={11} fill="#252b34" />
      </g>
    );
  };

  return (
    <div
      style={{
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        padding: "8px 0 4px",
      }}
    >
      <svg
        width="210"
        height="82"
        viewBox="0 0 210 82"
        aria-label={t("LED Lighting")}
      >
        {renderStick(56, 41, 0, 1, "left")}
        {renderStick(154, 41, 2, 3, "right")}
      </svg>
    </div>
  );
};
