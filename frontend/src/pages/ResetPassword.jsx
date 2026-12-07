import { useEffect, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { Eye, EyeOff, ShieldCheck } from "lucide-react";
import {
  confirmPasswordReset,
  validatePasswordResetToken,
} from "../services/authService";

function passwordMeetsRequirements(password) {
  return (
    password.length >= 12 &&
    /[A-Z]/.test(password) &&
    /[a-z]/.test(password) &&
    /[0-9]/.test(password) &&
    /[^A-Za-z0-9]/.test(password)
  );
}

export default function ResetPassword() {
  const location = useLocation();
  const navigate = useNavigate();
  const [token] = useState(
    () => new URLSearchParams(location.hash.slice(1)).get("token") || "",
  );
  const [validating, setValidating] = useState(Boolean(token));
  const [validToken, setValidToken] = useState(false);
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [completed, setCompleted] = useState(false);

  useEffect(() => {
    let active = true;
    navigate(location.pathname, { replace: true });

    if (!token) {
      return () => {
        active = false;
      };
    }

    validatePasswordResetToken(token)
      .then(() => {
        if (active) setValidToken(true);
      })
      .catch(() => {
        if (active) {
          setError("This password reset link is invalid or expired.");
        }
      })
      .finally(() => {
        if (active) setValidating(false);
      });

    return () => {
      active = false;
    };
  }, [location.pathname, navigate, token]);

  async function handleSubmit(event) {
    event.preventDefault();
    setError("");
    if (!passwordMeetsRequirements(password)) {
      setError(
        "Use at least 12 characters with uppercase and lowercase letters, a number, and a special character.",
      );
      return;
    }
    if (password !== confirmPassword) {
      setError("Passwords do not match.");
      return;
    }

    setLoading(true);
    try {
      await confirmPasswordReset(token, password, confirmPassword);
      setCompleted(true);
    } catch (resetError) {
      setError(resetError.message || "Unable to reset your password.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="page-container" style={{ padding: "64px 0" }}>
      <section
        style={{
          maxWidth: "460px",
          margin: "0 auto",
          padding: "32px",
          background: "#fff",
          border: "1px solid #e5e7eb",
          borderRadius: "16px",
        }}
      >
        <div style={{ display: "flex", gap: "10px", alignItems: "center" }}>
          <ShieldCheck size={24} aria-hidden="true" />
          <span className="section-overline">ACCOUNT RECOVERY</span>
        </div>
        <h1 style={{ marginTop: "20px" }}>Set a new password</h1>

        {validating ? (
          <p role="status" style={{ marginTop: "20px" }}>
            Checking your reset link...
          </p>
        ) : completed ? (
          <>
            <p role="status" style={{ marginTop: "20px" }}>
              Your password has been reset. You can now sign in with your new
              password.
            </p>
            <p style={{ marginTop: "20px" }}>
              <Link to="/login">Back to sign in</Link>
            </p>
          </>
        ) : validToken ? (
          <form onSubmit={handleSubmit}>
            <p>Choose a strong password that you have not used before.</p>
            <div className="field-group" style={{ marginTop: "20px" }}>
              <label htmlFor="reset-password">New password</label>
              <div className="auth-password-input">
                <input
                  id="reset-password"
                  type={showPassword ? "text" : "password"}
                  autoComplete="new-password"
                  minLength={12}
                  maxLength={128}
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                  required
                />
                <button
                  type="button"
                  className="auth-password-toggle"
                  aria-label={showPassword ? "Hide password" : "Show password"}
                  aria-pressed={showPassword}
                  onClick={() => setShowPassword((shown) => !shown)}
                >
                  {showPassword ? <Eye size={17} /> : <EyeOff size={17} />}
                </button>
              </div>
              <p className="field-meta" style={{ marginTop: "6px" }}>
                At least 12 characters, including uppercase, lowercase,
                number, and special character.
              </p>
            </div>
            <div className="field-group" style={{ marginTop: "16px" }}>
              <label htmlFor="reset-confirm-password">Confirm password</label>
              <div className="auth-password-input">
                <input
                  id="reset-confirm-password"
                  type={showConfirmPassword ? "text" : "password"}
                  autoComplete="new-password"
                  maxLength={128}
                  value={confirmPassword}
                  onChange={(event) => setConfirmPassword(event.target.value)}
                  required
                />
                <button
                  type="button"
                  className="auth-password-toggle"
                  aria-label={
                    showConfirmPassword ? "Hide password" : "Show password"
                  }
                  aria-pressed={showConfirmPassword}
                  onClick={() =>
                    setShowConfirmPassword((shown) => !shown)
                  }
                >
                  {showConfirmPassword ? (
                    <Eye size={17} />
                  ) : (
                    <EyeOff size={17} />
                  )}
                </button>
              </div>
            </div>
            {error && (
              <p role="alert" className="field-error" style={{ marginTop: 16 }}>
                {error}
              </p>
            )}
            <button
              type="submit"
              className="button-primary"
              disabled={loading}
              style={{ marginTop: "24px", width: "100%" }}
            >
              {loading ? "Updating password..." : "Reset password"}
            </button>
          </form>
        ) : (
          <>
            <p
              role="alert"
              className="field-error"
              style={{ marginTop: "20px" }}
            >
              {error || "This password reset link is invalid or expired."}
            </p>
            <p style={{ marginTop: "20px" }}>
              <Link to="/forgot-password">Request a new reset link</Link>
            </p>
          </>
        )}

        {!completed && (
          <p style={{ marginTop: "20px", fontSize: "14px" }}>
            <Link to="/login">Back to sign in</Link>
          </p>
        )}
      </section>
    </main>
  );
}
