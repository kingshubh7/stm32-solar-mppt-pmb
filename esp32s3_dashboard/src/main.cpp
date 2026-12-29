#include <Arduino.h>
#include <WiFi.h>
#include <WebServer.h>
#include "pmb_link.h"
#include "web_ui.h"

#ifndef AP_SSID
#define AP_SSID "SolarPMB-v3"
#endif
#ifndef AP_PASS
#define AP_PASS "solarpmb25"
#endif

static WebServer server(80);
static PmbLink link;

void setup() {
  Serial.begin(115200);
  link.begin();

  WiFi.mode(WIFI_AP);
  WiFi.softAP(AP_SSID, AP_PASS);
  Serial.printf("AP ready: %s  pass: %s  URL: http://%s\n",
                AP_SSID, AP_PASS, WiFi.softAPIP().toString().c_str());

  server.on("/", HTTP_GET, []() {
    server.send_P(200, "text/html", WEB_UI_HTML);
  });
  server.on("/api/status", HTTP_GET, []() {
    server.send(200, "application/json", link.toApiJson());
  });
  server.on("/api/cmd", HTTP_POST, []() {
    String c = server.arg("c");
    if (c.isEmpty()) {
      server.send(400, "text/plain", "missing ?c=");
      return;
    }
    server.send(200, "text/plain", link.sendCommand(c));
  });
  server.begin();
}

void loop() {
  link.poll();
  server.handleClient();
}
