
import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";

import { useAuth } from "../context/authContext";
import VideoMeeting from "../components/VideoMeeting";

import {
    createMeeting,
    getMeetings,
    consentToMeeting,
    getMeetingJoinDetails,
} from "../video-consultation/meetingApi";

import "./VideoConsultationWorkspace.css";

function formatCountdown(totalSeconds) {
    const days = Math.floor(totalSeconds / 86400);
    const hours = Math.floor((totalSeconds % 86400) / 3600);
    const minutes = Math.floor((totalSeconds % 3600) / 60);
    const seconds = totalSeconds % 60;

    const time = [
        String(hours).padStart(2, "0"),
        String(minutes).padStart(2, "0"),
        String(seconds).padStart(2, "0"),
    ].join(":");

    return days > 0 ? `${days}d ${time}` : time;
}

function VideoConsultationWorkspace() {
    const { user, loading: authLoading } = useAuth();
    const navigate = useNavigate();

    const [meetings, setMeetings] = useState([]);
    const [loading, setLoading] = useState(true);
    const [submitting, setSubmitting] = useState(false);
    const [error, setError] = useState("");
    const [success, setSuccess] = useState("");
    const [activeMeeting, setActiveMeeting] = useState(null);
    const [busyId, setBusyId] = useState(null);

    const [caseId, setCaseId] = useState("");
    const [scheduledAt, setScheduledAt] = useState("");
    const [duration, setDuration] = useState("30");

    const [currentTime, setCurrentTime] = useState(Date.now());

    useEffect(() => {
        const timer = setInterval(() => {
            setCurrentTime(Date.now());
        }, 1000);

        return () => clearInterval(timer);
    }, []);

    const isStaff = user?.role === "department_staff";
    const isStudent = user?.role === "student";

    const loadMeetings = useCallback(async () => {
        setLoading(true);
        setError("");

        try {
            const result = await getMeetings();
            setMeetings(Array.isArray(result) ? result : []);
        } catch (err) {
            setError(err.message || "Unable to load meetings.");
        } finally {
            setLoading(false);
        }
    }, []);

    useEffect(() => {
        if (!authLoading && user) {
            loadMeetings();
        }
    }, [authLoading, user, loadMeetings]);

    async function handleSchedule(event) {
        event.preventDefault();

        if (submitting) return;

        setSubmitting(true);
        setError("");
        setSuccess("");

        try {
            const created = await createMeeting({
                case_id: Number(caseId),
                scheduled_at: new Date(scheduledAt).toISOString(),
                duration_minutes: Number(duration),
            });

            setCaseId("");
            setScheduledAt("");
            setSuccess(
                `Consultation invitation #${created.id} sent successfully.`
            );

            await loadMeetings();
        } catch (err) {
            setError(err.message || "Unable to schedule meeting.");
        } finally {
            setSubmitting(false);
        }
    }

    async function handleConsent(meetingId) {
        setBusyId(meetingId);
        setError("");
        setSuccess("");

        try {
            await consentToMeeting(meetingId);
            setSuccess("Your consent has been recorded successfully.");
            await loadMeetings();
        } catch (err) {
            setError(err.message || "Unable to record consent.");
        } finally {
            setBusyId(null);
        }
    }

    async function handleJoin(meetingId) {
        setBusyId(meetingId);
        setError("");

        try {
            const details = await getMeetingJoinDetails(meetingId);
            setActiveMeeting(details);
        } catch (err) {
            setError(err.message || "Unable to join meeting.");
        } finally {
            setBusyId(null);
        }

    }

    const minimumDateTime = new Date(
        Date.now() - new Date().getTimezoneOffset() * 60000
    )
        .toISOString()
        .slice(0, 16);

    if (authLoading) {
        return (
            <div className="vc-loading-screen">
                <div className="vc-loader" />
                <p>Preparing your support workspace...</p>
            </div>
        );
    }

    if (!user || (!isStaff && !isStudent)) {
        return (
            <div className="vc-loading-screen">
                <h2>Access restricted</h2>
                <p>You are not authorized to access video consultations.</p>
            </div>
        );
    }

    if (activeMeeting) {
        return (
            <VideoMeeting
                roomName={activeMeeting.room_name}
                displayName={activeMeeting.display_name || user.name}
                scheduledAt={activeMeeting.scheduled_at}
                durationMinutes={activeMeeting.duration_minutes}
                onClose={() => setActiveMeeting(null)}
            />
        );
    }

    const consentedCount = meetings.filter(
        (meeting) => meeting.student_consented
    ).length;

    const pendingCount = meetings.length - consentedCount;

    return (
        <main className="vc-workspace">
            <header className="vc-topbar">
                <button className="vc-brand" onClick={() => navigate(-1)}>
                    <span className="vc-brand-mark">M</span>
                    <span>MindBridge</span>
                </button>

                <button className="vc-back" onClick={() => navigate(-1)}>
                    ← Back to dashboard
                </button>
            </header>

            <section className="vc-hero">
                <div className="vc-hero-content">
                    <span className="vc-eyebrow">MINDBRIDGE · STUDENT SUPPORT</span>

                    <h1>
                        {isStaff
                            ? "Support students, wherever they are."
                            : "Your support space, wherever you are."}
                    </h1>

                    <p>
                        {isStaff
                            ? "Arrange private video consultations and connect with students who need support."
                            : "Connect with your support team through scheduled video consultations."}
                    </p>
                </div>

                <div className="vc-hero-art">
                    <div className="vc-orbit vc-orbit-one" />
                    <div className="vc-orbit vc-orbit-two" />
                    <div className="vc-hero-symbol">✦</div>
                    <span className="vc-art-label">A space to connect</span>
                </div>
            </section>

            {error && (
                <div className="vc-alert vc-error" role="alert">
                    <span>!</span>
                    {error}
                </div>
            )}

            {success && (
                <div className="vc-alert vc-success" role="status">
                    <span>✓</span>
                    {success}
                </div>
            )}

            <section className="vc-stats">
                <article className="vc-stat-card">
                    <span className="vc-stat-icon">▤</span>
                    <div>
                        <p>Total consultations</p>
                        <strong>{meetings.length}</strong>
                    </div>
                </article>

                <article className="vc-stat-card">
                    <span className="vc-stat-icon vc-stat-green">✓</span>
                    <div>
                        <p>Consent received</p>
                        <strong>{consentedCount}</strong>
                    </div>
                </article>

                <article className="vc-stat-card">
                    <span className="vc-stat-icon vc-stat-orange">◷</span>
                    <div>
                        <p>Awaiting consent</p>
                        <strong>{pendingCount}</strong>
                    </div>
                </article>
            </section>

            {isStaff && (
                <section className="vc-panel vc-schedule-panel">
                    <div className="vc-section-heading">
                        <div>
                            <span className="vc-section-label">NEW CONSULTATION</span>
                            <h2>Schedule a video session</h2>
                            <p>
                                Create a meeting invitation for a student linked to an
                                assigned case.
                            </p>
                        </div>

                        <div className="vc-heading-symbol">＋</div>
                    </div>

                    <form className="vc-form" onSubmit={handleSchedule}>
                        <label>
                            <span>Case ID</span>
                            <input
                                type="number"
                                min="1"
                                required
                                value={caseId}
                                onChange={(e) => setCaseId(e.target.value)}
                                placeholder="e.g. 25"
                            />
                            <small>Enter the assigned case ID.</small>
                        </label>

                        <label>
                            <span>Consultation date and time</span>
                            <input
                                type="datetime-local"
                                min={minimumDateTime}
                                required
                                value={scheduledAt}
                                onChange={(e) => setScheduledAt(e.target.value)}
                            />
                            <small>Select a future date and time.</small>
                        </label>

                        <label>
                            <span>Session duration</span>
                            <select
                                value={duration}
                                onChange={(e) => setDuration(e.target.value)}
                            >
                                <option value="30">30 minutes</option>
                                <option value="45">45 minutes</option>
                                <option value="60">60 minutes</option>
                                <option value="90">90 minutes</option>
                                <option value="120">120 minutes</option>
                            </select>
                            <small>Choose the expected session length.</small>
                        </label>

                        <div className="vc-form-action">
                            <button
                                type="submit"
                                className="vc-primary"
                                disabled={submitting}
                            >
                                {submitting ? "Sending invitation..." : "Send invitation →"}
                            </button>
                        </div>
                    </form>
                </section>
            )}

            <section className="vc-panel vc-meetings-panel">
                <div className="vc-list-heading">
                    <div>
                        <span className="vc-section-label">YOUR SESSIONS</span>
                        <h2>
                            {isStudent ? "Consultation invitations" : "Scheduled consultations"}
                        </h2>
                        <p>
                            {isStudent
                                ? "Review your invitations and provide consent before joining."
                                : "Track student consent and join approved consultations."}
                        </p>
                    </div>

                    <button
                        className="vc-refresh"
                        onClick={loadMeetings}
                        disabled={loading}
                    >
                        ↻ {loading ? "Loading..." : "Refresh"}
                    </button>
                </div>

                {loading ? (
                    <div className="vc-empty-state">
                        <div className="vc-loader" />
                        <p>Loading your consultations...</p>
                    </div>
                ) : meetings.length === 0 ? (
                    <div className="vc-empty-state">
                        <div className="vc-empty-icon">▤</div>
                        <h3>No consultations yet</h3>
                        <p>
                            {isStaff
                                ? "Schedule a consultation to send an invitation to a student."
                                : "Your consultation invitations will appear here."}
                        </p>
                    </div>
                ) : (
                    <div className="vc-meeting-list">
                        {meetings.map((meeting) => {
                            const consented = meeting.student_consented;

                            const startTime = new Date(meeting.scheduled_at).getTime();
                            const endTime =
                                startTime + Number(meeting.duration_minutes) * 60 * 1000;

                            const isUpcoming = currentTime < startTime;
                            const isExpired = currentTime >= endTime;

                            const countdownSeconds = isUpcoming
                                ? Math.ceil((startTime - currentTime) / 1000)
                                : Math.ceil((endTime - currentTime) / 1000);

                            const canJoin =
                                consented &&
                                !isUpcoming &&
                                !isExpired &&
                                meeting.status === "scheduled";

                            return (
                                <article className="vc-meeting-card" key={meeting.id}>
                                    <div className="vc-meeting-main">
                                        <div className="vc-meeting-icon">▣</div>

                                        <div className="vc-meeting-details">
                                            <div className="vc-meeting-title-row">
                                                <h3>Consultation #{meeting.id}</h3>

                                                <span
                                                    className={`vc-status ${consented ? "vc-status-approved" : "vc-status-pending"
                                                        }`}
                                                >
                                                    <span />
                                                    {consented ? "Consent received" : "Awaiting consent"}
                                                </span>
                                            </div>

                                            <p className="vc-case-reference">
                                                Case reference · #{meeting.case_id}
                                            </p>

                                            <div className="vc-meeting-meta">
                                                <span>
                                                    <b>◷</b>
                                                    {new Date(meeting.scheduled_at).toLocaleString()}
                                                </span>

                                                <span>
                                                    <b>◴</b>
                                                    {meeting.duration_minutes} minutes
                                                </span>
                                            </div>

                                            <div className="vc-countdown">
                                                <span>
                                                    {isUpcoming
                                                        ? "Starts in"
                                                        : isExpired
                                                            ? "Meeting time ended"
                                                            : "Time remaining"}
                                                </span>

                                                {!isExpired && (
                                                    <strong>{formatCountdown(countdownSeconds)}</strong>
                                                )}
                                            </div>
                                        </div>
                                    </div>

                                    <div className="vc-actions">
                                        {isStudent && !consented && (
                                            <button
                                                className="vc-primary"
                                                disabled={busyId === meeting.id}
                                                onClick={() => handleConsent(meeting.id)}
                                            >
                                                {busyId === meeting.id
                                                    ? "Please wait..."
                                                    : "I consent"}
                                            </button>
                                        )}

                                        {consented && (
                                            <button
                                                className="vc-primary vc-join-button"
                                                disabled={busyId === meeting.id || !canJoin}
                                                onClick={() => handleJoin(meeting.id)}
                                            >
                                                {busyId === meeting.id
                                                    ? "Connecting..."
                                                    : isUpcoming
                                                        ? "Not started yet"
                                                        : isExpired
                                                            ? "Meeting ended"
                                                            : "Join session →"}
                                            </button>
                                        )}

                                        {isStaff && !consented && (
                                            <span className="vc-waiting-text">
                                                Waiting for student
                                            </span>
                                        )}
                                    </div>
                                </article>
                            );
                        })}
                    </div>
                )}
            </section>

            <footer className="vc-privacy-note">
                <span>◇</span>
                <p>
                    Your privacy matters. Meeting access is restricted to authorized
                    participants. Do not share meeting links with others.
                </p>
            </footer>
        </main>
    );
}

export default VideoConsultationWorkspace;
