// Mono frames stay on the rendering thread. Only the destination track reaches WebRTC.
class Capture extends AudioWorkletProcessor {
  constructor() {
    super();
    this.frames = new Float32Array(Math.ceil(sampleRate * 4));
    this.read = this.size = 0;
    this.port.onmessage = ({ data }) => {
      if (data === "connected") this.ready = true;
      if (data === "cancel") {
        this.canceled = true;
        this.frames.fill(0);
        this.size = 0;
      }
    };
  }

  process(inputs, outputs) {
    if (this.canceled) return false;
    const input = inputs[0]?.[0];
    const out = outputs[0][0];
    if (!input) return true;
    const buffer = this.frames;
    // Omit leading silence and catch up in pauses, without reordering speech.
    const quiet = input.every(sample => Math.abs(sample) < .002);
    if (!quiet || (this.size && !this.ready)) {
      if (this.size + input.length > buffer.length) {
        this.port.postMessage("overflow");
        buffer.fill(0);
        return false;
      }
      for (let i = 0; i < input.length; ++i) {
        buffer[(this.read + this.size++) % buffer.length] = input[i];
      }
    }
    if (this.ready) {
      for (let i = 0; i < out.length && this.size; ++i) {
        out[i] = buffer[this.read];
        buffer[this.read] = 0;
        this.read = (this.read + 1) % buffer.length;
        this.size--;
      }
    }
    return true;
  }
}
registerProcessor("nova-capture", Capture);
