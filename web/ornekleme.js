// Mikrofon sesini 16 kHz'e indirir. Önce alçak geçiren süzgeç (pencereli sinc), sonra örnek seçimi:
// 8 kHz üstündeki sesler ("s", "ş", "ç" tıslamaları) konuşma bandına katlanıp tanımayı bozmasın.
export function createResampler(inRate, outRate = 16000, taps = 63) {
  if (inRate === outRate) return { process: (x) => Float32Array.from(x) };

  const fc = (0.45 * outRate) / inRate; // kesim frekansı (örnek başına devir)
  const h = new Float32Array(taps);
  const mid = (taps - 1) / 2;
  let sum = 0;
  for (let i = 0; i < taps; i++) {
    const k = i - mid;
    const sinc = k === 0 ? 2 * fc : Math.sin(2 * Math.PI * fc * k) / (Math.PI * k);
    h[i] = sinc * (0.54 - 0.46 * Math.cos((2 * Math.PI * i) / (taps - 1))); // Hamming penceresi
    sum += h[i];
  }
  for (let i = 0; i < taps; i++) h[i] /= sum;

  const hist = new Float32Array(taps - 1); // önceki bloktan kalan giriş örnekleri
  const ratio = inRate / outRate;
  let pos = 0; // sıradaki çıkış örneğinin, bu bloğun süzülmüş örneklerine göre konumu
  let prev = 0; // önceki bloğun son süzülmüş örneği (konum -1)

  return {
    process(x) {
      const n = x.length;
      if (!n) return new Float32Array(0);
      const buf = new Float32Array(taps - 1 + n);
      buf.set(hist);
      buf.set(x, taps - 1);
      const y = new Float32Array(n);
      for (let i = 0; i < n; i++) {
        let acc = 0;
        for (let k = 0; k < taps; k++) acc += h[k] * buf[i + taps - 1 - k];
        y[i] = acc;
      }
      hist.set(buf.subarray(n));

      const out = [];
      while (pos < n - 1) {
        const i = Math.floor(pos);
        const a = i < 0 ? prev : y[i];
        out.push(a + (y[i + 1] - a) * (pos - i));
        pos += ratio;
      }
      prev = y[n - 1];
      pos -= n;
      return Float32Array.from(out);
    },
  };
}
