import { useState } from "react";
import { useNavigate, useParams } from "react-router";
import { CheckCircle2, AlertTriangle, Volume2, Mic, Pencil, Check } from "lucide-react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useVoiceSession } from "@/hooks/useVoiceSession";

export interface LegalLinterBadge {
  id: string;
  label: string;
  status: "pass" | "warn";
}

export interface ConfirmPageProps {
  rtiId?: string;
  initialQuestions?: string[];
  initialBadges?: LegalLinterBadge[];
  publicAuthority?: string;
}

const DEFAULT_QUESTIONS = [
  "Please provide certified copies of the work order and tender documents for the road repair work carried out on MG Road between April 2025 and October 2025.",
  "Please provide the name and designation of the inspecting engineer who certified completion of the above-mentioned work.",
  "Please provide copies of the measurement book (MB) entries and bills cleared for the said work.",
];

const DEFAULT_BADGES: LegalLinterBadge[] = [
  { id: "sec-6-1", label: "Section 6(1) & 2(f) Objective", status: "pass" },
  { id: "word-limit", label: "≤500 Words", status: "pass" },
  { id: "sec-8-1-j", label: "Section 8(1)(j) Privacy Screened", status: "pass" },
];

export function ConfirmPage({
  rtiId: propRtiId,
  initialQuestions = DEFAULT_QUESTIONS,
  initialBadges = DEFAULT_BADGES,
  publicAuthority = "Public Works Department (PWD)",
}: ConfirmPageProps) {
  const params = useParams<{ id: string }>();
  const navigate = useNavigate();
  const rtiId = propRtiId ?? params.id ?? "draft-local";

  const [questions, setQuestions] = useState<string[]>(initialQuestions);
  const [editing, setEditing] = useState(false);
  const [draftText, setDraftText] = useState(initialQuestions.join("\n"));
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);

  const { state, start, stop } = useVoiceSession({ rtiId });
  const isListening = state === "LISTENING";
  const isSpeaking = state === "AI_SPEAKING";

  const handleSaveManualEdit = () => {
    const parsed = draftText
      .split("\n")
      .map((line) => line.trim())
      .filter(Boolean);
    if (parsed.length > 0) {
      setQuestions(parsed);
    }
    setEditing(false);
  };

  const handleListenReadBack = () => {
    if (isSpeaking) {
      void stop();
    } else {
      void start();
    }
  };

  const handleSpeakChange = () => {
    if (isListening) {
      void stop();
    } else {
      void start();
    }
  };

  const handleApproveAndContinue = async () => {
    setSubmitting(true);
    setSubmitError(null);
    try {
      const res = await fetch(`/api/rtis/${encodeURIComponent(rtiId)}/confirm`, {
        method: "POST",
        credentials: "include",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ questions }),
      });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(
          (body as { detail?: string }).detail ?? `Confirmation failed (${res.status})`,
        );
      }
      navigate(`/packet/${encodeURIComponent(rtiId)}`);
    } catch (err) {
      setSubmitError(err instanceof Error ? err.message : "Failed to confirm RTI");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="mx-auto flex max-w-2xl flex-col gap-5">
      <Card>
        <CardHeader>
          <CardTitle>Confirm Your RTI Application</CardTitle>
          <CardDescription>
            Addressed to PIO, <span className="font-medium text-foreground">{publicAuthority}</span>
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {/* Legal Linter Badges */}
          <div className="flex flex-wrap gap-2" aria-label="Legal linter checks">
            {initialBadges.map((badge) => (
              <Badge
                key={badge.id}
                variant={badge.status === "pass" ? "default" : "secondary"}
                className={
                  badge.status === "pass"
                    ? "bg-emerald-800 text-white hover:bg-emerald-900"
                    : "bg-amber-500/20 text-amber-800 dark:text-amber-300"
                }
              >
                {badge.status === "pass" ? (
                  <CheckCircle2 className="mr-1 h-3.5 w-3.5" aria-hidden="true" />
                ) : (
                  <AlertTriangle className="mr-1 h-3.5 w-3.5" aria-hidden="true" />
                )}
                {badge.label}
              </Badge>
            ))}
          </div>

          {/* Numbered Section 6(1) Questions or Manual Edit Fallback */}
          {editing ? (
            <div className="space-y-2">
              <label htmlFor="manual-rti-edit" className="text-sm font-medium">
                Edit questions (one per line)
              </label>
              <textarea
                id="manual-rti-edit"
                rows={6}
                value={draftText}
                onChange={(e) => setDraftText(e.target.value)}
                className="w-full rounded-md border bg-background p-3 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              />
              <div className="flex justify-end gap-2">
                <Button type="button" variant="outline" size="sm" onClick={() => setEditing(false)}>
                  Cancel
                </Button>
                <Button type="button" size="sm" onClick={handleSaveManualEdit}>
                  <Check className="mr-1.5 h-4 w-4" aria-hidden="true" />
                  Save Changes
                </Button>
              </div>
            </div>
          ) : (
            <ol className="list-decimal space-y-2.5 pl-5 text-sm leading-relaxed">
              {questions.map((q, idx) => (
                <li key={idx} className="rounded-md bg-muted/50 px-3 py-2">
                  {q}
                </li>
              ))}
            </ol>
          )}

          {/* Voice Read-Back & Revision Controls */}
          <div className="flex flex-wrap gap-2 pt-2">
            <Button
              type="button"
              variant="outline"
              onClick={handleListenReadBack}
              aria-pressed={isSpeaking}
            >
              <Volume2 className="mr-2 h-4 w-4" aria-hidden="true" />
              {isSpeaking ? "Stop Read-Back" : "Listen in My Language"}
            </Button>

            <Button
              type="button"
              variant="outline"
              onClick={handleSpeakChange}
              aria-pressed={isListening}
            >
              <Mic className="mr-2 h-4 w-4" aria-hidden="true" />
              {isListening ? "Stop Speaking" : "Speak a Change"}
            </Button>

            {!editing && (
              <Button
                type="button"
                variant="ghost"
                onClick={() => {
                  setDraftText(questions.join("\n"));
                  setEditing(true);
                }}
              >
                <Pencil className="mr-2 h-4 w-4" aria-hidden="true" />
                Edit Manually
              </Button>
            )}
          </div>

          {submitError && (
            <Alert variant="destructive">
              <AlertTitle>Confirmation Error</AlertTitle>
              <AlertDescription>{submitError}</AlertDescription>
            </Alert>
          )}

          {/* Explicit Approve & Continue */}
          <div className="flex justify-end border-t pt-4">
            <Button
              type="button"
              size="lg"
              disabled={submitting || questions.length === 0}
              onClick={() => void handleApproveAndContinue()}
            >
              {submitting ? "Confirming..." : "Approve & Continue"}
            </Button>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
