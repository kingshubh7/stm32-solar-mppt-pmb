#!/usr/bin/env python3
"""
Pure-Python zero-dependency vector PDF 1.4 generator for:
  ESP32-S3 <-> STM32G0B1 Solar MPPT PMB Connection Diagram (v1.0 / v2.0 / v3.0)
Page 1 (A4 Landscape 842x595 pt): Full color-coded wiring diagram (v3.0, v2.0, v1.0).
Page 2 (A4 Landscape 842x595 pt): Exact pin-to-pin tables, safety rules, Modbus & REST reference.
"""

from __future__ import annotations

import os
import zlib

OUT_PDF = "/data/user/0/ai.antigem/files/home/projects/stm32-solar-mppt-pmb/docs/ESP32S3_STM32_Solar_PMB_Wiring.pdf"
PW, PH = 842.0, 595.0  # A4 Landscape (pt)


def rgb(hex_str: str):
    h = hex_str.lstrip("#")
    return (int(h[0:2], 16) / 255.0, int(h[2:4], 16) / 255.0, int(h[4:6], 16) / 255.0)


def esc(s: str) -> str:
    return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


class Page:
    def __init__(self, w: float = PW, h: float = PH):
        self.w, self.h = w, h
        self.ops: list[str] = []

    def y(self, top_y: float) -> float:
        # Convert top-down coordinates to PDF bottom-up coordinates
        return self.h - top_y

    def stroke_rgb(self, col: str):
        r, g, b = rgb(col)
        self.ops.append(f"{r:.3f} {g:.3f} {b:.3f} RG")

    def fill_rgb(self, col: str):
        r, g, b = rgb(col)
        self.ops.append(f"{r:.3f} {g:.3f} {b:.3f} rg")

    def rect(self, x, ty, w, h, fill=None, stroke=None, lw=1.0, r=0.0):
        # Clean rounded or square rect
        by = self.y(ty + h)
        if r <= 0:
            self.ops.append(f"{lw:.2f} w")
            if fill and stroke:
                self.fill_rgb(fill); self.stroke_rgb(stroke)
                self.ops.append(f"{x:.2f} {by:.2f} {w:.2f} {h:.2f} re B")
            elif fill:
                self.fill_rgb(fill)
                self.ops.append(f"{x:.2f} {by:.2f} {w:.2f} {h:.2f} re f")
            elif stroke:
                self.stroke_rgb(stroke)
                self.ops.append(f"{x:.2f} {by:.2f} {w:.2f} {h:.2f} re S")
            return
        k = r * 0.5523
        p = [
            f"{x + r:.2f} {by:.2f} m",
            f"{x + w - r:.2f} {by:.2f} l",
            f"{x + w - r + k:.2f} {by:.2f} {x + w:.2f} {by + r - k:.2f} {x + w:.2f} {by + r:.2f} c",
            f"{x + w:.2f} {by + h - r:.2f} l",
            f"{x + w:.2f} {by + h - r + k:.2f} {x + w - r + k:.2f} {by + h:.2f} {x + w - r:.2f} {by + h:.2f} c",
            f"{x + r:.2f} {by + h:.2f} l",
            f"{x + r - k:.2f} {by + h:.2f} {x:.2f} {by + h - r + k:.2f} {x:.2f} {by + h - r:.2f} c",
            f"{x:.2f} {by + r:.2f} l",
            f"{x:.2f} {by + r - k:.2f} {x + r - k:.2f} {by:.2f} {x + r:.2f} {by:.2f} c h",
        ]
        self.ops.append(f"{lw:.2f} w")
        if fill and stroke:
            self.fill_rgb(fill); self.stroke_rgb(stroke); self.ops.extend(p); self.ops.append("B")
        elif fill:
            self.fill_rgb(fill); self.ops.extend(p); self.ops.append("f")
        elif stroke:
            self.stroke_rgb(stroke); self.ops.extend(p); self.ops.append("S")

    def circle(self, cx, tcy, rad, fill=None, stroke=None, lw=1.0):
        cy = self.y(tcy)
        k = rad * 0.5523
        self.ops.append(f"{lw:.2f} w")
        p = [
            f"{cx + rad:.2f} {cy:.2f} m",
            f"{cx + rad:.2f} {cy + k:.2f} {cx + k:.2f} {cy + rad:.2f} {cx:.2f} {cy + rad:.2f} c",
            f"{cx - k:.2f} {cy + rad:.2f} {cx - rad:.2f} {cy + k:.2f} {cx - rad:.2f} {cy:.2f} c",
            f"{cx - rad:.2f} {cy - k:.2f} {cx - k:.2f} {cy - rad:.2f} {cx:.2f} {cy - rad:.2f} c",
            f"{cx + k:.2f} {cy - rad:.2f} {cx + rad:.2f} {cy - k:.2f} {cx + rad:.2f} {cy:.2f} c h",
        ]
        if fill and stroke:
            self.fill_rgb(fill); self.stroke_rgb(stroke); self.ops.extend(p); self.ops.append("B")
        elif fill:
            self.fill_rgb(fill); self.ops.extend(p); self.ops.append("f")
        elif stroke:
            self.stroke_rgb(stroke); self.ops.extend(p); self.ops.append("S")

    def line(self, x1, ty1, x2, ty2, col="#ffffff", lw=1.5, dash=None):
        self.ops.append("q")
        self.stroke_rgb(col)
        self.ops.append(f"{lw:.2f} w 1 J")
        if dash:
            self.ops.append(f"[{dash[0]} {dash[1]}] 0 d")
        self.ops.append(f"{x1:.2f} {self.y(ty1):.2f} m {x2:.2f} {self.y(ty2):.2f} l S Q")

    def polyline(self, pts, col="#ffffff", lw=1.5, dash=None):
        self.ops.append("q")
        self.stroke_rgb(col)
        self.ops.append(f"{lw:.2f} w 1 J 1 j")
        if dash:
            self.ops.append(f"[{dash[0]} {dash[1]}] 0 d")
        p = [f"{pts[0][0]:.2f} {self.y(pts[0][1]):.2f} m"]
        for x, ty in pts[1:]:
            p.append(f"{x:.2f} {self.y(ty):.2f} l")
        self.ops.extend(p)
        self.ops.append("S Q")

    def _est_w(self, txt: str, size: float, font: str) -> float:
        factor = 0.60 if font.startswith("F3") else (0.55 if font == "F2" else 0.51)
        return len(txt) * size * factor

    def text(self, x, ty, txt: str, size=9.0, col="#eef2f6", font="F1", align="left"):
        if align == "center":
            x -= self._est_w(txt, size, font) / 2.0
        elif align == "right":
            x -= self._est_w(txt, size, font)
        self.fill_rgb(col)
        self.ops.append(f"BT /{font} {size:.2f} Tf 1 0 0 1 {x:.2f} {self.y(ty):.2f} Tm ({esc(txt)}) Tj ET")

    def badge(self, cx, tcy, num: str, bg="#22c55e", fg="#052e16"):
        self.circle(cx, tcy, 6.2, fill=bg)
        self.text(cx, tcy + 2.6, num, size=7.8, col=fg, font="F2", align="center")

    def stream(self) -> bytes:
        return "\n".join(self.ops).encode("latin-1", "replace")


