#pragma once
#include <Arduino.h>

// Default ESP32-S3 pins (change freely if needed)
#ifndef PMB_UART_RX_PIN
#define PMB_UART_RX_PIN  18
#endif
#ifndef PMB_UART_TX_PIN
#define PMB_UART_TX_PIN  17
#endif
#ifndef PMB_RS485_DE_PIN
#define PMB_RS485_DE_PIN 16  // v3.0 only: connects to MAX3485/SP3485 DE + ~RE tied together
#endif
#ifndef PMB_MODBUS_ADDR
#define PMB_MODBUS_ADDR  1
#endif

struct PmbState {
  String board =
#if defined(PMB_TARGET_V1)
    "v1.0 UART (J5)";
#elif defined(PMB_TARGET_V2)
    "v2.0 Dual+J11";
#else
    "v3.0 RS485 Modbus";
#endif
  bool linkOk = false;
  uint32_t lastRxMs = 0;
  float vpv = 0, ipv = 0, vbat = 0, ibat = 0, vload = 0, iload = 0, tempC = 25;
  int soc = 0, packAh = 12, chgLimMa = 6000, socOff = 15, socOn = 25;
  int load1 = 1, load2 = 0, mppt = 1, ledBits = 0, mode = 0;
  String rawJson;
};

static inline uint16_t mbCrc16(const uint8_t *buf, size_t len) {
  uint16_t crc = 0xFFFF;
  for (size_t i = 0; i < len; i++) {
    crc ^= buf[i];
    for (int b = 0; b < 8; b++) {
      crc = (crc & 1) ? ((crc >> 1) ^ 0xA001) : (crc >> 1);
    }
  }
  return crc;
}

class PmbLink {
public:
  PmbState st;
  HardwareSerial *ser = &Serial1;
  uint32_t lastPollMs = 0;
  String lineBuf;

  void begin() {
#if defined(PMB_TARGET_V3)
    pinMode(PMB_RS485_DE_PIN, OUTPUT);
    digitalWrite(PMB_RS485_DE_PIN, LOW); // Listen
    ser->begin(9600, SERIAL_8N1, PMB_UART_RX_PIN, PMB_UART_TX_PIN);
#else
    ser->begin(115200, SERIAL_8N1, PMB_UART_RX_PIN, PMB_UART_TX_PIN);
#endif
  }

  void poll() {
    uint32_t now = millis();
#if defined(PMB_TARGET_V3)
    if (now - lastPollMs >= 1000) {
      lastPollMs = now;
      modbusReadAll();
    }
#else
    while (ser->available()) {
      char c = (char)ser->read();
      if (c == '\n') {
        lineBuf.trim();
        if (lineBuf.startsWith("{")) {
          st.rawJson = lineBuf;
          st.linkOk = true;
          st.lastRxMs = now;
          parseJsonLite(lineBuf);
        }
        lineBuf = "";
      } else if (lineBuf.length() < 380) {
        lineBuf += c;
      }
    }
#endif
    if (st.linkOk && (now - st.lastRxMs > 5000)) st.linkOk = false;
  }

  String sendCommand(const String &cmd) {
#if defined(PMB_TARGET_V3)
    if (cmd == "load 1 on")  return modbusWriteReg(0x0010, 1) ? "OK LOAD=ON" : "ERR RS485";
    if (cmd == "load 1 off") return modbusWriteReg(0x0010, 0) ? "OK LOAD=OFF" : "ERR RS485";
    if (cmd.startsWith("ah ")) {
      int ah = cmd.substring(3).toInt();
      if (ah >= 1 && ah <= 200) return modbusWriteReg(0x0012, (uint16_t)ah) ? "OK AH" : "ERR RS485";
    }
    if (cmd.startsWith("socoff ")) return modbusWriteReg(0x0013, (uint16_t)cmd.substring(7).toInt()) ? "OK SOC_OFF" : "ERR RS485";
    if (cmd.startsWith("socon "))  return modbusWriteReg(0x0014, (uint16_t)cmd.substring(6).toInt()) ? "OK SOC_ON"  : "ERR RS485";
    return "UNSUPPORTED_ON_MODBUS";
#else
    ser->print(cmd);
    ser->print("\r\n");
    return "SENT:" + cmd;
#endif
  }

