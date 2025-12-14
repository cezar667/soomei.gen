"""PC/SC NFC writer for ACR122U using pyscard to program NDEF URI records.

This version uses the standard CCID driver (PC/SC) instead of libusb/nfcpy.
It writes an NDEF URI TLV into NTAG21x tags (e.g., NTAG213/215) by issuing
MIFARE Ultralight READ/WRITE commands through the ACR122U PC/SC interface.
"""

from __future__ import annotations

import time
from typing import Callable, Iterable, Optional

import ndef
from smartcard.Exceptions import CardConnectionException, NoCardException
from smartcard.System import readers


class NFCWriterError(Exception):
    """Raised when the writer cannot complete the requested operation."""


class NFCWriter:
    def __init__(self, status_callback: Optional[Callable[[str], None]] = None) -> None:
        """Create a writer.

        Args:
            status_callback: optional callable invoked with human-readable
                status updates (e.g., to feed a GUI log). Called from the
                worker thread; caller must handle thread safety.
        """

        self._status_callback = status_callback

    def _emit(self, message: str) -> None:
        """Send status updates without failing the write flow."""

        if self._status_callback is None:
            return
        try:
            self._status_callback(message)
        except Exception:
            # Status updates must not break the main flow.
            pass

    def write_url(self, url: str, timeout: Optional[float] = None) -> None:
        """Write a single URI record to the next NDEF tag presented.

        Uses PC/SC (CCID) commands through the ACR122U reader. The tag is
        expected to be an NTAG21x already formatted for NDEF (common default).

        Args:
            url: Full URL to be stored as an NDEF URI record.
            timeout: Optional timeout (seconds) to stop waiting for a tag.

        Raises:
            NFCWriterError: on connectivity issues, unsupported tags, or
                write failures.
        """

        if not url:
            raise NFCWriterError("URL vazia fornecida para gravacao.")

        # Build NDEF TLV: 0x03 <len> <ndef message> 0xFE
        try:
            ndef_bytes = b"".join(ndef.message_encoder([ndef.UriRecord(url)]))
        except Exception as exc:
            raise NFCWriterError(f"Erro ao preparar a mensagem NDEF: {exc}")

        if len(ndef_bytes) >= 0xFF:
            raise NFCWriterError("Mensagem muito grande para TLV curto (len >= 255).")

        tlv = bytes([0x03, len(ndef_bytes)]) + ndef_bytes + b"\xFE"
        padding = (4 - (len(tlv) % 4)) % 4
        payload = tlv + b"\x00" * padding

        rdr = self._pick_reader()
        self._emit(f"Usando leitor: {rdr.name}")
        self._emit("Aproxime o cartao do leitor.")

        connection = self._wait_for_card(rdr, timeout)
        self._emit("Tag detectada.")

        # Validate NDEF capability container at page 3 (CC bytes).
        cc_bytes = self._read_page(connection, 3)
        if len(cc_bytes) != 4 or cc_bytes[0] != 0xE1:
            raise NFCWriterError("Tag nao parece NDEF (CC invalido).")
        capacity_bytes = cc_bytes[2] * 8  # MLe field in 8-byte units (per NDEF spec).
        if capacity_bytes and len(tlv) > capacity_bytes:
            raise NFCWriterError(
                f"Mensagem excede a capacidade declarada ({capacity_bytes} bytes)."
            )

        start_page = 4  # NTAG data area starts here for NDEF.
        for offset in range(0, len(payload), 4):
            page = start_page + (offset // 4)
            chunk = payload[offset : offset + 4]
            self._write_page(connection, page, chunk)

        # Basic verification: read back the written region and compare TLV.
        written = self._read_bytes(connection, start_page, len(tlv))
        if written[: len(tlv)] != tlv:
            raise NFCWriterError("Verificacao falhou: dados lidos divergem.")

        self._emit("Gravacao concluida com sucesso.")

    # PC/SC helpers -----------------------------------------------------
    def _pick_reader(self):
        rdrs = readers()
        if not rdrs:
            raise NFCWriterError("Nenhum leitor PC/SC encontrado.")

        # Prefer ACR122 devices if present.
        for rdr in rdrs:
            if "ACR122" in rdr.name.upper():
                return rdr
        return rdrs[0]

    def _wait_for_card(self, rdr, timeout: Optional[float]) :
        start = time.time()
        connection = rdr.createConnection()
        while True:
            try:
                connection.connect()
                return connection
            except NoCardException:
                if timeout and (time.time() - start) > timeout:
                    raise NFCWriterError("Tempo limite atingido sem detectar tag.")
                time.sleep(0.3)
            except CardConnectionException as exc:
                # Common when no card present; keep waiting unless timed out.
                if timeout and (time.time() - start) > timeout:
                    raise NFCWriterError(
                        f"Tempo limite atingido aguardando tag. Detalhe: {exc}"
                    )
                time.sleep(0.3)

    def _read_page(self, connection, page: int) -> bytes:
        # APDU: FF B0 00 <page> 04  (MIFARE Ultralight READ)
        apdu = [0xFF, 0xB0, 0x00, page, 0x04]
        data, sw1, sw2 = connection.transmit(apdu)
        self._check_sw(sw1, sw2, f"leitura pagina {page}")
        return bytes(data)

    def _read_bytes(self, connection, start_page: int, length: int) -> bytes:
        pages_needed = (length + 3) // 4
        out: list[int] = []
        for i in range(pages_needed):
            page = start_page + i
            out.extend(self._read_page(connection, page))
        return bytes(out[:length])

    def _write_page(self, connection, page: int, data: Iterable[int]) -> None:
        chunk = list(data)
        if len(chunk) != 4:
            raise NFCWriterError("Tamanho de escrita invalido; sao 4 bytes por pagina.")
        # APDU: FF D6 00 <page> 04 [data4]
        apdu = [0xFF, 0xD6, 0x00, page, 0x04] + chunk
        _, sw1, sw2 = connection.transmit(apdu)
        self._check_sw(sw1, sw2, f"gravacao pagina {page}")

    @staticmethod
    def _check_sw(sw1: int, sw2: int, context: str) -> None:
        if (sw1, sw2) != (0x90, 0x00):
            raise NFCWriterError(f"Falha em {context}: SW1SW2={sw1:02X}{sw2:02X}")
