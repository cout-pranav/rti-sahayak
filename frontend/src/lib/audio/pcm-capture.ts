export interface PcmCaptureOptions {
  /** Called with each 16 kHz, 16-bit mono little-endian PCM frame. */
  onFrame: (frame: ArrayBuffer) => void;
  /** Optional error callback for mic/worklet failures. */
  onError?: (error: Error) => void;
}

const TARGET_SAMPLE_RATE = 16000;

/**
 * Captures microphone audio via Web Audio `AudioWorklet` and emits
 * 16 kHz 16-bit signed PCM frames suitable for Gemini Live WebSocket streaming.
 */
export class PcmCaptureController {
  private audioContext: AudioContext | null = null;
  private mediaStream: MediaStream | null = null;
  private sourceNode: MediaStreamAudioSourceNode | null = null;
  private workletNode: AudioWorkletNode | null = null;
  private capturing = false;
  private readonly options: PcmCaptureOptions;

  constructor(options: PcmCaptureOptions) {
    this.options = options;
  }

  isCapturing(): boolean {
    return this.capturing;
  }

  async start(): Promise<void> {
    if (this.capturing) {
      return;
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          channelCount: 1,
          sampleRate: TARGET_SAMPLE_RATE,
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true,
        },
      });

      const ctx = new AudioContext({ sampleRate: TARGET_SAMPLE_RATE });
      const workletUrl = new URL("./pcm-capture.worklet.ts", import.meta.url);
      await ctx.audioWorklet.addModule(workletUrl);

      if (ctx.state === "suspended") {
        await ctx.resume();
      }

      const source = ctx.createMediaStreamSource(stream);
      const worklet = new AudioWorkletNode(ctx, "pcm-capture-processor");

      worklet.port.onmessage = (event: MessageEvent<ArrayBuffer>) => {
        if (this.capturing && event.data instanceof ArrayBuffer) {
          this.options.onFrame(event.data);
        }
      };

      source.connect(worklet);
      // Connect to destination through a muted gain or leave disconnected;
      // keeping it disconnected from destination avoids mic loopback.
      this.mediaStream = stream;
      this.audioContext = ctx;
      this.sourceNode = source;
      this.workletNode = worklet;
      this.capturing = true;
    } catch (err) {
      await this.stop();
      const error = err instanceof Error ? err : new Error(String(err));
      this.options.onError?.(error);
      throw error;
    }
  }

  async stop(): Promise<void> {
    this.capturing = false;

    if (this.workletNode) {
      this.workletNode.port.onmessage = null;
      this.workletNode.disconnect();
      this.workletNode = null;
    }

    if (this.sourceNode) {
      this.sourceNode.disconnect();
      this.sourceNode = null;
    }

    if (this.mediaStream) {
      for (const track of this.mediaStream.getTracks()) {
        track.stop();
      }
      this.mediaStream = null;
    }

    if (this.audioContext) {
      await this.audioContext.close();
      this.audioContext = null;
    }
  }
}
