import { createBrowserRouter, Link, useParams } from "react-router";
import { AppShell } from "@/components/AppShell";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { LoginPage } from "@/pages/LoginPage";
import { SignupPage } from "@/pages/SignupPage";
import { ComponentHarnessPage } from "@/pages/ComponentHarnessPage";

function HomePage() {
  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-2xl">File an RTI in Your Own Voice</CardTitle>
        <CardDescription>
          Speak your grievance in Hindi, Marathi, Tamil, Telugu, Bengali, Kannada, or English.
          We draft a legally valid RTI Act, 2005 application for you.
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-3 sm:flex-row">
        <Button asChild className="w-full sm:w-auto">
          <Link to="/capture">Start Voice RTI</Link>
        </Button>
        <Button asChild variant="outline" className="w-full sm:w-auto">
          <Link to="/tracker">Track Existing RTI</Link>
        </Button>
      </CardContent>
    </Card>
  );
}

function StagePlaceholder({ title, description }: { title: string; description: string }) {
  const params = useParams();
  return (
    <Card>
      <CardHeader>
        <CardTitle>{title}</CardTitle>
        <CardDescription>{description}</CardDescription>
      </CardHeader>
      {params.id && (
        <CardContent className="text-sm text-muted-foreground">
          Reference ID: <code className="font-mono text-foreground">{params.id}</code>
        </CardContent>
      )}
      {params.userId && (
        <CardContent className="text-sm text-muted-foreground">
          User ID: <code className="font-mono text-foreground">{params.userId}</code>
        </CardContent>
      )}
    </Card>
  );
}

export const router = createBrowserRouter([
  {
    path: "/",
    element: <AppShell />,
    children: [
      { index: true, element: <HomePage /> },
      {
        path: "capture",
        element: (
          <StagePlaceholder
            title="Voice Capture"
            description="Speak your issue in your preferred language to extract RTI facts."
          />
        ),
      },
      {
        path: "confirm/:id",
        element: (
          <StagePlaceholder
            title="Confirm RTI Draft"
            description="Review and confirm your RTI application after native-language read-back."
          />
        ),
      },
      {
        path: "packet/:id",
        element: (
          <StagePlaceholder
            title="Filing Packet"
            description="Download your RTI PDF and follow online or postal filing instructions."
          />
        ),
      },
      {
        path: "tracker",
        element: (
          <StagePlaceholder
            title="RTI Tracker"
            description="Monitor 30-day PIO deadlines, 5-day transfers, and First Appeal eligibility."
          />
        ),
      },
      {
        path: "appeals/:id",
        element: (
          <StagePlaceholder
            title="First Appeal (Section 19(1))"
            description="Generate your First Appeal to the First Appellate Authority."
          />
        ),
      },
      { path: "login", element: <LoginPage /> },
      { path: "signup", element: <SignupPage /> },
      {
        path: "admin/login",
        element: (
          <StagePlaceholder
            title="Admin Sign In"
            description="Restricted portal for NyayaVoice administrators."
          />
        ),
      },
      {
        path: "admin",
        element: (
          <StagePlaceholder
            title="Admin Dashboard"
            description="Monitor citizen RTI filings and agent evaluation runs."
          />
        ),
      },
      {
        path: "admin/users/:userId",
        element: (
          <StagePlaceholder
            title="Admin User Detail"
            description="Inspect per-user RTI applications and agent performance."
          />
        ),
      },
    ],
  },
  ...(import.meta.env.DEV
    ? [
        {
          path: "/__test__/components/:name",
          element: <ComponentHarnessPage />,
        },
      ]
    : []),
]);
