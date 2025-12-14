"""Flet desktop app to write soomei.cc URLs onto NFC tags via ACR122U (PC/SC).

UI tematizada com a paleta LovChurch (tema em theme_lov.py). Lógica NFC permanece inalterada.
"""

from __future__ import annotations

import asyncio
import queue
import re
import threading
import time
from typing import Optional

import flet as ft
import ndef
from smartcard.Exceptions import CardConnectionException, NoCardException
from smartcard.System import readers

from nfc_writer import NFCWriter, NFCWriterError
from theme_lov import (
    DARK_PALETTE,
    LIGHT_PALETTE,
    TEAL_DARK_PALETTE,
    TEAL_LIGHT_PALETTE,
    placeholder_card,
    specs_row,
    themed_text,
    build_appbar,
)

BASE_URL = "https://soomei.cc/"

# Escolha da paleta:
# - LIGHT_PALETTE (LovChurch claro)
# - DARK_PALETTE (LovChurch escuro)
# - TEAL_DARK_PALETTE (teal escuro estilo app_flet original)
# - TEAL_LIGHT_PALETTE (teal claro estilo app_flet claro)
PALETTE = TEAL_LIGHT_PALETTE

# Atalhos de cor a partir da paleta escolhida (para facilitar uso no código)
LC_PRIMARY = PALETTE.PRIMARY
LC_PRIMARY_DARK = PALETTE.PRIMARY_DARK
LC_SECONDARY = PALETTE.SECONDARY
LC_ACCENT = PALETTE.ACCENT
LC_BG = PALETTE.BG
LC_SURFACE = PALETTE.SURFACE
LC_SURFACE_ALT = PALETTE.SURFACE_ALT
LC_SUCCESS = PALETTE.SUCCESS
LC_WARNING = PALETTE.WARNING
LC_ERROR = PALETTE.ERROR
LC_TEXT_PRIMARY = PALETTE.TEXT_PRIMARY
LC_TEXT_SECONDARY = PALETTE.TEXT_SECONDARY
LC_BORDER = PALETTE.BORDER


class AppState:
    def __init__(self) -> None:
        self.base_url = BASE_URL
        self.lock_password = ""
        self.worker: Optional[threading.Thread] = None
        self.status_queue: queue.Queue[str] = queue.Queue()
        self.busy = False


def form_card(
    slug_ref: ft.Ref[ft.TextField],
    url_display: ft.Text,
    on_change_slug,
    on_click_write,
    busy_flag: ft.Ref[ft.ProgressRing],
    on_click_random_slug,
    on_click_read,
) -> ft.Container:
    return ft.Container(
        bgcolor=LC_SURFACE,
        border=ft.border.all(1, LC_BORDER),
        border_radius=16,
        padding=20,
        content=ft.Column(
            controls=[
                themed_text(PALETTE, "Gravação", size=18, weight="w700"),
                ft.Row(
                    controls=[
                        themed_text(
                            PALETTE, "Informe o slug e grave a URL no cartão NFC.", size=12, weight="normal"
                        ),
                        ft.TextButton(
                            text="Slug aleatório (6)",
                            icon="autorenew",
                            style=ft.ButtonStyle(color=LC_ACCENT),
                            on_click=on_click_random_slug,
                        ),
                        ft.TextButton(
                            text="Ler cartão",
                            icon="credit_card",
                            style=ft.ButtonStyle(color=LC_SECONDARY),
                            on_click=on_click_read,
                        ),
                    ],
                    alignment="spaceBetween",
                ),
                ft.TextField(
                    ref=slug_ref,
                    label="Slug",
                    hint_text="ex.: cezar, abc123",
                    max_length=6,
                    border=ft.InputBorder.OUTLINE,
                    border_color=LC_BORDER,
                    focused_border_color=LC_PRIMARY,
                    color=LC_TEXT_PRIMARY,
                    cursor_color=LC_TEXT_PRIMARY,
                    label_style=ft.TextStyle(color=LC_TEXT_SECONDARY),
                    hint_style=ft.TextStyle(color=LC_TEXT_SECONDARY),
                    on_change=on_change_slug,
                    bgcolor=LC_SURFACE_ALT,
                ),
                themed_text(PALETTE, "URL a gravar", size=12, weight="w600"),
                ft.Container(
                    bgcolor=LC_SURFACE_ALT,
                    border_radius=10,
                    padding=ft.padding.symmetric(horizontal=12, vertical=10),
                    border=ft.border.all(1, LC_BORDER),
                    content=ft.Container(
                        bgcolor=LC_ACCENT,
                        border_radius=8,
                        padding=ft.padding.symmetric(horizontal=12, vertical=8),
                        content=url_display,
                    ),
                ),
                ft.Row(
                    controls=[
                        ft.ElevatedButton(
                            text="Gravar cartão",
                            icon="nfc",
                            bgcolor=LC_PRIMARY,
                            color=LC_TEXT_PRIMARY,
                            style=ft.ButtonStyle(
                                shape=ft.RoundedRectangleBorder(radius=10),
                                elevation=6,
                                overlay_color=LC_PRIMARY_DARK,
                            ),
                            on_click=on_click_write,
                            expand=True,
                        ),
                        ft.Container(busy_flag.current, visible=True),
                    ],
                    vertical_alignment="center",
                    spacing=12,
                ),
                themed_text(
                    PALETTE, "Aproxime o cartão do leitor quando solicitado.", size=11, weight="normal"
                ),
            ],
            spacing=12,
        ),
    )


