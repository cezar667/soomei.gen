"""Tema LovChurch para apps Flet.

Centraliza paletas e helpers de UI para serem reutilizados.
"""

import dataclasses
import flet as ft


@dataclasses.dataclass(frozen=True)
class Palette:
    PRIMARY: str
    PRIMARY_DARK: str
    SECONDARY: str
    ACCENT: str
    BG: str
    SURFACE: str
    SURFACE_ALT: str
    SUCCESS: str
    WARNING: str
    ERROR: str
    TEXT_PRIMARY: str
    TEXT_SECONDARY: str
    BORDER: str


DARK_PALETTE = Palette(
    PRIMARY="#FF3B73",
    PRIMARY_DARK="#C8265A",
    SECONDARY="#4C6FFF",
    ACCENT="#FFD166",
    BG="#050B18",
    SURFACE="#0B1220",
    SURFACE_ALT="#141B2F",
    SUCCESS="#22C55E",
    WARNING="#FACC15",
    ERROR="#EF4444",
    TEXT_PRIMARY="#F9FAFB",
    TEXT_SECONDARY="#9CA3AF",
    BORDER="#1F2937",
)

LIGHT_PALETTE = Palette(
    PRIMARY="#FF3B73",
    PRIMARY_DARK="#C8265A",
    SECONDARY="#4C6FFF",
    ACCENT="#FFD166",
    BG="#F7F9FC",
    SURFACE="#FFFFFF",
    SURFACE_ALT="#EFF2F8",
    SUCCESS="#22C55E",
    WARNING="#FACC15",
    ERROR="#EF4444",
    TEXT_PRIMARY="#0F172A",
    TEXT_SECONDARY="#475569",
    BORDER="#D5DEEB",
)

# Tema adicional (teal escuro inspirado no app_flet original)
TEAL_DARK_PALETTE = Palette(
    PRIMARY="#00838F",
    PRIMARY_DARK="#006978",
    SECONDARY="#4C6FFF",
    ACCENT="#FFD166",
    BG="#19222D",
    SURFACE="#212C3A",
    SURFACE_ALT="#243346",
    SUCCESS="#00C853",
    WARNING="#FACC15",
    ERROR="#E53935",
    TEXT_PRIMARY="#E6ECF2",
    TEXT_SECONDARY="#9AA8B8",
    BORDER="#2F3B4C",
)

# Tema claro teal (estilo app_flet claro)
TEAL_LIGHT_PALETTE = Palette(
    PRIMARY="#00838F",
    PRIMARY_DARK="#006978",
    SECONDARY="#4C6FFF",
    ACCENT="#FFD166",
    BG="#EDF1F5",
    SURFACE="#FAFBFD",
    SURFACE_ALT="#E8F1FB",
    SUCCESS="#00C853",
    WARNING="#FACC15",
    ERROR="#E53935",
    TEXT_PRIMARY="#1E2430",
    TEXT_SECONDARY="#5E6B7A",
    BORDER="#D2DAE4",
)


def themed_text(palette: Palette, text: str, size: int = 12, weight: str = "normal") -> ft.Text:
    return ft.Text(text, size=size, weight=weight, color=palette.TEXT_PRIMARY)


def placeholder_card(palette: Palette, title: str, desc: str) -> ft.Container:
    return ft.Container(
        bgcolor=palette.SURFACE,
        border=ft.border.all(1, palette.BORDER),
        border_radius=16,
        padding=20,
        content=ft.Column(
            [
                themed_text(palette, title, size=18, weight="w700"),
                ft.Text(desc, size=12, color=palette.TEXT_SECONDARY),
            ],
            spacing=8,
        ),
    )


def build_appbar(palette: Palette) -> ft.AppBar:
    return ft.AppBar(
        title=ft.Column(
            [
                ft.Text("Gravador NFC – soomei.cc", size=20, weight="w700", color=palette.TEXT_PRIMARY),
                ft.Text(
                    "Grave soomei.cc/{slug} em cartões NTAG NDEF usando o leitor ACR122U (PC/SC).",
                    size=12,
                    color=palette.TEXT_SECONDARY,
                ),
            ],
            spacing=2,
        ),
        center_title=False,
        bgcolor=ft.LinearGradient(
            begin=ft.alignment.center_left,
            end=ft.alignment.center_right,
            colors=[palette.PRIMARY, palette.PRIMARY_DARK],
        ),
        toolbar_height=70,
    )


def specs_row(palette: Palette) -> ft.Container:
    def chip(label: str, value: str) -> ft.Container:
        return ft.Container(
            bgcolor=palette.SURFACE_ALT,
            padding=ft.padding.symmetric(horizontal=12, vertical=10),
            border_radius=10,
            border=ft.border.all(1, palette.BORDER),
            content=ft.Column(
                [
                    ft.Text(label, size=10, weight="w600", color=palette.TEXT_SECONDARY),
                    ft.Text(value, size=12, weight="w600", color=palette.TEXT_PRIMARY),
                ],
                spacing=2,
            ),
        )

    return ft.Container(
        bgcolor=palette.SURFACE,
        border=ft.border.all(1, palette.BORDER),
        border_radius=16,
        padding=16,
        content=ft.ResponsiveRow(
            controls=[
                ft.Container(chip("Leitor", "ACR122U (PC/SC)"), col={"xs": 12, "sm": 4, "md": 3}),
                ft.Container(chip("Formato", "NDEF URI"), col={"xs": 12, "sm": 4, "md": 3}),
                ft.Container(chip("Tags", "NTAG21x"), col={"xs": 12, "sm": 4, "md": 3}),
            ],
            run_spacing=12,
        ),
    )
