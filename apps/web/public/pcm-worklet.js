// AudioWorklet: mengubah float menjadi Int16 PCM dan mengumpulkan ~100 ms
// (1600 sampel pada 16 kHz) sebelum mengirim ke thread utama.
// Sesuai Bagian 10.2 Brief Teknis.
class PcmWorklet extends AudioWorkletProcessor {
  constructor() { super(); this.parts = []; this.count = 0; }
  process(inputs) {
    const ch = inputs[0][0];
    if (ch) {
      const out = new Int16Array(ch.length);
      for (let i = 0; i < ch.length; i++) {
        const s = Math.max(-1, Math.min(1, ch[i]));
        out[i] = s < 0 ? s * 0x8000 : s * 0x7fff;
      }
      this.parts.push(out);
      this.count += out.length;
      if (this.count >= 1600) {
        const merged = new Int16Array(this.count);
        let o = 0;
        for (const p of this.parts) { merged.set(p, o); o += p.length; }
        this.port.postMessage(merged.buffer, [merged.buffer]);
        this.parts = [];
        this.count = 0;
      }
    }
    return true;
  }
}
registerProcessor('pcm-worklet', PcmWorklet);
