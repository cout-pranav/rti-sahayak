import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { useAuth } from "@/hooks/useAuth";
import { ApiError } from "@/lib/api";

const LANGUAGES = [
  { code: "hi", label: "Hindi (हिन्दी)" },
  { code: "mr", label: "Marathi (मराठी)" },
  { code: "ta", label: "Tamil (தமிழ்)" },
  { code: "te", label: "Telugu (తెలుగు)" },
  { code: "bn", label: "Bengali (বাংলা)" },
  { code: "kn", label: "Kannada (ಕನ್ನಡ)" },
  { code: "en", label: "English" },
];

export function SignupPage() {
  const navigate = useNavigate();
  const { register, registerState } = useAuth();
  const [fullName, setFullName] = useState("");
  const [identifier, setIdentifier] = useState("");
  const [password, setPassword] = useState("");
  const [preferredLanguage, setPreferredLanguage] = useState("hi");
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setErrorMessage(null);
    const trimmed = identifier.trim();
    const isEmail = trimmed.includes("@");

    try {
      await register({
        full_name: fullName.trim() || null,
        email: isEmail ? trimmed : null,
        phone: isEmail ? null : trimmed,
        password,
        preferred_language: preferredLanguage,
      });
      navigate("/tracker");
    } catch (err) {
      setErrorMessage(
        err instanceof ApiError ? err.message : "Could not create account. Please try again.",
      );
    }
  }

  return (
    <div className="mx-auto flex min-h-[80dvh] max-w-md items-center px-4 py-8">
      <Card className="w-full">
        <CardHeader>
          <CardTitle className="text-2xl">
            <h1>Create Account</h1>
          </CardTitle>
          <CardDescription>
            Save your RTI drafts, track 30-day PIO deadlines, and file First Appeals.
          </CardDescription>
        </CardHeader>
        <form onSubmit={handleSubmit}>
          <CardContent className="space-y-4">
            {errorMessage && (
              <Alert variant="destructive">
                <AlertDescription>{errorMessage}</AlertDescription>
              </Alert>
            )}
            <div className="space-y-1.5">
              <label htmlFor="signup-name" className="text-sm font-medium">
                Full Name (optional)
              </label>
              <Input
                id="signup-name"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                placeholder="e.g., Asha Devi"
                autoComplete="name"
              />
            </div>
            <div className="space-y-1.5">
              <label htmlFor="signup-identifier" className="text-sm font-medium">
                Phone Number or Email
              </label>
              <Input
                id="signup-identifier"
                required
                value={identifier}
                onChange={(e) => setIdentifier(e.target.value)}
                placeholder="+91 98765 43210 or you@example.com"
                autoComplete="username"
              />
            </div>
            <div className="space-y-1.5">
              <label htmlFor="signup-language" className="text-sm font-medium">
                Preferred Spoken Language
              </label>
              <Select value={preferredLanguage} onValueChange={setPreferredLanguage}>
                <SelectTrigger id="signup-language">
                  <SelectValue placeholder="Select language" />
                </SelectTrigger>
                <SelectContent>
                  {LANGUAGES.map((lang) => (
                    <SelectItem key={lang.code} value={lang.code}>
                      {lang.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-1.5">
              <label htmlFor="signup-password" className="text-sm font-medium">
                Password (min 8 characters)
              </label>
              <Input
                id="signup-password"
                type="password"
                required
                minLength={8}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                autoComplete="new-password"
              />
            </div>
          </CardContent>
          <CardFooter className="flex flex-col gap-3 pt-4">
            <Button type="submit" className="w-full" disabled={registerState.isPending}>
              {registerState.isPending ? "Creating Account..." : "Create Account"}
            </Button>
            <p className="text-center text-sm text-muted-foreground">
              Already have an account?{" "}
              <Link to="/login" className="font-semibold text-primary underline">
                Sign in
              </Link>
            </p>
          </CardFooter>
        </form>
      </Card>
    </div>
  );
}
