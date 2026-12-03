import { useState, type FormEvent } from "react";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useAuth } from "@/hooks/useAuth";
import { ApiError } from "@/lib/api";

interface SaveAccountModalProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  guestToken?: string | null;
  onSuccess?: (claimedDrafts: number) => void;
}

export function SaveAccountModal({
  open,
  onOpenChange,
  guestToken,
  onSuccess,
}: SaveAccountModalProps) {
  const { login, register, loginState, registerState } = useAuth();
  const [tab, setTab] = useState<"signup" | "login">("signup");
  const [fullName, setFullName] = useState("");
  const [identifier, setIdentifier] = useState("");
  const [password, setPassword] = useState("");
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const isPending = loginState.isPending || registerState.isPending;

  async function handleSignup(e: FormEvent) {
    e.preventDefault();
    setErrorMessage(null);
    const trimmed = identifier.trim();
    const isEmail = trimmed.includes("@");
    try {
      const res = await register({
        full_name: fullName.trim() || null,
        email: isEmail ? trimmed : null,
        phone: isEmail ? null : trimmed,
        password,
        guest_token: guestToken ?? undefined,
      });
      onSuccess?.(res.claimed_drafts);
      onOpenChange(false);
    } catch (err) {
      setErrorMessage(
        err instanceof ApiError ? err.message : "Could not create account. Please try again.",
      );
    }
  }

  async function handleLogin(e: FormEvent) {
    e.preventDefault();
    setErrorMessage(null);
    try {
      const res = await login({
        identifier: identifier.trim(),
        password,
        guest_token: guestToken ?? undefined,
      });
      onSuccess?.(res.claimed_drafts);
      onOpenChange(false);
    } catch (err) {
      setErrorMessage(
        err instanceof ApiError ? err.message : "Invalid credentials. Please try again.",
      );
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Save &amp; Track Your RTI</DialogTitle>
          <DialogDescription>
            Create a free account or sign in to keep your current RTI draft and track its 30-day
            deadline.
          </DialogDescription>
        </DialogHeader>

        {errorMessage && (
          <Alert variant="destructive">
            <AlertDescription>{errorMessage}</AlertDescription>
          </Alert>
        )}

        <Tabs
          value={tab}
          onValueChange={(v) => {
            setTab(v as "signup" | "login");
            setErrorMessage(null);
          }}
        >
          <TabsList className="grid w-full grid-cols-2">
            <TabsTrigger value="signup">Create Account</TabsTrigger>
            <TabsTrigger value="login">Sign In</TabsTrigger>
          </TabsList>

          <TabsContent value="signup" className="mt-4">
            <form onSubmit={handleSignup} className="space-y-4">
              <div className="space-y-1.5">
                <label htmlFor="modal-full-name" className="text-sm font-medium">
                  Full Name (optional)
                </label>
                <Input
                  id="modal-full-name"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="e.g., Asha Devi"
                  autoComplete="name"
                />
              </div>
              <div className="space-y-1.5">
                <label htmlFor="modal-signup-id" className="text-sm font-medium">
                  Phone Number or Email
                </label>
                <Input
                  id="modal-signup-id"
                  required
                  value={identifier}
                  onChange={(e) => setIdentifier(e.target.value)}
                  placeholder="+91 98765 43210 or you@example.com"
                  autoComplete="username"
                />
              </div>
              <div className="space-y-1.5">
                <label htmlFor="modal-signup-password" className="text-sm font-medium">
                  Password (min 8 characters)
                </label>
                <Input
                  id="modal-signup-password"
                  type="password"
                  required
                  minLength={8}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  autoComplete="new-password"
                />
              </div>
              <Button type="submit" className="w-full" disabled={isPending}>
                {isPending ? "Saving Draft..." : "Save Draft & Create Account"}
              </Button>
            </form>
          </TabsContent>

          <TabsContent value="login" className="mt-4">
            <form onSubmit={handleLogin} className="space-y-4">
              <div className="space-y-1.5">
                <label htmlFor="modal-login-id" className="text-sm font-medium">
                  Phone Number or Email
                </label>
                <Input
                  id="modal-login-id"
                  required
                  value={identifier}
                  onChange={(e) => setIdentifier(e.target.value)}
                  placeholder="+91 98765 43210 or you@example.com"
                  autoComplete="username"
                />
              </div>
              <div className="space-y-1.5">
                <label htmlFor="modal-login-password" className="text-sm font-medium">
                  Password
                </label>
                <Input
                  id="modal-login-password"
                  type="password"
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  autoComplete="current-password"
                />
              </div>
              <Button type="submit" className="w-full" disabled={isPending}>
                {isPending ? "Signing In..." : "Sign In & Claim Draft"}
              </Button>
            </form>
          </TabsContent>
        </Tabs>
      </DialogContent>
    </Dialog>
  );
}
