export interface PcmPlaybackOptions {
  /** Sample rate of incoming 16-bit PCM chunks (Gemini Live defaults to 24000 Hz). */
  sampleRate?: number;
  /** Called when playback starts or stops/interrupts. */
  onPlaybackStateChange?: (isPlaying: boolean) => void;
}

const DEFAULT_PLAYBACK_SAMPLE_RATE = 24000;

/**
 * Buffered 16-bit PCM audio playback controller with seamless scheduling
 * and instant tap-to-interrupt barge-in support.
 */
export class PcmPlaybackController {
  private audioContext: AudioContext | null = null;
  private activeSources = new Set<AudioBufferSourceNode>();
  private nextStartTime = 0;
  private readonly sampleRate: number;
  private readonly onPlaybackStateChange?: (isPlaying: boolean) => void;

  constructor(options: PcmPlaybackOptions = {}) {
    this.sampleRate = options.sampleRate ?? DEFAULT_PLAYBACK_SAMPLE_RATE;
    this.onPlaybackStateChange = options.onPlaybackStateChange;
  }

  isPlaying(): boolean {
    return this.activeSources.size > 0;
  }

  /**
   * Enqueues a 16-bit signed little-endian PCM chunk for gapless playback.
   */
  async enqueue(pcm16Buffer: ArrayBuffer): Promise<void> {
    if (pcm16Buffer.byteLength === 0) {
      return;
    }

    const ctx = await this.ensureContext();
    const int16 = new Int16Array(pcm16Buffer);
    const float32 = new Float32Array(int16.length);

    for (let i = 0; i < int16.length; i++) {
      float32[i] = int16[i] / (int16[i] < 0 ? 0x8000 : 0x7fff);
    }

    const audioBuffer = ctx.createBuffer(1, float32.length, this.sampleRate);
    audioBuffer.copyToChannel(float32, 0);

    const source = ctx.createBufferSource();
    source.buffer = audioBuffer;
    source.connect(ctx.destination);

    const wasEmpty = this.activeSources.size === 0;
    const startAt = Math.max(ctx.currentTime, this.nextStartTime);
    this.nextStartTime = startAt + audioBuffer.duration;

    this.activeSources.add(source);
    source.onended = () => {
      this.activeSources.delete(source);
      if (this.activeSources.size === 0) {
        this.nextStartTime = 0;
        this.onPlaybackStateChange?.(false);
      }
    };

    source.start(startAt);

    if (wasEmpty) {
      this.onPlaybackStateChange?.(true);
    }
  }

  /**
   * Immediately halts all scheduled and playing audio for tap-to-interrupt barge-in.
   */
  interrupt(): void {
    const wasPlaying = this.activeSources.size > 0;

    for (const source of this.activeSources) {
      source.onended = null;
      try {
        source.stop();
      } catch {
        // Ignore if source already stopped
      }
      source.disconnect();
    }

    this.activeSources.clear();
    this.nextStartTime = 0;

    if (wasPlaying) {
      this.onPlaybackStateChange?.(false);
    }
  }

  async dispose(): Promise<void> {
    this.interrupt();
    if (this.audioContext) {
      await this.audioContext.close();
      this.audioContext = null;
    }
  }

  private async ensureContext(): Promise<AudioContext> {
    if (!this.audioContext) {
      this.audioContext = new AudioContext({ sampleRate: this.sampleRate });
    }
    if (this.audioContext.state === "suspended") {
      await this.audioContext.resume();
    }
    return this.audioContext;
  }
}