  String toApiJson() const {
    char buf[384];
    snprintf(buf, sizeof(buf),
      "{\"board\":\"%s\",\"link\":%s,\"vpv\":%.2f,\"ipv\":%.2f,\"vbat\":%.2f,\"ibat\":%.2f,"
      "\"vload\":%.2f,\"iload\":%.2f,\"soc\":%d,\"temp\":%.1f,\"ah\":%d,\"chgLim\":%d,"
      "\"socOff\":%d,\"socOn\":%d,\"load1\":%d,\"load2\":%d,\"leds\":%d,\"mode\":%d}",
      st.board.c_str(), st.linkOk ? "true" : "false",
      st.vpv, st.ipv, st.vbat, st.ibat, st.vload, st.iload,
      st.soc, st.tempC, st.packAh, st.chgLimMa, st.socOff, st.socOn,
      st.load1, st.load2, st.ledBits, st.mode);
    return String(buf);
  }

private:
#if defined(PMB_TARGET_V3)
  void rs485Tx(const uint8_t *buf, size_t len) {
    while (ser->available()) ser->read();
    digitalWrite(PMB_RS485_DE_PIN, HIGH);
    delayMicroseconds(200);
    ser->write(buf, len);
    ser->flush();
    delayMicroseconds(200);
    digitalWrite(PMB_RS485_DE_PIN, LOW);
  }

  bool modbusReadAll() {
    uint8_t req[8] = { PMB_MODBUS_ADDR, 0x03, 0x00, 0x00, 0x00, 0x15, 0, 0 }; // 21 regs (0x0000..0x0014)
    uint16_t crc = mbCrc16(req, 6);
    req[6] = crc & 0xFF; req[7] = crc >> 8;
    rs485Tx(req, 8);

    uint8_t rx[64]; size_t n = 0; uint32_t t0 = millis();
    while (millis() - t0 < 180 && n < 47) {
      if (ser->available()) rx[n++] = (uint8_t)ser->read();
    }
    if (n < 47 || rx[0] != PMB_MODBUS_ADDR || rx[1] != 0x03 || rx[2] != 42) return false;
    uint16_t rcrc = rx[n-2] | ((uint16_t)rx[n-1] << 8);
    if (rcrc != mbCrc16(rx, n-2)) return false;

    auto reg = [&](int i) -> uint16_t { return ((uint16_t)rx[3 + i*2] << 8) | rx[4 + i*2]; };
    st.vpv      = reg(0) * 0.01f;
    st.ipv      = reg(1) * 0.01f;
    st.vbat     = reg(2) * 0.01f;
    st.ibat     = ((int16_t)reg(3)) * 0.01f;
    st.vload    = reg(4) * 0.01f;
    st.iload    = reg(5) * 0.01f;
    st.soc      = reg(6);
    st.tempC    = (int16_t)reg(7);
    st.ledBits  = reg(8);
    st.mode     = reg(9);
    st.chgLimMa = reg(10);
    st.load1    = reg(0x10) ? 1 : 0;
    st.packAh   = reg(0x12) ? reg(0x12) : 12;
    st.socOff   = reg(0x13);
    st.socOn    = reg(0x14);
    st.linkOk   = true;
    st.lastRxMs = millis();
    return true;
  }

  bool modbusWriteReg(uint16_t addr, uint16_t val) {
    uint8_t req[8] = { PMB_MODBUS_ADDR, 0x06, (uint8_t)(addr >> 8), (uint8_t)(addr & 0xFF),
                       (uint8_t)(val >> 8), (uint8_t)(val & 0xFF), 0, 0 };
    uint16_t crc = mbCrc16(req, 6);
    req[6] = crc & 0xFF; req[7] = crc >> 8;
    rs485Tx(req, 8);
    uint8_t rx[12]; size_t n = 0; uint32_t t0 = millis();
    while (millis() - t0 < 180 && n < 8) {
      if (ser->available()) rx[n++] = (uint8_t)ser->read();
    }
    return (n == 8 && rx[0] == PMB_MODBUS_ADDR && rx[1] == 0x06 &&
            (rx[n-2] | ((uint16_t)rx[n-1] << 8)) == mbCrc16(rx, 6));
  }
#endif

  static float jsonNum(const String &s, const char *key, float fallback) {
    String pat = String("\"") + key + "\":";
    int idx = s.indexOf(pat);
    if (idx < 0) return fallback;
    return s.substring(idx + pat.length()).toFloat();
  }
  void parseJsonLite(const String &s) {
    st.vpv   = jsonNum(s, "vpv_mv", st.vpv * 1000) / 1000.0f;
    st.vbat  = jsonNum(s, "vbat_mv", st.vbat * 1000) / 1000.0f;
    st.ibat  = jsonNum(s, "ibat_ma", st.ibat * 1000) / 1000.0f;
    st.soc   = (int)jsonNum(s, "soc", st.soc);
    st.iload = jsonNum(s, "load1_a", st.iload);
    st.vload = min(24.8f, st.vbat);
  }
};
