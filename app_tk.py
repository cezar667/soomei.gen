"""Tkinter desktop app to write soomei.cc URLs onto NFC tags via ACR122U (PC/SC).

Uses pyscard to interact with the reader through the standard CCID driver.
The NFC I/O runs in a background thread so the UI stays responsive.
"""

from __future__ import annotations

import re
import threading
import tkinter as tk
from tkinter import messagebox, scrolledtext, ttk

from PIL import Image, ImageDraw, ImageTk

from nfc_writer import NFCWriter, NFCWriterError

BASE_URL = "https://soomei.cc/"


class NFCWriterApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Gravador NFC - soomei.cc")
        self.root.geometry("640x560")
        self.root.minsize(600, 520)

        # Palette + fonts (Material-inspired, corporate look).
        self.colors = {
            "bg": "#0b1428",
            "card": "#0f1d34",
            "card_border": "#152a46",
            "accent": "#22c55e",
            "accent_dark": "#16a34a",
            "muted": "#9aa4b5",
            "text": "#e8edf5",
            "chip_bg": "#12303d",
            "chip_text": "#5eead4",
            "pill_bg": "#134f35",
        }
        self.fonts = {
            "title": ("Segoe UI Semibold", 22),
            "subtitle": ("Segoe UI", 11),
            "label": ("Segoe UI Semibold", 10),
            "body": ("Segoe UI", 10),
            "mono": ("Consolas", 11, "bold"),
        }

        self.root.configure(bg=self.colors["bg"])

        self.slug_var = tk.StringVar()
        self.url_var = tk.StringVar(value=BASE_URL)
        self.slug_var.trace_add("write", self._update_url)

        self.worker_thread: threading.Thread | None = None

        self._build_layout()
        self.log("Aplicacao iniciada. Conecte o leitor ACR122U (driver PC/SC) e insira um slug.")

    def _build_layout(self) -> None:
        c = self.colors
        f = self.fonts
        main = tk.Frame(self.root, bg=c["bg"], padx=20, pady=20)
        main.pack(fill="both", expand=True)

        # Hero section
        hero = tk.Frame(main, bg=c["card"], highlightbackground=c["card_border"], highlightthickness=1, padx=18, pady=18)
        hero.pack(fill="x", pady=(0, 14))
        badge = tk.Label(
            hero,
            text="NFC Writer",
            bg=c["chip_bg"],
            fg=c["chip_text"],
            font=("Consolas", 9, "bold"),
            padx=10,
            pady=4,
        )
        badge.pack(anchor="w", pady=(0, 8))

        title = tk.Label(hero, text="Gravar URL em cartao NFC", bg=c["card"], fg=c["text"], font=f["title"])
        title.pack(anchor="w")
        subtitle = tk.Label(
            hero,
            text="Escreva soomei.cc/{slug} em NTAG NDEF usando o ACR122U (PC/SC).",
            bg=c["card"],
            fg=c["muted"],
            font=f["subtitle"],
        )
        subtitle.pack(anchor="w", pady=(4, 10))

        stats = tk.Frame(hero, bg=c["card"])
        stats.pack(fill="x", pady=(6, 0))
        for label, value in [
            ("Leitor", "ACR122U (PC/SC)"),
            ("Formato", "NDEF URI"),
            ("Tags", "NTAG21x"),
        ]:
            card = tk.Frame(stats, bg="#101f39", padx=10, pady=8)
            card.pack(side="left", padx=(0, 10))
            tk.Label(card, text=label, bg="#101f39", fg=c["muted"], font=("Segoe UI", 9, "bold")).pack(anchor="w")
            tk.Label(card, text=value, bg="#101f39", fg=c["accent"], font=("Consolas", 11)).pack(anchor="w")

        # Form card
        form = tk.Frame(main, bg=c["card"], highlightbackground=c["card_border"], highlightthickness=1, padx=18, pady=18)
        form.pack(fill="x", pady=(6, 12))

        tk.Label(form, text="Slug", bg=c["card"], fg=c["muted"], font=f["label"]).grid(row=0, column=0, sticky="w")
        slug_entry = tk.Entry(
            form,
            textvariable=self.slug_var,
            font=("Segoe UI", 12),
            bg="#0c1b31",
            fg=c["text"],
            insertbackground=c["text"],
            relief="flat",
        )
        slug_entry.grid(row=1, column=0, sticky="ew", pady=(4, 12))
        slug_entry.focus()

        tk.Label(form, text="URL a gravar", bg=c["card"], fg=c["muted"], font=f["label"]).grid(
            row=2, column=0, sticky="w"
        )
        pill = tk.Frame(form, bg=c["pill_bg"], padx=10, pady=8)
        pill.grid(row=3, column=0, sticky="ew", pady=(6, 12))
        tk.Label(pill, textvariable=self.url_var, bg=c["pill_bg"], fg="#e0f2fe", font=f["mono"]).pack(anchor="w")

        form.columnconfigure(0, weight=1)

        # Primary action button
        self.write_button = tk.Button(
            main,
            text="Gravar cartao",
            command=self._start_write,
            bg=c["accent"],
            fg="#03111f",
            activebackground=c["accent_dark"],
            activeforeground="#03111f",
            font=("Segoe UI Semibold", 12),
            relief="flat",
            padx=16,
            pady=12,
            bd=0,
            highlightthickness=0,
        )
        self.write_button.pack(pady=12, fill="x")

        # Status + log
        status_card = tk.Frame(main, bg=c["card"], highlightbackground=c["card_border"], highlightthickness=1, padx=14, pady=14)
        status_card.pack(fill="both", expand=True, pady=(6, 0))

        self.status_display = StatusDisplay(status_card, palette=self.colors)
        self.status_display.frame.pack(fill="x")

        tk.Label(status_card, text="Log", bg=c["card"], fg=c["muted"], font=f["label"]).pack(anchor="w", pady=(12, 4))

        self.log_widget = scrolledtext.ScrolledText(
            status_card,
            height=8,
            font=("Consolas", 10),
            background="#0a1224",
            foreground="#e2e8f0",
            insertbackground="#e2e8f0",
            borderwidth=0,
            relief="flat",
            wrap="word",
            state="disabled",
        )
        self.log_widget.pack(fill="both", expand=True, pady=(2, 0))

    def _update_url(self, *_: object) -> None:
        slug = self.slug_var.get().strip()
        self.url_var.set(BASE_URL + slug)

    def _start_write(self) -> None:
        slug = self.slug_var.get().strip()
        if not slug:
            messagebox.showerror("Slug invalido", "Informe um slug. Ele nao pode ser vazio.")
            self.log("Erro: slug vazio.")
            return
        if not re.fullmatch(r"[A-Za-z0-9_-]+", slug):
            messagebox.showerror(
                "Slug invalido", "Use apenas letras, numeros, hifen ou underline. Nao use espacos."
            )
            self.log("Erro: slug contem caracteres invalidos.")
            return

        if self.worker_thread and self.worker_thread.is_alive():
            messagebox.showinfo("Aguarde", "Ja existe uma gravacao em andamento.")
            return

        url = BASE_URL + slug
        self.log(f"Iniciando gravacao para {url}")
        self.status_display.show_waiting("Aproxime o cartao do leitor...")
        self.write_button.configure(state=tk.DISABLED)

        self.worker_thread = threading.Thread(
            target=self._write_card_worker, args=(url,), daemon=True
        )
        self.worker_thread.start()

    def _write_card_worker(self, url: str) -> None:
        writer = NFCWriter(status_callback=self.log_async)
        try:
            writer.write_url(url)
        except NFCWriterError as exc:
            self.log_async(f"Erro: {exc}")
            self.status_display.show_error(str(exc))
        except Exception as exc:  # pragma: no cover - defensive catch
            self.log_async(f"Erro inesperado: {exc}")
            self.status_display.show_error("Erro inesperado.")
        finally:
            self.root.after(0, lambda: self.write_button.configure(state=tk.NORMAL))

    def log(self, message: str) -> None:
        """Append a message to the log area and auto-scroll."""

        self.log_widget.configure(state="normal")
        self.log_widget.insert("end", f"{message}\n")
        self.log_widget.see("end")
        self.log_widget.configure(state="disabled")

    def log_async(self, message: str) -> None:
        """Schedule a log message from worker threads into the Tk mainloop."""

        lowered = message.lower()
        if "aproxime" in lowered:
            self.root.after(0, lambda: self.status_display.show_waiting(message))
        elif "tag detectada" in lowered:
            self.root.after(0, lambda: self.status_display.show_detected(message))
        elif "gravacao concluida" in lowered or "concluida" in lowered:
            self.root.after(0, lambda: self.status_display.show_success(message))
        elif "erro" in lowered:
            self.root.after(0, lambda: self.status_display.show_error(message))

        self.root.after(0, self.log, message)

    def run(self) -> None:
        self.root.mainloop()


