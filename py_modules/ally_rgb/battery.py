"""Battery-reactive RGB color and effect calculation."""

from __future__ import annotations


def battery_gradient_color(capacity: int) -> tuple[int, int, int]:
    """Compute a smooth Red -> Yellow -> Green RGB gradient for 0..100%."""
    cap = max(0, min(100, int(capacity)))
    if cap <= 50:
        red = 255
        green = round(255 * (cap / 50.0))
        return (red, green, 0)
    red = round(255 * ((100 - cap) / 50.0))
    green = 255
    return (red, green, 0)


def battery_effect_for_state(
    capacity: int,
    status: str,
    charging_pulse: bool = True,
) -> tuple[str, tuple[int, int, int], tuple[int, int, int]]:
    """Return `(hw_mode, primary_color, secondary_color)` for battery mode.

    When charging and `charging_pulse` is enabled, uses hardware `breathing`
    between the battery gradient color and dim/off (or bright green when full).
    Otherwise uses `solid`.
    """
    color = battery_gradient_color(capacity)
    normalized_status = (status or "").strip().lower()

    if normalized_status == "full":
        return ("solid", (0, 255, 0), (0, 0, 0))

    if normalized_status == "charging" and charging_pulse:
        return ("breathing", color, (0, 0, 0))

    return ("solid", color, (0, 0, 0))
