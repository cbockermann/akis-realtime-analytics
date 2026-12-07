// Minimaler MQTT-3.1.1-Client über WebSocket -- ohne Bibliothek.
//
// MQTT ist ein schlankes Binärprotokoll. Für den Leitstand reichen fünf Pakettypen:
//   CONNECT/CONNACK   anmelden            SUBSCRIBE   Topics abonnieren
//   PUBLISH           senden/empfangen    PINGREQ     Verbindung wach halten
// Alles mit QoS 0. Für mehr (QoS 1/2, TLS, Sessions): mqtt.js verwenden.
//
//   const c = new MqttWs("ws://localhost:9001", {
//     onMessage: (topic, text, retained) => ..., onStatus: (verbunden) => ... });
//   c.subscribe(["ruhrplatine/+/+/rfid/+"]);
//   c.publish("ruhrplatine/bochum/linie4/sim/set", '{"kalibrieren": true}');

class MqttWs {
  constructor(url, { onMessage = () => {}, onStatus = () => {}, keepalive = 30 } = {}) {
    Object.assign(this, { url, onMessage, onStatus, keepalive });
    this.filter = [];
    this.puffer = new Uint8Array(0);
    this.paketId = 1;
    this.enc = new TextEncoder();
    this.dec = new TextDecoder();
    this.verbinden();
  }

  verbinden() {
    const ws = this.ws = new WebSocket(this.url, "mqtt");
    ws.binaryType = "arraybuffer";
    ws.onopen = () => this.senden(this.connect());
    ws.onmessage = (e) => this.empfangen(new Uint8Array(e.data));
    ws.onclose = () => {
      clearInterval(this.ping);
      this.verbunden = false;
      this.onStatus(false);
      setTimeout(() => this.verbinden(), 2000);          // neu verbinden
    };
    ws.onerror = () => ws.close();
  }

  subscribe(filter) {
    this.filter.push(...filter);
    if (this.verbunden) this.senden(this.subscribePaket(filter));
  }

  publish(topic, text, retain = false) {
    if (!this.verbunden) return false;
    this.senden(this.paket(0x30 | (retain ? 1 : 0), [this.str(topic), this.enc.encode(text)]));
    return true;
  }

  // --- Pakete bauen ---------------------------------------------------------

  str(s) {                                             // UTF-8 mit 2-Byte-Länge
    const b = this.enc.encode(s);
    return new Uint8Array([b.length >> 8, b.length & 255, ...b]);
  }

  paket(typ, teile) {                                  // fester Kopf + "remaining length"
    const laenge = teile.reduce((n, t) => n + t.length, 0);
    const kopf = [typ];
    let x = laenge;
    do { let b = x % 128; x = Math.floor(x / 128); kopf.push(x > 0 ? b | 128 : b); } while (x > 0);
    const p = new Uint8Array(kopf.length + laenge);
    p.set(kopf);
    let o = kopf.length;
    for (const t of teile) { p.set(t, o); o += t.length; }
    return p;
  }

  connect() {
    const id = "leitstand-" + Math.random().toString(16).slice(2, 10);
    const variabel = new Uint8Array([0, 4, 77, 81, 84, 84,   // "MQTT"
      4,                                                    // Protokoll 3.1.1
      0x02,                                                 // clean session
      this.keepalive >> 8, this.keepalive & 255]);
    return this.paket(0x10, [variabel, this.str(id)]);
  }

  subscribePaket(filter) {
    const id = this.paketId++ & 0xffff || 1;
    const teile = [new Uint8Array([id >> 8, id & 255])];
    for (const f of filter) teile.push(this.str(f), new Uint8Array([0]));   // QoS 0
    return this.paket(0x82, teile);
  }

  senden(p) {
    if (this.ws.readyState === WebSocket.OPEN) this.ws.send(p);
  }

  // --- Pakete lesen -----------------------------------------------------------

  empfangen(daten) {
    // Ein WebSocket-Frame kann mehrere oder nur Teile von MQTT-Paketen enthalten
    const b = new Uint8Array(this.puffer.length + daten.length);
    b.set(this.puffer); b.set(daten, this.puffer.length);
    let o = 0;
    while (o + 2 <= b.length) {
      let laenge = 0, faktor = 1, i = o + 1, byte;
      do {
        if (i >= b.length) { this.puffer = b.slice(o); return; }
        byte = b[i++]; laenge += (byte & 127) * faktor; faktor *= 128;
      } while (byte & 128);
      if (i + laenge > b.length) break;                 // Paket noch unvollständig
      this.paketVerarbeiten(b[o], b.subarray(i, i + laenge));
      o = i + laenge;
    }
    this.puffer = b.slice(o);
  }

  paketVerarbeiten(kopf, inhalt) {
    const typ = kopf >> 4;
    if (typ === 2) {                                    // CONNACK
      if (inhalt[1] !== 0) { console.error("MQTT: Verbindung abgelehnt", inhalt[1]); return; }
      this.verbunden = true;
      this.onStatus(true);
      if (this.filter.length) this.senden(this.subscribePaket(this.filter));
      this.ping = setInterval(() => this.senden(new Uint8Array([0xc0, 0])), this.keepalive * 500);
    } else if (typ === 3) {                             // PUBLISH
      const qos = (kopf >> 1) & 3, retained = (kopf & 1) === 1;
      const tl = (inhalt[0] << 8) | inhalt[1];
      const topic = this.dec.decode(inhalt.subarray(2, 2 + tl));
      let o = 2 + tl;
      if (qos > 0) {                                    // sollte bei QoS-0-Abo nicht vorkommen
        const id = inhalt.subarray(o, o + 2); o += 2;
        if (qos === 1) this.senden(new Uint8Array([0x40, 2, id[0], id[1]]));   // PUBACK
      }
      this.onMessage(topic, this.dec.decode(inhalt.subarray(o)), retained);
    }
    // SUBACK (9) und PINGRESP (13) brauchen keine Reaktion
  }
}
