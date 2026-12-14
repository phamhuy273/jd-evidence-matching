class EviCaptureProcessor extends AudioWorkletProcessor {
  constructor() {
    super();
    this.count = 0;
    this.sum = 0;
    this.phase = 0;
    this.frame = new Int16Array(640);
    this.index = 0;
  }

  process(inputs) {
    for (const value of inputs[0]?.[0] || []) {
      this.sum += value;
      this.count++;
      this.phase += 16000;
      if (this.phase < sampleRate) continue;
      this.phase -= sampleRate;
      const sample = Math.max(-1, Math.min(1, this.sum / this.count));
      this.frame[this.index++] = Math.round(sample * (sample < 0 ? 32768 : 32767));
      this.count = 0;
      this.sum = 0;
      if (this.index === this.frame.length) {
        const buffer = this.frame.buffer;
        this.port.postMessage(buffer, [buffer]);
        this.frame = new Int16Array(640);
        this.index = 0;
      }
    }
    return true;
  }
}

registerProcessor("evi-pcm-capture", EviCaptureProcessor);
