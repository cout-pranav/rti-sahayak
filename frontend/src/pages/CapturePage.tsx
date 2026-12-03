import { useState } from "react";
import { ChevronDown, ChevronUp, Mic, Square, Volume2 } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { useVoiceSession, type VoiceSessionState } from "@/hooks/useVoiceSession";
import { cn } from "@/lib/utils";

export type SupportedLanguage = "hi" | "en" | "mr" | "ta" | "te" | "bn" | "kn";

export interface ExtractedFactSlot {
  key: string;
  label: string;
  value: string | null;
}

export interface CapturePageProps {
  rtiId?: string;
  initialLanguage?: SupportedLanguage;
  initialFacts?: ExtractedFactSlot[];
}

const LANGUAGES: { code: SupportedLanguage; label: string }[] = [
  { code: "hi", label: "हिन्दी (HI)" },
  { code: "en", label: "English (EN)" },
  { code: "mr", label: "मराठी (MR)" },
  { code: "ta", label: "தமிழ் (TA)" },
  { code: "te", label: "తెలుగు (TE)" },
  { code: "bn", label: "বাংলা (BN)" },
  { code: "kn", label: "ಕನ್ನಡ (KN)" },
];

const DEFAULT_FACTS: ExtractedFactSlot[] = [
  { key: "department", label: "Public Authority / Dept", value: null },
  { key: "subject", label: "Information Requested", value: null },
  { key: "time_period", label: "Time Period", value: null },
  { key: "location", label: "District / State", value: null },
  { key: "bpl_eligible", label: "BPL Fee Exemption (Sec 7(5))", value: null },
];

const STATE_LABELS: Record<VoiceSessionState, string> = {
  IDLE: "Tap to Speak",
  CONNECTING: "Connecting...",
  LISTENING: "Listening — Tap to Stop",
  AI_SPEAKING: "AI Speaking — Tap to Interrupt",
  RECONNECTING: "Reconnecting...",
  ERROR: "Connection Error — Tap to Retry",
};

const WAVEFORM_BARS = [0.4, 0.75, 1, 0.65, 0.9, 0.5, 0.8, 0.6, 0.95, 0.45];

