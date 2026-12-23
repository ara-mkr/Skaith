/* Turns microphone sound into 20 ms pieces at 16 kHz and hands them to the page. Keeps nothing. */
class Ears extends AudioWorkletProcessor {
  constructor() {
    super();
    this.step = sampleRate / 16000;
    this.sum = 0;
    this.count = 0;
    this.at = 0;
    this.piece = new Float32Array(320);
    this.filled = 0;
  }
  process(inputs) {
    const sound = inputs[0] && inputs[0][0];
    if (!sound) return true;
    for (let i = 0; i < sound.length; i++) {
      this.sum += sound[i];
      this.count += 1;
      this.at += 1;
      if (this.at < this.step) continue;
      this.at -= this.step;
      this.piece[this.filled++] = this.sum / this.count;
      this.sum = 0;
      this.count = 0;
      if (this.filled === 320) {
        this.port.postMessage(this.piece.slice());
        this.filled = 0;
      }
    }
    return true;
  }
}
registerProcessor("ears", Ears);
