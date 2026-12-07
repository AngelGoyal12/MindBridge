import { useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, ShieldCheck } from "lucide-react";
import { requestPasswordReset } from "../services/authService";

export default function ForgotPassword() {
  const [email, setEmail] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [submitted, setSubmitted] = useState(false);

  async function handleSubmit(event) {
    event.preventDefault();
    setError("");
    setLoading(true);
    try {
      await requestPasswordReset(email.trim());
      setSubmitted(true);
    } catch (requestError) {
      setError(
        requestError.message || "Unable to submit the password reset request.",
      );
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
        <h1 style={{ marginTop: "20px" }}>Forgot your password?</h1>
        <p>
          Enter your account email. If it is registered, we will send a secure
          password reset link.
        </p>

        {submitted ? (
          <p
            role="status"
            style={{
              marginTop: "24px",
              padding: "14px",
              borderRadius: "8px",
              backgroundColor: "#ecfdf5",
              color: "#065f46",
            }}
          >
            If an account exists for that email, a password reset link will be
            sent shortly.
          </p>
        ) : (
          <form onSubmit={handleSubmit}>
            <div className="field-group" style={{ marginTop: "24px" }}>
              <label htmlFor="forgot-password-email">Email address</label>
              <input
                id="forgot-password-email"
                type="email"
                autoComplete="email"
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                maxLength={255}
                required
              />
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
              style={{
                marginTop: "24px",
                width: "100%",
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                gap: "8px",
              }}
            >
              {loading ? "Sending request..." : "Send reset link"}
              {!loading && <ArrowRight size={17} aria-hidden="true" />}
            </button>
          </form>
        )}

        <p style={{ marginTop: "20px", fontSize: "14px" }}>
          <Link to="/login">Back to sign in</Link>
        </p>
      </section>
    </main>
  );
}