class StatusDisplay:
    """Animated status widget with GIF-like effect for waiting state."""

    def __init__(self, parent: tk.Widget, palette: Optional[dict[str, str]] = None) -> None:
        self.parent = parent
        palette = palette or {}
        self.card_bg = palette.get("card", "#0d162c")
        self.text_primary = palette.get("text", "#e5e7eb")
        self.text_muted = palette.get("muted", "#9ca3af")
        self.accent = palette.get("accent", "#22c55e")
        self.warn = "#f97316"

        self.frame = tk.Frame(parent, bg=self.card_bg, padx=10, pady=10)

        container = tk.Frame(self.frame, bg=self.card_bg)
        container.pack(fill="x")

        self._canvas = tk.Label(
            container,
            background=self.card_bg,
            width=120,
            height=120,
        )
        self._canvas.pack(side="left", padx=(0, 12))

        text_area = tk.Frame(container, bg=self.card_bg)
        text_area.pack(side="left", fill="both", expand=True)

        self._title = tk.Label(
            text_area,
            text="Aguardando acao",
            bg=self.card_bg,
            fg=self.text_primary,
            font=("Segoe UI", 13, "bold"),
            anchor="w",
            justify="left",
        )
        self._title.pack(anchor="w")
        self._subtitle = tk.Label(
            text_area,
            text="Clique em Gravar cartao para iniciar",
            bg=self.card_bg,
            fg=self.text_muted,
            font=("Segoe UI", 10),
            anchor="w",
            justify="left",
            wraplength=340,
        )
        self._subtitle.pack(anchor="w", pady=(4, 0))

        self._frames: list[ImageTk.PhotoImage] = []
        self._anim_after: Optional[str] = None
        self._frame_index = 0
        self._make_waiting_frames()

    def _make_waiting_frames(self) -> None:
        """Generate simple pulsing ring frames."""
        size = 130
        inner = 34
        ring = 8
        frames: list[ImageTk.PhotoImage] = []
        for i in range(12):
            img = Image.new("RGBA", (size, size), (13, 22, 44, 255))
            draw = ImageDraw.Draw(img)
            # Base ring
            draw.ellipse(
                (size / 2 - inner, size / 2 - inner, size / 2 + inner, size / 2 + inner),
                outline=(56, 189, 248, 40),
                width=ring,
            )
            # Highlight arc
            start = i * 30
            draw.arc(
                (size / 2 - inner, size / 2 - inner, size / 2 + inner, size / 2 + inner),
                start=start,
                end=start + 200,
                fill=(34, 211, 238, 255),
                width=ring,
            )
            frames.append(ImageTk.PhotoImage(img))
        self._frames = frames

    def _start_animation(self) -> None:
        if not self._frames:
            return
        self._stop_animation()
        self._canvas.configure(text="", image="", background=self.card_bg)
        self._animate()

    def _animate(self) -> None:
        if not self._frames:
            return
        self._canvas.configure(image=self._frames[self._frame_index])
        self._frame_index = (self._frame_index + 1) % len(self._frames)
        self._anim_after = self._canvas.after(80, self._animate)

    def _stop_animation(self) -> None:
        if self._anim_after:
            try:
                self._canvas.after_cancel(self._anim_after)
            except Exception:
                pass
            self._anim_after = None

    def show_waiting(self, message: str) -> None:
        self._start_animation()
        self._title.configure(text="Aproxime o cartao do leitor...")
        self._subtitle.configure(text=message)

    def show_detected(self, message: str) -> None:
        self._stop_animation()
        self._canvas.configure(
            image="", background=self.card_bg, text="[ OK ]", font=("Consolas", 18), fg=self.accent
        )
        self._title.configure(text="Tag detectada.")
        self._subtitle.configure(text=message)

    def show_success(self, message: str) -> None:
        self._stop_animation()
        self._canvas.configure(
            image="", background=self.card_bg, text="SUCESSO", font=("Consolas", 18), fg=self.accent
        )
        self._title.configure(text="Gravacao concluida com sucesso.")
        self._subtitle.configure(text=message)

    def show_error(self, message: str) -> None:
        self._stop_animation()
        self._canvas.configure(
            image="", background=self.card_bg, text="ERRO", font=("Consolas", 18), fg=self.warn
        )
        self._title.configure(text="Erro na gravacao.")
        self._subtitle.configure(text=message)


if __name__ == "__main__":
    root = tk.Tk()
    app = NFCWriterApp(root)
    app.run()
