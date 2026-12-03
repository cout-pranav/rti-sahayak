import { useState } from "react";
import { useParams } from "react-router";
import { SaveAccountModal } from "@/components/SaveAccountModal";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Progress } from "@/components/ui/progress";
import { LoginPage } from "@/pages/LoginPage";
import { SignupPage } from "@/pages/SignupPage";

function SaveAccountModalFixture() {
  const [open, setOpen] = useState(true);
  return (
    <div className="p-4">
      <Button onClick={() => setOpen(true)}>Open Save Account Modal</Button>
      <SaveAccountModal
        open={open}
        onOpenChange={setOpen}
        guestToken="fixture-guest-token"
      />
    </div>
  );
}

function UiPrimitivesFixture() {
  return (
    <div className="space-y-4 p-4">
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            RTI Primitives Fixture
            <Badge>Verified PIO</Badge>
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-3">
          <Alert>
            <AlertTitle>Section 6(1) Ready</AlertTitle>
            <AlertDescription>
              Your application is concise and requests objective government records.
            </AlertDescription>
          </Alert>
          <Progress value={60} aria-label="RTI progress" />
          <Input aria-label="Applicant name" defaultValue="Asha Devi" />
          <Button>Confirm RTI</Button>
        </CardContent>
      </Card>
    </div>
  );
}

export function ComponentHarnessPage() {
  const { name } = useParams<{ name: string }>();

  let content: React.ReactNode;
  switch (name) {
    case "save-account-modal":
      content = <SaveAccountModalFixture />;
      break;
    case "login-page":
      content = <LoginPage />;
      break;
    case "signup-page":
      content = <SignupPage />;
      break;
    case "ui-primitives":
      content = <UiPrimitivesFixture />;
      break;
    default:
      content = (
        <div className="p-4" data-testid="harness-not-found">
          <p className="text-sm font-medium text-destructive">
            Unknown component fixture: <code>{name}</code>
          </p>
        </div>
      );
  }

  return <main>{content}</main>;
}
