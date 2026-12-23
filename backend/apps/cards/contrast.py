"""WCAG 2.x contrast, used to warn HR about brand colours unreadable on a template."""

AA_TEXT = 4.5
AA_UI = 3.0


def _channel(value: int) -> float:
    c = value / 255
    return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4


def luminance(hex_color: str) -> float:
    r, g, b = (int(hex_color[i : i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * _channel(r) + 0.7152 * _channel(g) + 0.0722 * _channel(b)


def contrast_ratio(a: str, b: str) -> float:
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def brand_contrast_warnings(company, template_version) -> list[str]:
    """Colours below AA are still usable — the card runtime darkens/lightens them —
    but the result will differ from the brand book, so HR should know."""
    warnings = []
    colors = {"główny": company.primary_color, "akcentu": company.accent_color}
    for background in template_version.backgrounds:
        for label, color in colors.items():
            ratio = contrast_ratio(color, background)
            if ratio < AA_UI:
                warnings.append(
                    f"Kolor {label} {color} ma niski kontrast z tłem szablonu {background} "
                    f"({ratio:.1f}:1). Na kartce zostanie automatycznie przyciemniony lub rozjaśniony."
                )
    return warnings