export function CapturePage({
  rtiId = "draft-local",
  initialLanguage = "hi",
  initialFacts = DEFAULT_FACTS,
}: CapturePageProps) {
  const [language, setLanguage] = useState<SupportedLanguage>(initialLanguage);
  const [factsOpen, setFactsOpen] = useState(true);

  const { state, transcript, error, start, stop, interrupt } = useVoiceSession({
    rtiId,
  });

  const isListening = state === "LISTENING";
  const isSpeaking = state === "AI_SPEAKING";
  const isActive = isListening || isSpeaking || state === "CONNECTING" || state === "RECONNECTING";

  const handleOrbClick = () => {
    if (isSpeaking) {
      interrupt();
      return;
    }
    if (isActive) {
      void stop();
      return;
    }
    void start();
  };

  const capturedCount = initialFacts.filter((f) => Boolean(f.value)).length;

  return (
    <div className="mx-auto flex max-w-2xl flex-col gap-5">
      {/* Language Selector Pill */}
      <div
        className="flex flex-wrap items-center justify-center gap-1.5 rounded-full border bg-card p-1.5 shadow-xs"
        role="group"
        aria-label="Spoken language selector"
      >
        {LANGUAGES.map((lang) => {
          const selected = language === lang.code;
          return (
            <button
              key={lang.code}
              type="button"
              aria-pressed={selected}
              onClick={() => setLanguage(lang.code)}
              className={cn(
                "rounded-full px-3 py-1 text-xs font-medium transition-colors",
                selected
                  ? "bg-primary text-primary-foreground"
                  : "text-muted-foreground hover:bg-muted hover:text-foreground",
              )}
            >
              {lang.label}
            </button>
          );
        })}
      </div>

      {/* Microphone Orb + Animated Waveform */}
      <Card className="items-center text-center">
        <CardContent className="flex flex-col items-center gap-5 pt-6">
          <button
            type="button"
            onClick={handleOrbClick}
            aria-label={STATE_LABELS[state]}
            className={cn(
              "relative flex h-28 w-28 items-center justify-center rounded-full border-4 transition-all focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
              isListening &&
                "border-primary bg-primary text-primary-foreground shadow-lg ring-4 ring-primary/25",
              isSpeaking &&
                "border-amber-500 bg-amber-500 text-white shadow-lg ring-4 ring-amber-500/25",
              !isListening &&
                !isSpeaking &&
                "border-primary/30 bg-primary/10 text-primary hover:bg-primary/20",
            )}
          >
            {isSpeaking ? (
              <Volume2 className="h-10 w-10" aria-hidden="true" />
            ) : isListening ? (
              <Square className="h-9 w-9" aria-hidden="true" />
            ) : (
              <Mic className="h-10 w-10" aria-hidden="true" />
            )}
          </button>

          <div className="space-y-1">
            <p className="text-base font-semibold" data-testid="voice-state-label">
              {STATE_LABELS[state]}
            </p>
            {error && (
              <p className="text-xs text-destructive" role="alert">
                {error}
              </p>
            )}
          </div>

          {/* Animated Waveform */}
          <div
            className="flex h-10 items-center justify-center gap-1.5"
            aria-hidden="true"
            data-testid="voice-waveform"
          >
            {WAVEFORM_BARS.map((height, idx) => (
              <span
                key={idx}
                className={cn(
                  "w-1.5 rounded-full transition-all duration-300",
                  isListening || isSpeaking
                    ? "animate-pulse bg-primary"
                    : "bg-muted-foreground/30",
                )}
                style={{
                  height:
                    isListening || isSpeaking
                      ? `${Math.round(height * 36)}px`
                      : "8px",
                  animationDelay: `${idx * 75}ms`,
                }}
              />
            ))}
          </div>
        </CardContent>
      </Card>

      {/* Live Transcript Feed */}
      {transcript.length > 0 && (
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-sm font-medium">Live Transcript</CardTitle>
          </CardHeader>
          <CardContent className="max-h-48 space-y-2 overflow-y-auto text-sm">
            {transcript.map((entry) => (
              <div
                key={entry.id}
                className={cn(
                  "rounded-md px-3 py-2",
                  entry.speaker === "user"
                    ? "bg-muted text-foreground"
                    : "bg-primary/10 text-foreground",
                )}
              >
                <span className="mr-2 text-xs font-semibold uppercase text-muted-foreground">
                  {entry.speaker === "user" ? "You" : "Assistant"}
                </span>
                <span>{entry.text}</span>
              </div>
            ))}
          </CardContent>
        </Card>
      )}

      {/* Collapsible Live Extracted Facts Card */}
      <Card>
        <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-3">
          <div className="flex items-center gap-2">
            <CardTitle className="text-base">Extracted Facts</CardTitle>
            <Badge variant="secondary">
              {capturedCount}/{initialFacts.length} captured
            </Badge>
          </div>
          <Button
            type="button"
            variant="ghost"
            size="sm"
            onClick={() => setFactsOpen((prev) => !prev)}
            aria-expanded={factsOpen}
            aria-controls="extracted-facts-panel"
          >
            {factsOpen ? (
              <ChevronUp className="h-4 w-4" aria-hidden="true" />
            ) : (
              <ChevronDown className="h-4 w-4" aria-hidden="true" />
            )}
            <span className="sr-only">Toggle extracted facts</span>
          </Button>
        </CardHeader>
        {factsOpen && (
          <CardContent id="extracted-facts-panel" className="space-y-2.5">
            {initialFacts.map((slot) => (
              <div
                key={slot.key}
                className="flex items-center justify-between gap-3 rounded-md border px-3 py-2 text-sm"
              >
                <div>
                  <p className="font-medium">{slot.label}</p>
                  <p className="text-xs text-muted-foreground">
                    {slot.value ?? "Not yet provided"}
                  </p>
                </div>
                <Badge variant={slot.value ? "default" : "outline"}>
                  {slot.value ? "Captured" : "Missing"}
                </Badge>
              </div>
            ))}
          </CardContent>
        )}
      </Card>
    </div>
  );
}