def log_card(log_list: ft.ListView) -> ft.Container:
    return ft.Container(
        bgcolor=LC_SURFACE,
        border=ft.border.all(1, LC_BORDER),
        border_radius=16,
        padding=20,
        expand=True,
        content=ft.Column(
            controls=[
                themed_text(PALETTE, "Log de gravação", size=18, weight="w700"),
                log_list,
            ],
            spacing=12,
        ),
    )


def settings_card(state: AppState) -> ft.Container:
    return ft.Container(
        bgcolor=LC_SURFACE,
        border=ft.border.all(1, LC_BORDER),
        border_radius=16,
        padding=20,
        content=ft.Column(
            [
                themed_text(PALETTE, "Configurações", size=18, weight="w700"),
                themed_text(
                    PALETTE, "Defina a URL base e a senha de bloqueio para gravação.", size=12, weight="normal"
                ),
                ft.TextField(
                    label="URL base",
                    value=state.base_url,
                    hint_text="https://soomei.cc/",
                    border=ft.InputBorder.OUTLINE,
                    border_color=LC_BORDER,
                    focused_border_color=LC_PRIMARY,
                    color=LC_TEXT_PRIMARY,
                    cursor_color=LC_TEXT_PRIMARY,
                    label_style=ft.TextStyle(color=LC_TEXT_SECONDARY),
                    hint_style=ft.TextStyle(color=LC_TEXT_SECONDARY),
                    on_change=lambda e: setattr(state, "base_url", e.control.value.strip() or BASE_URL),
                    bgcolor=LC_SURFACE_ALT,
                ),
                ft.TextField(
                    label="Senha de bloqueio (gravar na tag)",
                    value=state.lock_password,
                    hint_text="Opcional",
                    password=True,
                    can_reveal_password=True,
                    border=ft.InputBorder.OUTLINE,
                    border_color=LC_BORDER,
                    focused_border_color=LC_PRIMARY,
                    color=LC_TEXT_PRIMARY,
                    cursor_color=LC_TEXT_PRIMARY,
                    label_style=ft.TextStyle(color=LC_TEXT_SECONDARY),
                    hint_style=ft.TextStyle(color=LC_TEXT_SECONDARY),
                    on_change=lambda e: setattr(state, "lock_password", e.control.value.strip()),
                    bgcolor=LC_SURFACE_ALT,
                ),
                themed_text(
                    PALETTE,
                    "A senha não é aplicada à tag nesta versão; apenas armazenada para futuras operações.",
                    size=11,
                    weight="normal",
                ),
            ],
            spacing=10,
        ),
    )


