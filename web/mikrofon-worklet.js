// Mikrofon girişini 16 kHz mono PCM16'ya indirir, 512 örneklik çerçeveler yollar.
const TARGET_RATE = 16000;
const FRAME = 512;

class Mikrofon extends AudioWorkletProcessor {
  constructor() {
    super();
    this.ratio = sampleRate / TARGET_RATE; // sampleRate: AudioWorkletGlobalScope
    this.pos = 0; // giriş akışında sıradaki çıkış örneğinin konumu
    this.out = new Int16Array(FRAME);
    this.n = 0;
  }

  process(inputs) {
    const ch = inputs[0] && inputs[0][0];
    if (!ch) return true;
    const len = ch.length;
    while (this.pos < len) {
      const i = Math.floor(this.pos);
      const frac = this.pos - i;
      const a = ch[i];
      const b = i + 1 < len ? ch[i + 1] : a;
      let v = a + (b - a) * frac;
      v = Math.max(-1, Math.min(1, v));
      this.out[this.n++] = v < 0 ? v * 0x8000 : v * 0x7fff;
      if (this.n === FRAME) {
        this.port.postMessage(this.out.buffer.slice(0));
        this.n = 0;
      }
      this.pos += this.ratio;
    }
    this.pos -= len;
    return true;
  }
}

registerProcessor("mikrofon", Mikrofon);
