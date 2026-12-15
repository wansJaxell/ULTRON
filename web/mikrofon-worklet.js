// Mikrofon girişini 16 kHz mono PCM16'ya indirir, 512 örneklik çerçeveler yollar.
import { createResampler } from "./ornekleme.js";

const FRAME = 512;

class Mikrofon extends AudioWorkletProcessor {
  constructor() {
    super();
    this.resampler = createResampler(sampleRate); // sampleRate: AudioWorkletGlobalScope
    this.out = new Int16Array(FRAME);
    this.n = 0;
  }

  process(inputs) {
    const ch = inputs[0] && inputs[0][0];
    if (!ch) return true;
    const samples = this.resampler.process(ch);
    for (let i = 0; i < samples.length; i++) {
      const v = Math.max(-1, Math.min(1, samples[i]));
      this.out[this.n++] = v < 0 ? v * 0x8000 : v * 0x7fff;
      if (this.n === FRAME) {
        this.port.postMessage(this.out.buffer.slice(0));
        this.n = 0;
      }
    }
    return true;
  }
}

registerProcessor("mikrofon", Mikrofon);