def main(page: ft.Page) -> None:
    state = AppState()

    page.title = "Gravador NFC - soomei.cc"
    page.window_icon = "lovNfc.ico"
    page.theme_mode = ft.ThemeMode.LIGHT
    page.bgcolor = LC_BG
    page.padding = 16
    page.appbar = build_appbar(PALETTE)
    page.theme = ft.Theme(
        color_scheme_seed=LC_PRIMARY,
        visual_density=ft.VisualDensity.COMPACT,
        font_family="Segoe UI",
    )

    slug_ref = ft.Ref[ft.TextField]()
    spinner_ref = ft.Ref[ft.ProgressRing]()
    spinner_ref.current = ft.ProgressRing(color=LC_PRIMARY, width=28, height=28, visible=False)

    url_display = ft.Text(
        value=state.base_url, color=LC_TEXT_PRIMARY, weight="w600", size=12, selectable=True
    )
    log_list = ft.ListView(spacing=6, auto_scroll=True, height=220, padding=10)

    def append_log(msg: str) -> None:
        color = LC_TEXT_SECONDARY
        if "erro" in msg.lower():
            color = LC_ERROR
        elif "sucesso" in msg.lower() or "concluida" in msg.lower():
            color = LC_SUCCESS
        elif "aviso" in msg.lower():
            color = LC_WARNING
        log_list.controls.append(ft.Text(msg, size=12, color=color, font_family="Consolas"))
        log_list.update()

    def set_busy(busy: bool) -> None:
        state.busy = busy
        spinner_ref.current.visible = busy
        slug_ref.current.disabled = busy
        page.update()

    def update_url(_=None) -> None:
        slug = (slug_ref.current.value or "").strip()
        url_display.value = state.base_url + slug
        url_display.update()

    def set_status(message: str, success: bool | None = None) -> None:
        if success is True:
            page.snack_bar = ft.SnackBar(ft.Text(message), bgcolor=LC_SUCCESS)
        elif success is False:
            page.snack_bar = ft.SnackBar(ft.Text(message), bgcolor=LC_ERROR)
        else:
            page.snack_bar = ft.SnackBar(ft.Text(message), bgcolor=LC_PRIMARY_DARK)
        page.snack_bar.open = True
        page.update()

    def validate_slug(slug: str) -> bool:
        if not slug:
            set_status("Slug não pode ser vazio.", False)
            return False
        if not re.fullmatch(r"[A-Za-z0-9_-]+", slug):
            set_status("Use apenas letras, números, hífen ou underline.", False)
            return False
        if len(slug) != 6:
            set_status("Slug deve ter exatamente 6 caracteres.", False)
            return False
        return True

    def process_status_queue() -> None:
        updated = False
        while True:
            try:
                msg = state.status_queue.get_nowait()
            except queue.Empty:
                break
            if msg == "__enable_button__":
                set_busy(False)
                continue
            lowered = msg.lower()
            if "erro" in lowered:
                set_status(msg, False)
            elif "concluida" in lowered or "sucesso" in lowered:
                set_status(msg, True)
            append_log(msg)
            updated = True
        if updated:
            page.update()

    async def poll_status() -> None:
        while True:
            process_status_queue()
            await asyncio.sleep(0.15)

    def writer_thread(url: str) -> None:
        writer = NFCWriter(status_callback=lambda m: state.status_queue.put(m))
        try:
            writer.write_url(url)
        except NFCWriterError as exc:
            state.status_queue.put(f"Erro: {exc}")
        except Exception as exc:  # pragma: no cover
            state.status_queue.put(f"Erro inesperado: {exc}")
        finally:
            state.status_queue.put("__enable_button__")

    def on_click_write(_: ft.ControlEvent) -> None:
        if state.busy:
            return
        slug = (slug_ref.current.value or "").strip()
        if not validate_slug(slug):
            return
        url = state.base_url + slug
        append_log(f"Iniciando gravação para {url}")
        set_status("Aproxime o cartão do leitor...", None)
        set_busy(True)
        state.worker = threading.Thread(target=writer_thread, args=(url,), daemon=True)
        state.worker.start()

    def on_click_random_slug(_: ft.ControlEvent) -> None:
        import random
        import string

        slug = "".join(random.choices(string.ascii_letters + string.digits, k=6))
        slug_ref.current.value = slug
        slug_ref.current.update()
        update_url()

    def pick_reader():
        rdrs = readers()
        if not rdrs:
            raise NFCWriterError("Nenhum leitor PC/SC encontrado.")
        for r in rdrs:
            if "ACR122" in r.name.upper():
                return r
        return rdrs[0]

    def read_page(connection, page: int, retries: int = 2) -> bytes:
        apdu = [0xFF, 0xB0, 0x00, page, 0x04]
        last_exc: Optional[Exception] = None
        for _ in range(retries + 1):
            try:
                data, sw1, sw2 = connection.transmit(apdu)
                if (sw1, sw2) == (0x90, 0x00):
                    return bytes(data)
                last_exc = NFCWriterError(f"Falha na leitura (SW1SW2={sw1:02X}{sw2:02X})")
            except Exception as exc:
                last_exc = exc
        if last_exc:
            raise last_exc
        raise NFCWriterError("Falha na leitura da página.")

    def read_bytes(connection, start_page: int, pages: int) -> bytes:
        out = []
        for i in range(pages):
            out.extend(read_page(connection, start_page + i))
        return bytes(out)

    def parse_ndef(payload: bytes) -> str:
        if 0x03 not in payload:
            return ""
        try:
            idx = payload.index(0x03)
            if idx + 1 >= len(payload):
                return ""
            length = payload[idx + 1]
            if length == 0xFF:
                return ""
            start = idx + 2
            end = start + length
            ndef_bytes = payload[start:end]
            records = list(ndef.message_decoder(ndef_bytes))
            parts = []
            for rec in records:
                if isinstance(rec, ndef.UriRecord):
                    parts.append(f"URI: {rec.uri}")
                else:
                    parts.append(str(rec))
            return "\n".join(parts)
        except Exception:
            return ""

    def read_card_thread():
        try:
            state.status_queue.put("Aproxime o cartão do leitor para leitura...")
            rdr = pick_reader()
            conn = rdr.createConnection()
            while True:
                try:
                    conn.connect()
                    break
                except NoCardException:
                    time.sleep(0.3)
                except CardConnectionException:
                    time.sleep(0.3)
            state.status_queue.put("Tag detectada. Lendo conteúdo...")
            try:
                data = read_bytes(conn, 3, 32)
            except Exception as exc:
                state.status_queue.put(f"Erro ao ler cartão (segure a tag e tente novamente): {exc}")
                return

            if not data:
                state.status_queue.put("Não foi possível ler a memória da tag.")
                return

            cc_valid = data and data[0] == 0xE1
            if not cc_valid:
                state.status_queue.put("Cartão sem NDEF ou não formatado.")
                return

            ndef_payload = data[4:]
            txt = parse_ndef(ndef_payload)
            if not txt:
                state.status_queue.put("Cartão vazio ou sem registro NDEF.")
            else:
                state.status_queue.put(f"Conteúdo NDEF:\n{txt}")
        except Exception as exc:
            state.status_queue.put(f"Erro ao ler cartão: {exc}")
        finally:
            state.status_queue.put("__enable_button__")

    def on_click_read(_: ft.ControlEvent) -> None:
        if state.busy:
            return
        set_busy(True)
        append_log("Iniciando leitura do cartão...")
        state.worker = threading.Thread(target=read_card_thread, daemon=True)
        state.worker.start()

    form = form_card(
        slug_ref, url_display, update_url, on_click_write, spinner_ref, on_click_random_slug, on_click_read
    )
    logs = log_card(log_list)

    single_view = ft.ResponsiveRow(
        controls=[
            ft.Container(form, col={"xs": 12, "sm": 12, "md": 6}),
            ft.Container(logs, col={"xs": 12, "sm": 12, "md": 6}),
        ],
        run_spacing=12,
    )
    placeholder_batch = placeholder_card(
        PALETTE,
        "Cartões em lote",
        "Fluxo de lote com slug por tag. (Interface dedicada ainda não implementada nesta versão.)",
    )
    settings_view = settings_card(state)

    content_holder = ft.Container(content=single_view, expand=True)

    def on_tab_change(e: ft.ControlEvent) -> None:
        idx = e.control.selected_index
        if idx == 0:
            content_holder.content = single_view
        elif idx == 1:
            content_holder.content = placeholder_batch
        else:
            content_holder.content = settings_view
        page.update()

    tabs = ft.Tabs(
        selected_index=0,
        on_change=on_tab_change,
        tabs=[
            ft.Tab(text="Cartão único", icon="nfc"),
            ft.Tab(text="Lote", icon="layers"),
            ft.Tab(text="Configurações", icon="settings"),
        ],
        indicator_color=LC_ACCENT,
        label_color=LC_TEXT_PRIMARY,
        unselected_label_color=LC_TEXT_SECONDARY,
        divider_color=LC_BORDER,
        scrollable=False,
    )

    page.add(
        specs_row(PALETTE),
        tabs,
        content_holder,
    )

    page.run_task(poll_status)


if __name__ == "__main__":
    ft.app(target=main, assets_dir="img")
