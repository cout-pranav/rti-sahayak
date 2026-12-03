import { useCallback, useEffect, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { PcmCaptureController, PcmPlaybackController } from "@/lib/audio";

export type VoiceSessionState =
  | "IDLE"
  | "CONNECTING"
  | "LISTENING"
  | "AI_SPEAKING"
  | "RECONNECTING"
  | "ERROR";

export interface TranscriptEntry {
  id: string;
  speaker: "user" | "assistant";
  text: string;
  isFinal: boolean;
  timestamp: number;
}

export interface UseVoiceSessionOptions {
  rtiId: string;
  /** Optional WebSocket base URL override (defaults to current origin ws/wss). */
  wsBaseUrl?: string;
  /** Sample rate of incoming AI PCM audio (defaults to 24000 Hz). */
  playbackSampleRate?: number;
  /** Maximum automatic reconnect attempts on unexpected disconnect. */
  maxReconnectAttempts?: number;
}

interface VoiceServerEvent {
  type: string;
  speaker?: "user" | "assistant";
  text?: string;
  is_final?: boolean;
  facts?: unknown;
  draft?: unknown;
  error?: string;
}

const DEFAULT_MAX_RECONNECTS = 3;

function buildVoiceWsUrl(rtiId: string, wsBaseUrl?: string): string {
  if (wsBaseUrl) {
    return `${wsBaseUrl.replace(/\/$/, "")}/ws/voice/${encodeURIComponent(rtiId)}`;
  }
  const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
  return `${protocol}//${window.location.host}/ws/voice/${encodeURIComponent(rtiId)}`;
}

export function useVoiceSession({
  rtiId,
  wsBaseUrl,
  playbackSampleRate = 24000,
  maxReconnectAttempts = DEFAULT_MAX_RECONNECTS,
}: UseVoiceSessionOptions) {
  const queryClient = useQueryClient();

  const [state, setState] = useState<VoiceSessionState>("IDLE");
  const [transcript, setTranscript] = useState<TranscriptEntry[]>([]);
  const [error, setError] = useState<string | null>(null);

  const wsRef = useRef<WebSocket | null>(null);
  const captureRef = useRef<PcmCaptureController | null>(null);
  const playbackRef = useRef<PcmPlaybackController | null>(null);
  const reconnectAttemptsRef = useRef(0);
  const reconnectTimerRef = useRef<number | null>(null);
  const manualStopRef = useRef(false);

  const clearReconnectTimer = useCallback(() => {
    if (reconnectTimerRef.current !== null) {
      window.clearTimeout(reconnectTimerRef.current);
      reconnectTimerRef.current = null;
    }
  }, []);

  const appendTranscript = useCallback(
    (speaker: "user" | "assistant", text: string, isFinal: boolean) => {
      if (!text.trim()) return;
      setTranscript((prev) => {
        const last = prev[prev.length - 1];
        if (last && last.speaker === speaker && !last.isFinal) {
          const updated = [...prev];
          updated[updated.length - 1] = {
            ...last,
            text,
            isFinal,
            timestamp: Date.now(),
          };
          return updated;
        }
        return [
          ...prev,
          {
            id: `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
            speaker,
            text,
            isFinal,
            timestamp: Date.now(),
          },
        ];
      });
    },
    [],
  );

  const handleServerEvent = useCallback(
    (event: VoiceServerEvent) => {
      switch (event.type) {
        case "transcript": {
          appendTranscript(
            event.speaker ?? "user",
            event.text ?? "",
            Boolean(event.is_final),
          );
          break;
        }
        case "facts_updated": {
          if (event.facts !== undefined) {
            queryClient.setQueryData(
              ["rti", rtiId],
              (old: Record<string, unknown> | undefined) =>
                old ? { ...old, facts: event.facts } : old,
            );
          }
          void queryClient.invalidateQueries({ queryKey: ["rti", rtiId] });
          break;
        }
        case "draft_ready": {
          if (event.draft !== undefined) {
            queryClient.setQueryData(
              ["rti", rtiId],
              (old: Record<string, unknown> | undefined) =>
                old ? { ...old, draft: event.draft } : old,
            );
          }
          void queryClient.invalidateQueries({ queryKey: ["rti", rtiId] });
          void queryClient.invalidateQueries({ queryKey: ["rti-list"] });
          break;
        }
        case "error": {
          setError(event.error ?? "Voice session error");
          setState("ERROR");
          break;
        }
        default:
          break;
      }
    },
    [appendTranscript, queryClient, rtiId],
  );

  const stop = useCallback(async () => {
    manualStopRef.current = true;
    clearReconnectTimer();

    if (wsRef.current) {
      wsRef.current.onopen = null;
      wsRef.current.onmessage = null;
      wsRef.current.onerror = null;
      wsRef.current.onclose = null;
      if (
        wsRef.current.readyState === WebSocket.OPEN ||
        wsRef.current.readyState === WebSocket.CONNECTING
      ) {
        wsRef.current.close(1000, "Client stopped session");
      }
      wsRef.current = null;
    }

    if (captureRef.current) {
      await captureRef.current.stop();
      captureRef.current = null;
    }

    if (playbackRef.current) {
      await playbackRef.current.dispose();
      playbackRef.current = null;
    }

    reconnectAttemptsRef.current = 0;
    setState("IDLE");
  }, [clearReconnectTimer]);

  const connectInternal = useCallback(
    async (isReconnect: boolean) => {
      if (!rtiId) return;

      setError(null);
      setState(isReconnect ? "RECONNECTING" : "CONNECTING");

      if (!playbackRef.current) {
        playbackRef.current = new PcmPlaybackController({
          sampleRate: playbackSampleRate,
          onPlaybackStateChange: (isPlaying) => {
            setState((prev) => {
              if (prev === "IDLE" || prev === "ERROR") return prev;
              return isPlaying ? "AI_SPEAKING" : "LISTENING";
            });
          },
        });
      }

      if (!captureRef.current) {
        captureRef.current = new PcmCaptureController({
          onFrame: (frame) => {
            if (wsRef.current?.readyState === WebSocket.OPEN) {
              wsRef.current.send(frame);
            }
          },
          onError: (err) => {
            setError(err.message);
            setState("ERROR");
          },
        });
      }

      const ws = new WebSocket(buildVoiceWsUrl(rtiId, wsBaseUrl));
      ws.binaryType = "arraybuffer";
      wsRef.current = ws;

      ws.onopen = async () => {
        reconnectAttemptsRef.current = 0;
        try {
          await captureRef.current?.start();
          if (!manualStopRef.current) {
            setState("LISTENING");
          }
        } catch (err) {
          const message =
            err instanceof Error ? err.message : "Microphone access failed";
          setError(message);
          setState("ERROR");
        }
      };

      ws.onmessage = (msg: MessageEvent) => {
        if (msg.data instanceof ArrayBuffer) {
          void playbackRef.current?.enqueue(msg.data);
          return;
        }
        if (typeof msg.data === "string") {
          try {
            const parsed = JSON.parse(msg.data) as VoiceServerEvent;
            handleServerEvent(parsed);
          } catch {
            // Ignore malformed non-JSON text frames
          }
        }
      };

      ws.onerror = () => {
        setError("WebSocket connection error");
      };

      ws.onclose = () => {
        if (manualStopRef.current) {
          return;
        }
        if (reconnectAttemptsRef.current < maxReconnectAttempts) {
          reconnectAttemptsRef.current += 1;
          const delayMs = Math.min(1000 * 2 ** (reconnectAttemptsRef.current - 1), 8000);
          setState("RECONNECTING");
          reconnectTimerRef.current = window.setTimeout(() => {
            void connectInternal(true);
          }, delayMs);
        } else {
          setError("Voice connection lost");
          setState("ERROR");
        }
      };
    },
    [
      handleServerEvent,
      maxReconnectAttempts,
      playbackSampleRate,
      rtiId,
      wsBaseUrl,
    ],
  );

  const start = useCallback(async () => {
    manualStopRef.current = false;
    reconnectAttemptsRef.current = 0;
    await connectInternal(false);
  }, [connectInternal]);

  const interrupt = useCallback(() => {
    playbackRef.current?.interrupt();
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: "interrupt" }));
    }
    setState((prev) => (prev === "AI_SPEAKING" ? "LISTENING" : prev));
  }, []);

  const clearTranscript = useCallback(() => {
    setTranscript([]);
  }, []);

  useEffect(() => {
    return () => {
      void stop();
    };
  }, [stop]);

  return {
    state,
    transcript,
    error,
    start,
    stop,
    interrupt,
    clearTranscript,
  };
}
