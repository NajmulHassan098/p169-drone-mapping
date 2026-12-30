import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import { Link, useLocation, useNavigate, useSearchParams } from "react-router-dom";
import { Map } from "lucide-react";

import { api } from "../api/client";
import { Alert, Button } from "../components/ui";
import { PasswordField } from "../components/AuthFields";

function AuthShell({
  title,
  subtitle,
  children,
}: {
  title: string;
  subtitle: ReactNode;
  children: ReactNode;
}) {
  useEffect(() => {
    void api.getCsrf().catch(() => undefined);
  }, []);
  return (
    <main className="auth-page">
      <section className="auth-card" aria-labelledby="auth-title">
        <Link className="auth-brand" to="/" aria-label="Drone Mapping and Photogrammetry home">
          <span className="brand-mark"><Map size={20} /></span>
          <span>Drone Mapping and Photogrammetry</span>
        </Link>
        <h1 id="auth-title">{title}</h1>
        <div className="auth-subtitle">{subtitle}</div>
        {children}
      </section>
    </main>
  );
}

export function SignUpPage() {
  const navigate = useNavigate();
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [organisation, setOrganisation] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    if (password.length < 10) {
      setError("Password must be at least 10 characters.");
      return;
    }
    if (password !== confirmPassword) {
      setError("Password confirmation does not match.");
      return;
    }
    setBusy(true);
    try {
      await api.getCsrf();
      await api.signUp({ full_name: fullName, email, organisation, password, confirm_password: confirmPassword });
      navigate("/projects", { replace: true });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create account.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthShell title="Create your account" subtitle={<>Start a new mapping workspace. Already registered? <Link to="/signin">Sign In</Link></>}>
      <form className="auth-form" onSubmit={submit}>
        {error && <Alert tone="danger">{error}</Alert>}
        <div className="field"><label htmlFor="full-name">Full name</label><input id="full-name" value={fullName} onChange={(e) => setFullName(e.target.value)} autoComplete="name" required /></div>
        <div className="field"><label htmlFor="signup-email">Email</label><input id="signup-email" type="email" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="email" required /></div>
        <div className="field"><label htmlFor="organisation">Organisation</label><input id="organisation" value={organisation} onChange={(e) => setOrganisation(e.target.value)} autoComplete="organization" /></div>
        <PasswordField label="Password" value={password} onChange={(e) => setPassword(e.target.value)} hint="Use at least 10 characters." autoComplete="new-password" required />
        <PasswordField label="Confirm password" value={confirmPassword} onChange={(e) => setConfirmPassword(e.target.value)} autoComplete="new-password" required />
        <Button type="submit" variant="primary" disabled={busy}>{busy ? "Creating account…" : "Sign Up"}</Button>
      </form>
    </AuthShell>
  );
}

export function SignInPage() {
  const navigate = useNavigate();
  const location = useLocation();
  const successMessage =
    typeof location.state === "object" &&
    location.state !== null &&
    "message" in location.state &&
    typeof location.state.message === "string"
      ? location.state.message
      : null;
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [remember, setRemember] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  function getDestination(state: unknown): string {
    if (
      typeof state !== "object" ||
      state === null ||
      !("from" in state) ||
      typeof state.from !== "string" ||
      !state.from.startsWith("/") ||
      state.from.startsWith("//")
    ) {
      return "/projects";
    }
    return state.from;
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setBusy(true);
    try {
      await api.getCsrf();
      await api.signIn({ email, password, remember_me: remember });
      navigate(getDestination(location.state), { replace: true });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not sign in.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthShell title="Sign in" subtitle={<>New to the platform? <Link to="/signup">Create an account</Link></>}>
      <form className="auth-form" onSubmit={submit}>
        {successMessage && <Alert tone="success">{successMessage}</Alert>}
        {error && <Alert tone="danger">{error}</Alert>}
        <div className="field"><label htmlFor="signin-email">Email</label><input id="signin-email" type="email" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="email" required /></div>
        <PasswordField label="Password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" required />
        <div className="auth-options">
          <label><input type="checkbox" checked={remember} onChange={(e) => setRemember(e.target.checked)} /> Remember me</label>
          <Link to="/forgot-password">Forgot password?</Link>
        </div>
        <Button type="submit" variant="primary" disabled={busy}>{busy ? "Signing in…" : "Sign In"}</Button>
      </form>
    </AuthShell>
  );
}

export function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [sent, setSent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setBusy(true);
    try {
      await api.getCsrf();
      await api.forgotPassword(email);
      setSent(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not request a reset link.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthShell title="Forgot password" subtitle="We will send reset instructions if the email is registered.">
      {sent ? (
        <Alert tone="info">If this email is registered, a password reset link has been sent.</Alert>
      ) : (
        <form className="auth-form" onSubmit={submit}>
          {error && <Alert tone="danger">{error}</Alert>}
          <div className="field"><label htmlFor="forgot-email">Email</label><input id="forgot-email" type="email" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="email" required /></div>
          <Button type="submit" variant="primary" disabled={busy}>{busy ? "Sending…" : "Send reset link"}</Button>
        </form>
      )}
      <p className="auth-back-link"><Link to="/signin">Back to Sign In</Link></p>
    </AuthShell>
  );
}

export function ResetPasswordPage() {
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const token = searchParams.get("token") || "";
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    if (password.length < 10) {
      setError("Password must be at least 10 characters.");
      return;
    }
    if (password !== confirmPassword) {
      setError("Password confirmation does not match.");
      return;
    }
    setBusy(true);
    try {
      await api.getCsrf();
      const response = await api.resetPassword({ token, password, confirm_password: confirmPassword });
      navigate("/signin", { replace: true, state: { message: response.message } });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not reset password.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthShell title="Reset password" subtitle="Choose a new password for your account.">
      <form className="auth-form" onSubmit={submit}>
        {!token && <Alert tone="danger">This reset link is missing or invalid.</Alert>}
        {error && <Alert tone="danger">{error}</Alert>}
        <PasswordField label="New password" value={password} onChange={(e) => setPassword(e.target.value)} hint="Use at least 10 characters." autoComplete="new-password" required />
        <PasswordField label="Confirm new password" value={confirmPassword} onChange={(e) => setConfirmPassword(e.target.value)} autoComplete="new-password" required />
        <Button type="submit" variant="primary" disabled={busy || !token}>{busy ? "Updating…" : "Reset Password"}</Button>
      </form>
      <p className="auth-back-link"><Link to="/forgot-password">Request a new reset link</Link></p>
    </AuthShell>
  );
}