def write_pdf(pages: list[Page], out_path: str):
    objs: list[bytes] = []

    def add_obj(body: bytes) -> int:
        objs.append(body)
        return len(objs)

    f1 = add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    f2 = add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>")
    f3 = add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Courier-Bold /Encoding /WinAnsiEncoding >>")

    page_ids = []
    pages_placeholder = add_obj(b"")  # will fill later

    for pg in pages:
        raw = pg.stream()
        comp = zlib.compress(raw, level=9)
        content_id = add_obj(
            f"<< /Length {len(comp)} /Filter /FlateDecode >>\nstream\n".encode() + comp + b"\nendstream"
        )
        pid = add_obj(
            (
                f"<< /Type /Page /Parent {pages_placeholder} 0 R "
                f"/MediaBox [0 0 {pg.w:.0f} {pg.h:.0f}] "
                f"/Resources << /Font << /F1 {f1} 0 R /F2 {f2} 0 R /F3 {f3} 0 R >> >> "
                f"/Contents {content_id} 0 R >>"
            ).encode()
        )
        page_ids.append(pid)

    kids = " ".join(f"{i} 0 R" for i in page_ids)
    objs[pages_placeholder - 1] = f"<< /Type /Pages /Kids [{kids}] /Count {len(page_ids)} >>".encode()
    catalog_id = add_obj(f"<< /Type /Catalog /Pages {pages_placeholder} 0 R >>".encode())
    info_id = add_obj(
        b"<< /Title (ESP32-S3 to STM32G0B1 Solar MPPT PMB Wiring Diagram) "
        b"/Author (STM32 Solar PMB Suite v5.7) "
        b"/Subject (Verified connection diagram for v1.0, v2.0, v3.0 boards) >>"
    )

    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for idx, body in enumerate(objs, 1):
        offsets.append(len(out))
        out.extend(f"{idx} 0 obj\n".encode())
        out.extend(body)
        out.extend(b"\nendobj\n")

    xref_pos = len(out)
    out.extend(f"xref\n0 {len(objs) + 1}\n".encode())
    out.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode())
    out.extend(
        (
            f"trailer\n<< /Size {len(objs) + 1} /Root {catalog_id} 0 R /Info {info_id} 0 R >>\n"
            f"startxref\n{xref_pos}\n%%EOF\n"
        ).encode()
    )
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "wb") as f:
        f.write(out)


