/**
 * AudioWorkletProcessor that captures mono microphone input, resamples to 16 kHz
 * if the AudioContext runs at a different rate, and posts 16-bit signed PCM
 * frames (Int16Array) to the main thread.
 */

interface AudioWorkletProcessorImpl {
  readonly port: MessagePort;
  process(
    inputs: Float32Array[][],
    outputs: Float32Array[][],
    parameters: Record<string, Float32Array>,
  ): boolean;
}

declare const AudioWorkletProcessor: {
  prototype: AudioWorkletProcessorImpl;
  new (): AudioWorkletProcessorImpl;
};

declare function registerProcessor(
  name: string,
  processorCtor: new () => AudioWorkletProcessorImpl,
): void;

declare const sampleRate: number;

const TARGET_SAMPLE_RATE = 16000;
// 20 ms at 16 kHz = 320 samples (640 bytes per frame)
const FRAME_SAMPLES = 320;

class PcmCaptureWorkletProcessor extends AudioWorkletProcessor {
  private buffer = new Float32Array(FRAME_SAMPLES);
  private bufferIndex = 0;

  process(inputs: Float32Array[][]): boolean {
    const input = inputs[0]?.[0];
    if (!input || input.length === 0) {
      return true;
    }

    if (sampleRate === TARGET_SAMPLE_RATE) {
      this.pushSamples(input);
    } else {
      const resampled = this.downsample(input, sampleRate, TARGET_SAMPLE_RATE);
      this.pushSamples(resampled);
    }

    return true;
  }

  private pushSamples(samples: Float32Array): void {
    for (let i = 0; i < samples.length; i++) {
      this.buffer[this.bufferIndex++] = samples[i];
      if (this.bufferIndex >= FRAME_SAMPLES) {
        this.flushFrame();
      }
    }
  }

  private flushFrame(): void {
    const pcm16 = new Int16Array(FRAME_SAMPLES);
    for (let i = 0; i < FRAME_SAMPLES; i++) {
      const clamped = Math.max(-1, Math.min(1, this.buffer[i]));
      pcm16[i] = clamped < 0 ? clamped * 0x8000 : clamped * 0x7fff;
    }
    this.port.postMessage(pcm16.buffer, [pcm16.buffer]);
    this.bufferIndex = 0;
  }

  private downsample(
    input: Float32Array,
    inputRate: number,
    outputRate: number,
  ): Float32Array {
    const ratio = inputRate / outputRate;
    const outputLength = Math.floor(input.length / ratio);
    const result = new Float32Array(outputLength);
    for (let i = 0; i < outputLength; i++) {
      const start = Math.floor(i * ratio);
      const end = Math.min(Math.floor((i + 1) * ratio), input.length);
      let sum = 0;
      let count = 0;
      for (let j = start; j < end; j++) {
        sum += input[j];
        count++;
      }
      result[i] = count > 0 ? sum / count : 0;
    }
    return result;
  }
}

registerProcessor("pcm-capture-processor", PcmCaptureWorkletProcessor);
