// node --test web/tests
import test from "node:test";
import assert from "node:assert/strict";
import { createResampler } from "../ornekleme.js";

const tone = (hz, rate, n, amp = 0.5) => Float32Array.from({ length: n }, (_, i) => amp * Math.sin((2 * Math.PI * hz * i) / rate));
const rms = (x, skip = 200) => Math.sqrt(x.slice(skip).reduce((s, v) => s + v * v, 0) / (x.length - skip));
function run(rs, input, block = 128) {
  const out = [];
  for (let i = 0; i < input.length; i += block) out.push(...rs.process(input.subarray(i, i + block)));
  return Float32Array.from(out);
}

test("48 kHz -> 16 kHz: çıktı uzunluğu üçte bir", () => {
  const out = run(createResampler(48000), tone(1000, 48000, 48000));
  assert.ok(Math.abs(out.length - 16000) <= 2, `uzunluk ${out.length}`);
});

test("konuşma bandı (1 kHz) korunur", () => {
  const out = run(createResampler(48000), tone(1000, 48000, 48000));
  assert.ok(Math.abs(rms(out) - 0.5 / Math.SQRT2) < 0.02, `rms ${rms(out)}`);
});

test("8 kHz üstü (10 kHz) bastırılır, konuşma bandına katlanmaz", () => {
  const out = run(createResampler(48000), tone(10000, 48000, 48000));
  const db = 20 * Math.log10(rms(out) / (0.5 / Math.SQRT2));
  assert.ok(db < -30, `bastırma ${db.toFixed(1)} dB`);
});

test("44,1 kHz girişte de çalışır", () => {
  const out = run(createResampler(44100), tone(1000, 44100, 44100));
  assert.ok(Math.abs(out.length - 16000) <= 2, `uzunluk ${out.length}`);
  assert.ok(Math.abs(rms(out) - 0.5 / Math.SQRT2) < 0.02);
  const hi = run(createResampler(44100), tone(12000, 44100, 44100));
  assert.ok(20 * Math.log10(rms(hi) / (0.5 / Math.SQRT2)) < -30);
});

test("blok boyutu sonucu değiştirmez (kesintisiz akış)", () => {
  const input = tone(700, 48000, 9600);
  const a = run(createResampler(48000), input, 128);
  const b = run(createResampler(48000), input, 1000);
  assert.equal(a.length, b.length);
  for (let i = 0; i < a.length; i++) assert.ok(Math.abs(a[i] - b[i]) < 1e-6, `örnek ${i}`);
});

test("16 kHz girişte dokunmadan geçirir", () => {
  const input = tone(1000, 16000, 1600);
  const out = run(createResampler(16000), input);
  assert.equal(out.length, input.length);
  assert.ok(Math.abs(out[100] - input[100]) < 1e-6);
});