def build_page1() -> Page:
    p = Page()
    # Background & outer frame
    p.rect(0, 0, PW, PH, fill="#0b1016")
    p.rect(14, 14, PW - 28, PH - 28, fill="#0f172a", stroke="#243347", lw=1.2, r=8)

    # Header bar
    p.rect(24, 24, PW - 48, 40, fill="#132238", stroke="#0284c7", lw=1.0, r=6)
    p.text(36, 42, "ESP32-S3 <-> STM32G0B1 Solar MPPT PMB  |  Connection Diagram (Page 1 of 2)", size=13.5, col="#f8fafc", font="F2")
    p.text(36, 56, "v1.0 Single (J5 UART1)   *   v2.0 Dual+USB-C (J11 UART2)   *   v3.0 Tracer60V (J_COM RS485 Modbus RTU + MAX3485/SP3485)   *   Verified vs .kicad_pcb", size=7.6, col="#93c5fd")
    p.text(PW - 36, 46, "v5.7", size=11, col="#38bdf8", font="F2", align="right")

    # ---- SECTION 1: v3.0 TRACER60V (RS485) ----
    p.rect(24, 78, PW - 48, 186, fill="#0b1320", stroke="#f59e0b", lw=1.2, r=7)
    p.rect(34, 70, 326, 15, fill="#b45309", r=3)
    p.text(42, 80.5, "v3.0 TRACER60V  -  RS485 Modbus RTU (9600 8N1)  |  esp32s3_v3_rs485", size=7.7, col="#ffffff", font="F2")

    # Power sequence box
    p.rect(36, 98, 128, 134, fill="#131c2b", stroke="#334155", lw=0.9, r=5)
    p.text(100, 111, "POWER SEQUENCE", size=7.6, col="#facc15", font="F2", align="center")

    p.rect(44, 120, 112, 29, fill="#143222", stroke="#22c55e", lw=0.8, r=4)
    p.badge(55, 134.5, "1", "#22c55e", "#052e16")
    p.text(65, 132, "BATTERY (J_BAT)", size=7.0, col="#86efac", font="F2")
    p.text(65, 142, "25.6V 8S (6-24Ah)", size=6.6, col="#bbf7d0")

    p.rect(44, 155, 112, 29, fill="#102a43", stroke="#38bdf8", lw=0.8, r=4)
    p.badge(55, 169.5, "2", "#38bdf8", "#082f49")
    p.text(65, 167, "LOAD (J_LOAD)", size=7.0, col="#7dd3fc", font="F2")
    p.text(65, 177, "24.8V (<=26V, 10A)", size=6.6, col="#bae6fd")

    p.rect(44, 190, 112, 29, fill="#3a290b", stroke="#facc15", lw=0.8, r=4)
    p.badge(55, 204.5, "3", "#facc15", "#422006")
    p.text(65, 202, "SOLAR PV (J_PV)", size=7.0, col="#fde047", font="F2")
    p.text(65, 212, "24-60V Cold Voc", size=6.6, col="#fef08a")
    p.text(100, 227, "+ J_NTC: 10k Bat Probe", size=6.3, col="#94a3b8", align="center")

    p.line(156, 134.5, 184, 134.5, "#22c55e", 2.0)
    p.line(156, 169.5, 184, 169.5, "#38bdf8", 2.0)
    p.line(156, 204.5, 184, 204.5, "#facc15", 2.0)

    # STM32 v3.0
    p.rect(184, 98, 162, 134, fill="#172033", stroke="#f59e0b", lw=1.2, r=5)
    p.text(265, 112, "STM32 PMB v3.0", size=9.2, col="#fde68a", font="F2", align="center")
    p.text(265, 122, "Tracer60V  *  THVD1450DR", size=6.7, col="#94a3b8", align="center")
    p.rect(246, 130, 94, 93, fill="#0f172a", stroke="#475569", lw=0.7, r=4)
    p.text(293, 141, "J_COM (4-Pin)", size=7.0, col="#f8fafc", font="F2", align="center")
    p.text(335, 158, "1  RS485_A", size=7.1, col="#f97316", font="F2", align="right")
    p.text(335, 175, "2  RS485_B", size=7.1, col="#38bdf8", font="F2", align="right")
    p.text(335, 192, "3  +5V_AUX*", size=6.9, col="#ef4444", font="F2", align="right")
    p.text(335, 209, "4  GND", size=7.1, col="#cbd5e1", font="F2", align="right")
    p.text(192, 152, "120R R48", size=6.4, col="#94a3b8")
    p.text(192, 163, "onboard", size=6.4, col="#94a3b8")
    p.text(192, 182, "USART2:", size=6.4, col="#94a3b8")
    p.text(192, 192, "PA2 / PA3", size=6.4, col="#94a3b8")
    p.text(192, 202, "DE: PF0", size=6.4, col="#94a3b8")
    p.text(192, 217, "*200mA PPTC", size=6.2, col="#fca5a5", font="F2")

    # MAX3485 / SP3485
    p.rect(424, 108, 146, 118, fill="#1b263b", stroke="#22c55e", lw=1.2, r=5)
    p.text(497, 122, "MAX3485 / SP3485", size=8.6, col="#86efac", font="F2", align="center")
    p.text(497, 132, "3.3V MODULE ONLY!", size=6.5, col="#fde047", font="F2", align="center")
    p.text(432, 158, "A", size=7.6, col="#f97316", font="F2")
    p.text(432, 175, "B", size=7.6, col="#38bdf8", font="F2")
    p.text(432, 209, "GND", size=7.3, col="#cbd5e1", font="F2")
    p.text(562, 150, "VCC (3.3V)", size=7.0, col="#a78bfa", font="F2", align="right")
    p.text(562, 168, "RO (RX)", size=7.0, col="#22c55e", font="F2", align="right")
    p.text(562, 186, "DI (TX)", size=7.0, col="#facc15", font="F2", align="right")
    p.text(562, 204, "DE+~RE tied", size=6.8, col="#f472b6", font="F2", align="right")
    p.text(497, 219, "No 120R if short wire", size=6.0, col="#94a3b8", align="center")

    # Wires J_COM <-> MAX3485
    p.line(340, 155, 424, 155, "#f97316", 2.1)
    p.text(382, 150, "Twisted A", size=6.2, col="#fdba74", align="center")
    p.line(340, 172, 424, 172, "#38bdf8", 2.1)
    p.text(382, 167, "Twisted B", size=6.2, col="#7dd3fc", align="center")
    p.polyline([(340, 189), (398, 189), (398, 241), (664, 241), (664, 224)], "#ef4444", 1.3, dash=(4, 3))
    p.text(532, 237, "+5V_AUX_OUT (200mA max) - power ESP32-S3 via USB-C or ext 5V/1A buck!", size=6.3, col="#fca5a5", align="center")
    p.line(340, 206, 424, 206, "#cbd5e1", 2.1)
    p.text(369, 201, "Common GND", size=6.0, col="#e2e8f0", align="center")

    # ESP32-S3 (v3)
    p.rect(644, 98, 162, 126, fill="#172033", stroke="#38bdf8", lw=1.3, r=5)
    p.text(725, 112, "ESP32-S3 DevKitC-1", size=9.0, col="#7dd3fc", font="F2", align="center")
    p.text(725, 122, "AP: SolarPMB-v3  |  192.168.4.1", size=6.4, col="#94a3b8", align="center")
    p.text(652, 150, "3V3 Out", size=7.1, col="#a78bfa", font="F2")
    p.text(652, 168, "GPIO18 (RX)", size=7.1, col="#22c55e", font="F2")
    p.text(652, 186, "GPIO17 (TX)", size=7.1, col="#facc15", font="F2")
    p.text(652, 204, "GPIO16 (DE)", size=7.1, col="#f472b6", font="F2")
    p.text(652, 217, "GND", size=7.1, col="#cbd5e1", font="F2")
    p.rect(724, 134, 74, 78, fill="#0f172a", stroke="#334155", lw=0.7, r=4)
    p.text(761, 147, "WEB DASH", size=6.6, col="#38bdf8", font="F2", align="center")
    p.text(761, 160, "pass:", size=6.0, col="#94a3b8", align="center")
    p.text(761, 170, "solarpmb25", size=6.3, col="#f8fafc", font="F3", align="center")
    p.text(761, 184, "/api/status", size=6.0, col="#7dd3fc", font="F3", align="center")
    p.text(761, 195, "/api/cmd", size=6.0, col="#7dd3fc", font="F3", align="center")
    p.text(761, 207, "Pwr: 5V USB", size=6.0, col="#86efac", align="center")

    # Wires MAX3485 <-> ESP32-S3
    p.line(570, 147, 644, 147, "#a78bfa", 2.0)
    p.line(570, 165, 644, 165, "#22c55e", 2.0)
    p.line(570, 183, 644, 183, "#facc15", 2.0)
    p.line(570, 201, 644, 201, "#f472b6", 2.0)
    p.polyline([(497, 226), (497, 231), (628, 231), (628, 214), (644, 214)], "#cbd5e1", 1.8)

    p.text(36, 256, "WARNING: Never connect 5V MAX485 directly to ESP32-S3 GPIOs (3.3V logic only). Tie DE and ~RE together on MAX3485/SP3485 -> GPIO16.", size=6.9, col="#fde68a", font="F2")

    # ---- SECTION 2: v2.0 DUAL 10A + USB-C (J11 UART2) ----
    p.rect(24, 280, PW - 48, 134, fill="#0b1320", stroke="#38bdf8", lw=1.2, r=7)
    p.rect(34, 272, 338, 15, fill="#0284c7", r=3)
    p.text(42, 282.5, "v2.0 DUAL 10A + USB-C  -  Direct UART2 (115200 8N1)  |  esp32s3_v2_j11", size=7.7, col="#ffffff", font="F2")

    p.rect(36, 297, 222, 106, fill="#172033", stroke="#38bdf8", lw=1.0, r=5)
    p.text(104, 311, "STM32 PMB v2.0", size=9.0, col="#7dd3fc", font="F2", align="center")
    p.text(104, 321, "J11 (8-Pin ESP32 Header)", size=6.6, col="#94a3b8", align="center")
    p.text(46, 339, "* Direct 3.3V TTL", size=6.4, col="#94a3b8")
    p.text(46, 350, "* No MAX3485 needed", size=6.4, col="#94a3b8")
    p.text(46, 361, "* PA2 TX / PA3 RX", size=6.4, col="#94a3b8")
    p.text(46, 379, "Power ESP32 via USB", size=6.4, col="#fde047", font="F2")
    p.text(46, 389, "or ext 5V/1A buck", size=6.4, col="#fde047")
    p.text(250, 313, "1  +3V3 (NC*)", size=6.8, col="#a78bfa", font="F2", align="right")
    p.text(250, 326, "2  GND", size=6.9, col="#cbd5e1", font="F2", align="right")
    p.text(250, 339, "3  UART2_TX", size=6.9, col="#22c55e", font="F2", align="right")
    p.text(250, 352, "4  UART2_RX", size=6.9, col="#facc15", font="F2", align="right")
    p.text(250, 365, "5  I2C1_SCL (opt)", size=6.4, col="#64748b", align="right")
    p.text(250, 376, "6  I2C1_SDA (opt)", size=6.4, col="#64748b", align="right")
    p.text(250, 387, "7  ESP_WAKE / PB10", size=6.4, col="#64748b", align="right")
    p.text(250, 398, "8  ESP_RST / PB11", size=6.4, col="#64748b", align="right")

    p.line(258, 310, 355, 310, "#a78bfa", 1.2, dash=(3, 3))
    p.text(306, 306, "Leave NC if USB pwr", size=5.9, col="#c4b5fd", align="center")
    p.line(258, 323, 412, 323, "#cbd5e1", 2.0)
    p.text(335, 319, "Common GND", size=6.0, col="#e2e8f0", align="center")
    p.line(258, 336, 412, 336, "#22c55e", 2.1)
    p.text(335, 332, "TX -> RX (crossed!)", size=6.0, col="#86efac", align="center")
    p.line(258, 349, 412, 349, "#facc15", 2.1)
    p.text(335, 345, "RX <- TX (crossed!)", size=6.0, col="#fde047", align="center")
    for yy in (362, 373, 384, 395):
        p.line(258, yy, 412, yy, "#475569", 0.9, dash=(3, 3))

    p.rect(412, 297, 178, 106, fill="#172033", stroke="#38bdf8", lw=1.1, r=5)
    p.text(501, 311, "ESP32-S3 DevKitC-1", size=8.9, col="#7dd3fc", font="F2", align="center")
    p.text(422, 326, "GND", size=7.0, col="#cbd5e1", font="F2")
    p.text(422, 339, "GPIO18 (RX)", size=7.0, col="#22c55e", font="F2")
    p.text(422, 352, "GPIO17 (TX)", size=7.0, col="#facc15", font="F2")
    p.text(422, 365, "I2C SCL (optional)", size=6.4, col="#64748b")
    p.text(422, 376, "I2C SDA (optional)", size=6.4, col="#64748b")
    p.text(422, 387, "Wake GPIO (optional)", size=6.4, col="#64748b")
    p.text(422, 398, "EN / RST (optional)", size=6.4, col="#64748b")

    p.rect(606, 297, 200, 106, fill="#131c2b", stroke="#334155", lw=0.8, r=5)
    p.text(618, 312, "v2.0 QUICK NOTES", size=7.6, col="#38bdf8", font="F2")
    p.text(618, 329, "* AP: SolarPMB-v2  (pass: solarpmb25)", size=6.8, col="#e2e8f0")
    p.text(618, 343, "* Web UI shows CH1 + CH2 load controls", size=6.8, col="#86efac")
    p.text(618, 357, "* Tap 24.8V Load -> 5V/1A buck -> 5V pin", size=6.6, col="#cbd5e1")
    p.text(618, 371, "* Flash: pio run -e esp32s3_v2_j11", size=6.7, col="#7dd3fc", font="F3")
    p.text(618, 387, "* Dual INA228: 0x40 (CH1) / 0x41 (CH2)", size=6.5, col="#94a3b8")

    # ---- SECTION 3: v1.0 SINGLE 10A (J5 UART1) ----
    p.rect(24, 430, PW - 48, 104, fill="#0b1320", stroke="#22c55e", lw=1.2, r=7)
    p.rect(34, 422, 314, 15, fill="#15803d", r=3)
    p.text(42, 432.5, "v1.0 SINGLE 10A  -  Direct UART1 (115200 8N1)  |  esp32s3_v1_uart", size=7.7, col="#ffffff", font="F2")

    p.rect(36, 446, 222, 78, fill="#172033", stroke="#22c55e", lw=1.0, r=5)
    p.text(104, 461, "STM32 PMB v1.0", size=9.0, col="#86efac", font="F2", align="center")
    p.text(104, 471, "J5 (4-Pin UART1 Header)", size=6.6, col="#94a3b8", align="center")
    p.text(46, 490, "* Direct 3.3V TTL", size=6.4, col="#94a3b8")
    p.text(46, 501, "* No transceiver", size=6.4, col="#94a3b8")
    p.text(46, 513, "* Ext 5V/USB pwr", size=6.4, col="#fde047", font="F2")
    p.text(250, 464, "1  +3V3 (NC*)", size=6.9, col="#a78bfa", font="F2", align="right")
    p.text(250, 481, "2  UART1_TX (PA9)", size=6.9, col="#22c55e", font="F2", align="right")
    p.text(250, 498, "3  UART1_RX (PA10)", size=6.9, col="#facc15", font="F2", align="right")
    p.text(250, 515, "4  GND", size=6.9, col="#cbd5e1", font="F2", align="right")

    p.line(258, 461, 355, 461, "#a78bfa", 1.2, dash=(3, 3))
    p.text(306, 457, "*470uF cap if used", size=5.9, col="#c4b5fd", align="center")
    p.line(258, 478, 412, 478, "#22c55e", 2.1)
    p.text(335, 474, "TX -> RX", size=6.0, col="#86efac", align="center")
    p.line(258, 495, 412, 495, "#facc15", 2.1)
    p.text(335, 491, "RX <- TX", size=6.0, col="#fde047", align="center")
    p.line(258, 512, 412, 512, "#cbd5e1", 2.0)
    p.text(335, 508, "Common GND", size=6.0, col="#e2e8f0", align="center")

    p.rect(412, 446, 178, 78, fill="#172033", stroke="#38bdf8", lw=1.1, r=5)
    p.text(501, 461, "ESP32-S3 DevKitC-1", size=8.9, col="#7dd3fc", font="F2", align="center")
    p.text(422, 481, "GPIO18 (RX)", size=7.0, col="#22c55e", font="F2")
    p.text(422, 498, "GPIO17 (TX)", size=7.0, col="#facc15", font="F2")
    p.text(422, 515, "GND  (5V via USB/Buck)", size=6.8, col="#cbd5e1", font="F2")

    p.rect(606, 446, 200, 78, fill="#131c2b", stroke="#334155", lw=0.8, r=5)
    p.text(618, 461, "v1.0 QUICK NOTES", size=7.6, col="#86efac", font="F2")
    p.text(618, 477, "* AP: SolarPMB-v1  (pass: solarpmb25)", size=6.8, col="#e2e8f0")
    p.text(618, 492, "* Flash: pio run -e esp32s3_v1_uart", size=6.7, col="#86efac", font="F3")
    p.text(618, 506, "* OLED: J7 (3V3/GND/SCL/SDA)  CAN: J6", size=6.5, col="#94a3b8")

    # Footer
    p.rect(24, 544, PW - 48, 28, fill="#1e1b2e", stroke="#6366f1", lw=0.9, r=5)
    p.text(36, 561, "SAFETY:  1) 3.3V logic only on ESP32-S3.   2) Common GND required.   3) Sequence: (1) Battery 25.6V -> (2) Load <=26V -> (3) PV 24-60V (disconnect reverse).   See Page 2 for tables.", size=7.3, col="#e2e8f0", font="F2")
    return p


