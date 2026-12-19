// The tape: hands the page the microphone's samples with the audio clock's own frame numbers,
// so a take can be cut exactly on the beat.
registerProcessor("tape", class extends AudioWorkletProcessor {
  constructor() { super(); this.b = new Float32Array(1024); this.n = 0; this.f = 0; }
  process(inputs) {
    const c = inputs[0][0];
    if (!this.n) this.f = currentFrame;
    if (c) this.b.set(c, this.n); else this.b.fill(0, this.n, this.n + 128);
    this.n += 128;
    if (this.n === this.b.length) { this.port.postMessage([this.f, this.b.slice()]); this.n = 0; }
    return true;
  }
});