def build_page2() -> Page:
    p = Page()
    p.rect(0, 0, PW, PH, fill="#0b1016")
    p.rect(14, 14, PW - 28, PH - 28, fill="#0f172a", stroke="#243347", lw=1.2, r=8)

    p.rect(24, 24, PW - 48, 36, fill="#132238", stroke="#0284c7", lw=1.0, r=6)
    p.text(36, 46, "Pin-to-Pin Wiring Tables, Safety Checklist, Modbus & REST API Reference (Page 2 of 2)", size=12.8, col="#f8fafc", font="F2")
    p.text(PW - 36, 46, "v5.7", size=11, col="#38bdf8", font="F2", align="right")

    def draw_table(x, ty, w, title, accent, headers, col_w, rows, rh=15.5):
        hh = 17
        total_h = 18 + hh + len(rows) * rh + 4
        p.rect(x, ty, w, total_h, fill="#131b24", stroke=accent, lw=0.9, r=5)
        p.rect(x, ty, w, 17, fill=accent, r=4)
        p.text(x + 8, ty + 11.5, title, size=7.6, col="#ffffff", font="F2")
        cy = ty + 17
        p.rect(x, cy, w, hh, fill="#0f172a")
        cx = x + 6
        for htxt, cw in zip(headers, col_w):
            p.text(cx, cy + 11.5, htxt, size=6.7, col="#7dd3fc", font="F2")
            cx += cw
        cy += hh
        for ri, row in enumerate(rows):
            if ri % 2 == 1:
                p.rect(x + 1, cy, w - 2, rh, fill="#0c1520")
            cx = x + 6
            for cell, cw in zip(row, col_w):
                if isinstance(cell, tuple):
                    dot_col, txt = cell
                    p.circle(cx + 3.5, cy + 7.5, 3.0, fill=dot_col)
                    p.text(cx + 10, cy + 10.2, txt, size=6.5, col="#e2e8f0")
                else:
                    p.text(cx, cy + 10.2, cell, size=6.4, col="#cbd5e1")
                cx += cw
            cy += rh
        return total_h

    # Left column tables
    h1 = draw_table(
        24, 72, 390, "v3.0 Tracer60V  -  J_COM <-> MAX3485 (3.3V) <-> ESP32-S3 (9600 8N1)", "#b45309",
        ["STM32 / Source", "MAX3485 / ESP32-S3", "Note"], [145, 145, 95],
        [
            [("#f97316", "J_COM Pin 1 (RS485_A)"), "MAX3485 A", "Twisted pair"],
            [("#38bdf8", "J_COM Pin 2 (RS485_B)"), "MAX3485 B", "Twisted pair"],
            [("#ef4444", "J_COM Pin 3 (+5V_AUX)"), "NC or ext 3.3/5V reg", "200mA PPTC max!"],
            [("#cbd5e1", "J_COM Pin 4 (GND)"), "MAX3485 + ESP32 GND", "Common GND"],
            [("#a78bfa", "ESP32-S3 3V3 Out"), "MAX3485 VCC", "MUST be 3.3V"],
            [("#22c55e", "ESP32-S3 GPIO18 (RX)"), "MAX3485 RO", "UART1 RX"],
            [("#facc15", "ESP32-S3 GPIO17 (TX)"), "MAX3485 DI", "UART1 TX"],
            [("#f472b6", "ESP32-S3 GPIO16"), "MAX3485 DE + ~RE tied", "Auto direction"],
        ],
    )
    h2 = draw_table(
        24, 72 + h1 + 12, 390, "v2.0 Dual 10A + USB-C  -  J11 <-> ESP32-S3 (115200 8N1)", "#0284c7",
        ["STM32 J11 Pin", "ESP32-S3 Pin", "Note"], [145, 145, 95],
        [
            [("#a78bfa", "Pin 1  (+3V3)"), "NC (use USB/5V buck)", "Low-current ref"],
            [("#cbd5e1", "Pin 2  (GND)"), "GND", "Required"],
            [("#22c55e", "Pin 3  (UART2_TX)"), "GPIO18 (RX)", "Crossover!"],
            [("#facc15", "Pin 4  (UART2_RX)"), "GPIO17 (TX)", "Crossover!"],
            [("#64748b", "Pin 5-6 (I2C1 SCL/SDA)"), "Optional I2C", "Shared bus"],
            [("#64748b", "Pin 7-8 (WAKE / RST)"), "Optional GPIOs", "PB10 / PB11"],
        ],
    )
    draw_table(
        24, 72 + h1 + 12 + h2 + 12, 390, "v1.0 Single 10A  -  J5 <-> ESP32-S3 (115200 8N1)", "#15803d",
        ["STM32 J5 Pin", "ESP32-S3 Pin", "Note"], [145, 145, 95],
        [
            [("#a78bfa", "Pin 1  (+3V3)"), "NC (use USB/5V buck)", "470uF if used"],
            [("#22c55e", "Pin 2  (UART1_TX / PA9)"), "GPIO18 (RX)", "Crossover!"],
            [("#facc15", "Pin 3  (UART1_RX / PA10)"), "GPIO17 (TX)", "Crossover!"],
            [("#cbd5e1", "Pin 4  (GND)"), "GND", "Required"],
        ],
    )

    # Right column: Modbus map + LED codes + REST API + Build Commands
    hm = draw_table(
        428, 72, 390, "v3.0 RS485 Modbus RTU Register Map (Slave Addr 1, CRC-16)", "#6d28d9",
        ["Addr", "Macro", "R/W", "Scale / Meaning"], [44, 134, 34, 170],
        [
            ["0x0000", "MB_REG_PV_VOLT_CV", "R", "PV voltage (10 mV/bit)"],
            ["0x0001", "MB_REG_PV_CURR_CA", "R", "PV current (10 mA/bit)"],
            ["0x0002", "MB_REG_BAT_VOLT_CV", "R", "Battery voltage (10 mV/bit)"],
            ["0x0003", "MB_REG_BAT_CURR_CA", "R", "Signed bat current (10 mA/bit)"],
            ["0x0004", "MB_REG_LOAD_VOLT_CV", "R", "Reg out <=26V (10 mV/bit)"],
            ["0x0005", "MB_REG_LOAD_CURR_CA", "R", "Load current (10 mA/bit)"],
            ["0x0006", "MB_REG_BAT_SOC_PCT", "R", "Coulomb / BMS SoC %"],
            ["0x0007", "MB_REG_BAT_TEMP_C", "R", "Signed battery temp (degC)"],
            ["0x0008", "MB_REG_LED_STATUS", "R", "bit0..5: CHG,BAT,LD,ALT,ALM,FLT"],
            ["0x0009", "MB_REG_MODE_CODE", "R", "mppt_mode_t enum"],
            ["0x000A", "MB_REG_CHG_LIM_MA", "R", "Active 0.5C charge limit (mA)"],
            ["0x0010", "MB_REG_LOAD_EN", "R/W", "0 = OFF, 1 = ON"],
            ["0x0011", "MB_REG_BAT_CHEM", "R/W", "bat_chem_t enum"],
            ["0x0012", "MB_REG_PACK_AH", "R/W", "6 / 12 / 18 / 24 Ah (auto 0.5C)"],
            ["0x0013", "MB_REG_SOC_OFF_PCT", "R/W", "Load cutoff SoC % (5..80)"],
            ["0x0014", "MB_REG_SOC_ON_PCT", "R/W", "Load reconnect SoC % (10..95)"],
        ], rh=13.9,
    )

    # REST API + Flash box
    ry = 72 + hm + 10
    p.rect(428, ry, 390, 98, fill="#131b24", stroke="#0284c7", lw=0.9, r=5)
    p.rect(428, ry, 390, 17, fill="#0369a1", r=4)
    p.text(436, ry + 11.5, "PlatformIO Flash Commands & ESP32-S3 REST API", size=7.6, col="#ffffff", font="F2")
    lines = [
        ("pio run -d esp32s3_dashboard -e esp32s3_v1_uart  -t upload", "#86efac"),
        ("pio run -d esp32s3_dashboard -e esp32s3_v2_j11   -t upload", "#7dd3fc"),
        ("pio run -d esp32s3_dashboard -e esp32s3_v3_rs485 -t upload", "#fde68a"),
        ("curl http://192.168.4.1/api/status", "#e2e8f0"),
        ('curl -X POST "http://192.168.4.1/api/cmd?c=load%201%20on"', "#e2e8f0"),
        ('curl -X POST "http://192.168.4.1/api/cmd?c=ah%2018"', "#e2e8f0"),
        ('curl -X POST "http://192.168.4.1/api/cmd?c=socoff%2020"', "#e2e8f0"),
    ]
    ly = ry + 28
    for txt, col in lines:
        p.text(438, ly, txt, size=6.5, col=col, font="F3")
        ly += 10.2

    # Tracer LED codes compact card (fits all 4 rows cleanly!)
    ly2 = ry + 106
    p.rect(428, ly2, 390, 76, fill="#131b24", stroke="#f59e0b", lw=0.9, r=5)
    p.rect(428, ly2, 390, 17, fill="#b45309", r=4)
    p.text(436, ly2 + 11.5, "Tracer-Style Status LEDs (Shared Across v1 / v2 / v3, 1k Series R)", size=7.4, col="#ffffff", font="F2")
    leds = [
        ("#22c55e", "CHG (Green, PC13/LED1): Off=Night | 1Hz=MPPT Bulk | Solid=CV/Float | 4Hz=Wake"),
        ("#facc15", "ALERT (Yellow, PB5 pin 44): 1Hz=Derate/CH2 Shed/OCP Warn | Double=BMS Lost"),
        ("#f97316", "ALARM (Orange, PB8 pin 47): 1Hz=LVD/Bat Temp Cut/PV UV | 4Hz=Bat OV Warn"),
        ("#ef4444", "FAULT (Red, PB9 pin 48): 4Hz=PV OV/SCP | Solid=Overtemp | Double=I2C/Lockout"),
    ]
    ty_l = ly2 + 29
    for dc, txt in leds:
        p.circle(440, ty_l - 2.2, 3.0, fill=dc)
        p.text(448, ty_l, txt, size=6.4, col="#e2e8f0")
        ty_l += 11.8

    # Bottom footer
    p.rect(24, 544, PW - 48, 28, fill="#131c2b", stroke="#334155", lw=0.8, r=5)
    p.text(36, 561, "Repo: https://github.com/kingshubh7/stm32-solar-mppt-pmb   |   All 3 PCBs: 24-60V PV, 25.6V 8S LiFePO4 (6/12/18/24Ah), 24.8V Reg Out (<=26V), R_NT1 Star-Ground Tie, 0 Shorts.", size=6.9, col="#94a3b8")
    return p


def main():
    write_pdf([build_page1(), build_page2()], OUT_PDF)
    print(f"PDF WRITTEN: {OUT_PDF} ({os.path.getsize(OUT_PDF)/1024:.1f} KB)")


if __name__ == "__main__":
    main()
