// import Login from "./pages/Login.jsx";
// import Register from "./pages/Register";
import { lazy, useEffect, useRef, useState } from 'react';
import {
  BrowserRouter,
  NavLink,
  Navigate,
  Route,
  Routes,
  useNavigate,
  useLocation,
} from 'react-router-dom';
import {
  ArrowUpRight,
  Bell,
  ChevronDown,
  HeartHandshake,
  Menu,
  ShieldCheck,
  UserRound,
} from 'lucide-react';

import './App.css';
// import SubmitCase from './pages/SubmitCase.jsx';
// import MyCases from './pages/MyCases.jsx';
// import CaseDetails from './pages/CaseDetails.jsx';
// import Notifications from './pages/Notifications.jsx';
// import PrivacyPreferences from './pages/PrivacyPreferences.jsx';
import { AuthProvider } from './context/AuthContext.jsx';
import { useAuth } from './context/authContext.js';
import { NotificationProvider } from './context/NotificationContext.jsx';
import { useNotifications } from './context/notificationContext.js';
// import RoleDashboard from './pages/RoleDashboard.jsx';
import PlaceholderPage from './components/PlaceholderPage.jsx';
// import Profile from './pages/Profile.jsx';
// import VerifyEmail from './pages/VerifyEmail.jsx';
// import DepartmentPortal from './pages/DepartmentPortal.jsx';
// import CoordinatorInvitation from './pages/CoordinatorInvitation.jsx';
import { caseStatusLabel, normalizeCaseStatus, roleLabel } from './services/casePresentation.js';
import Chatbot from "./components/Chatbot";

const Login = lazy(() => import("./pages/Login.jsx"));
const Register = lazy(() => import("./pages/Register.jsx"));
const ForgotPassword = lazy(() => import("./pages/ForgotPassword.jsx"));
const ResetPassword = lazy(() => import("./pages/ResetPassword.jsx"));
const SubmitCase = lazy(() => import("./pages/SubmitCase.jsx"));
const MyCases = lazy(() => import("./pages/MyCases.jsx"));
const CaseDetails = lazy(() => import("./pages/CaseDetails.jsx"));
const Notifications = lazy(() => import("./pages/Notifications.jsx"));
const PrivacyPreferences = lazy(() => import("./pages/PrivacyPreferences.jsx"));
const RoleDashboard = lazy(() => import("./pages/RoleDashboard.jsx"));
const Profile = lazy(() => import("./pages/Profile.jsx"));
const VerifyEmail = lazy(() => import("./pages/VerifyEmail.jsx"));
const DepartmentPortal = lazy(() => import("./pages/DepartmentPortal.jsx"));
const CoordinatorInvitation = lazy(() => import("./pages/CoordinatorInvitation.jsx"));

const VideoConsultationWorkspace = lazy(
  () => import("./pages/VideoConsultationWorkspace.jsx")
);

const DASHBOARD_PATHS = {
  student: '/dashboard/student',
  coordinator: '/dashboard/coordinator',
  admin: '/dashboard/admin',
  department_staff: '/dashboard/department',
};

function ProtectedRoute({ children, roles }) {
  const { user, loading, authError, restoreSession } = useAuth();
  const location = useLocation();

  if (loading) {
    return (
      <main className="page-container">
        <p role="status">Checking your session...</p>
      </main>
    );
  }

  if (authError) {
    return (
      <main className="page-container">
        <p role="alert">{authError}</p>
        <button type="button" className="secondary-button" onClick={restoreSession}>
          Retry session check
        </button>
      </main>
    );
  }

  if (!user) {
    return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  }

  if (roles && !roles.includes(user.role)) {
    return <Navigate to={DASHBOARD_PATHS[user.role] || '/'} replace />;
  }

  return children;
}

function Navbar() {
  const navigate = useNavigate();
  const location = useLocation();
  const { user, signOut } = useAuth();
  const { unreadCount } = useNotifications();
  const [isLoggingOut, setIsLoggingOut] = useState(false);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [logoutError, setLogoutError] = useState('');
  const [profileMenuOpen, setProfileMenuOpen] = useState(false);
  const profileMenuRef = useRef(null);
  const profileButtonRef = useRef(null);

  useEffect(() => {
    const handleEscape = (event) => {
      if (event.key === 'Escape') {
        setMobileMenuOpen(false);
      }
    };

    window.addEventListener('keydown', handleEscape);

    return () => {
      window.removeEventListener('keydown', handleEscape);
    };
  }, []);

  useEffect(() => {
    if (!profileMenuOpen) return undefined;

    function closeFromOutside(event) {
      if (!profileMenuRef.current?.contains(event.target)) {
        setProfileMenuOpen(false);
      }
    }
    function closeOnEscape(event) {
      if (event.key === 'Escape') {
        setProfileMenuOpen(false);
        profileButtonRef.current?.focus();
      }
    }
    document.addEventListener('pointerdown', closeFromOutside);
    document.addEventListener('keydown', closeOnEscape);
    return () => {
      document.removeEventListener('pointerdown', closeFromOutside);
      document.removeEventListener('keydown', closeOnEscape);
    };
  }, [profileMenuOpen]);

  const handleLogout = async () => {
    if (isLoggingOut) return;

    setIsLoggingOut(true);
    setLogoutError('');
    try {
      await signOut();
      setProfileMenuOpen(false);
      navigate('/login', { replace: true });
    } catch {
      setLogoutError('Logout failed. Please try again.');
    } finally {
      setIsLoggingOut(false);
    }
  };

  const handleHomeClick = (event) => {
    if (location.pathname === '/') {
      event.preventDefault();

      if (location.hash) {
        navigate('/', { replace: true });
      }

      window.scrollTo({
        top: 0,
        behavior: 'smooth',
      });
    }
  };

  return (
    <header className="site-header">
      <nav className="navbar page-container" aria-label="Main navigation">
        <NavLink to="/" className="brand" aria-label="MindBridge home">
          <span className="brand-monogram" aria-hidden="true">
            <span className="monogram-m">m</span>
            <span className="monogram-b">b</span>
          </span>
          <span className="brand-lockup">
            <span className="brand-name">
              mindbridge<span>.</span>
            </span>
            <span className="brand-descriptor">
              STUDENT SUPPORT, REIMAGINED
            </span>
          </span>
        </NavLink>


        <div
          className={`nav-links ${mobileMenuOpen ? 'nav-links-open' : ''}`}
          id="main-navigation-links"
        >
          <NavLink
            to="/"
            end
            className="nav-link"
            onClick={(event) => {
              handleHomeClick(event);
              setMobileMenuOpen(false);
            }}
          >
            <span className="nav-index">01</span> Home
          </NavLink>

          <a
            href="/#how-it-works"
            className="nav-link"
            onClick={() => setMobileMenuOpen(false)}
          >
            <span className="nav-index">02</span> The process
          </a>

          <a
            href="/#privacy"
            className="nav-link"
            onClick={() => setMobileMenuOpen(false)}
          >
            <span className="nav-index">03</span> Your privacy
          </a>
        </div>


        <div className="nav-actions">
          {user && (
            <div className="nav-profile-menu" ref={profileMenuRef}>
              <button
                ref={profileButtonRef}
                type="button"
                className="nav-action nav-profile-trigger"
                aria-haspopup="menu"
                aria-expanded={profileMenuOpen}
                onClick={() => setProfileMenuOpen((open) => !open)}
              >
                <UserRound size={18} aria-hidden="true" />
                <span className="nav-profile-name">{user.name}</span>
                <ChevronDown size={15} aria-hidden="true" />
              </button>
              {profileMenuOpen && (
                <div className="nav-profile-dropdown" aria-label="Account menu">
                  <div className="nav-profile-role">{roleLabel(user.role)}</div>
                  <NavLink
                    to="/profile"
                    onClick={() => setProfileMenuOpen(false)}
                  >
                    Profile / My Account
                  </NavLink>
                  <NavLink
                    to="/profile#edit-profile"
                    onClick={() => setProfileMenuOpen(false)}
                  >
                    Edit Profile
                  </NavLink>
                  <button
                    type="button"
                    onClick={handleLogout}
                    disabled={isLoggingOut}
                  >
                    {isLoggingOut ? 'Logging out...' : 'Log out'}
                  </button>
                </div>
              )}
            </div>
          )}

          {user && (
            <NavLink
              to="/notifications"
              className="nav-notifications"
              aria-label={
                unreadCount > 0
                  ? `Notifications, ${unreadCount} unread`
                  : 'Notifications'
              }
              title="Notifications"
            >
              <Bell size={19} />
              <span>Notifications</span>
              {unreadCount > 0 && (
                <span className="nav-notification-count" aria-hidden="true">
                  {unreadCount > 99 ? '99+' : unreadCount}
                </span>
              )}
            </NavLink>
          )}

          <NavLink to="/dashboard" className="nav-action">
            <span className="portal-dot" />
            <span>{user ? 'Open workspace' : 'Open your space'}</span>
            <ArrowUpRight size={16} />
          </NavLink>
          {!user && (
            <NavLink to="/register" className="nav-action">
              <span>Create account</span>
              <ArrowUpRight size={16} />
            </NavLink>
          )}

        </div>

        {logoutError && (
          <p className="nav-logout-error" role="alert">
            {logoutError}
          </p>
        )}

        <button
          className="mobile-menu"
          type="button"
          aria-label={mobileMenuOpen ? "Close navigation" : "Open navigation"}
          aria-expanded={mobileMenuOpen}
          aria-controls="main-navigation-links"
          onClick={() => setMobileMenuOpen((open) => !open)}
        >
          <Menu size={22} />
        </button>
      </nav>
    </header>
  );
}

function Reveal({ children, className = '' }) {
  useEffect(() => {
    const elements = document.querySelectorAll('.reveal');

    if (!('IntersectionObserver' in window)) {
      elements.forEach((element) =>
        element.classList.add('is-visible')
      );
      return;
    }

    const observer = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            entry.target.classList.add('is-visible');
            observer.unobserve(entry.target);
          }
        });
      },
      { threshold: 0.12 }
    );

    elements.forEach((element) => observer.observe(element));

    return () => observer.disconnect();
  }, []);

  return <div className={`reveal ${className}`}>{children}</div>;
}


function SiteFooter() {
  return (
    <footer className="site-footer">
      <div className="footer-main page-container">
        <div className="footer-message">
          <span className="footer-eyebrow">
            <span className="footer-spark">✳</span>
            A note to take with you
          </span>

          <h2>
            Asking for support
            <br />
            is a form of <em>strength.</em>
          </h2>

          <p>
            You don't need the perfect words.
            You just need a place to begin.
          </p>
        </div>

        <div className="footer-side">
          <div className="footer-brand-lockup">
            <span className="footer-monogram">mb</span>
            <span className="footer-brand-name">mindbridge.</span>
          </div>

          <p className="footer-side-copy">
            A more thoughtful way to connect student concerns with
            the people who can help.
          </p>

          <NavLink to="/dashboard" className="footer-link">
            Explore the student portal <ArrowUpRight size={16} />
          </NavLink>

          <div className="footer-page-links">
            <NavLink to="/department-portal">Staff Portal</NavLink>
            <NavLink to="/help">Help &amp; Support</NavLink>
            <NavLink to="/about">About</NavLink>
            <NavLink to="/departments">Departments</NavLink>
            <NavLink to="/accessibility">Accessibility</NavLink>
          </div>
        </div>
      </div>

      <div className="footer-bottom page-container">
        <span>
          MINDBRIDGE <span className="footer-separator">/</span>{' '}
          STUDENT SUPPORT CONCEPT
        </span>
        <a href="/#privacy">
          Privacy is part of the design <span>↗</span>
        </a>
        <span>Built with care, one step at a time.</span>
      </div>
    </footer>
  );
}


if ("scrollRestoration" in window.history) {
  window.history.scrollRestoration = "manual";
}


function ScrollToTop() {
  const { pathname, hash } = useLocation();

  useEffect(() => {
    const scrollPage = () => {
      if (hash) {
        const target = document.querySelector(hash);

        if (target) {
          target.scrollIntoView({ behavior: "instant" });
          return;
        }
      }

      window.scrollTo(0, 0);
      document.documentElement.scrollTop = 0;
      document.body.scrollTop = 0;
    };

    scrollPage();

    requestAnimationFrame(scrollPage);
  }, [pathname, hash]);

  return null;
}


function Home() {
  return (
    <>
      <main>
        <section className="hero page-container">
          <div className="hero-copy">
            <div className="eyebrow">
              <span className="eyebrow-dot" />
              A little more support, when you need it
            </div>

            <h1>
              You don't have to
              <br />
              figure it all out <em>alone.</em>
            </h1>

            <p className="hero-description">
              College life can bring challenges that are difficult to
              talk about. MindBridge gives you a private, structured
              way to reach the right support and follow what happens next.
            </p>

            <div className="hero-actions">
              <NavLink to="/dashboard" className="button-primary">
                Explore student portal
                <ArrowUpRight size={18} />
              </NavLink>

              <NavLink to="/register" className="text-link">
                Create student account <ArrowUpRight size={16} />
              </NavLink>

              <a href="#how-it-works" className="text-link">
                How it works <span>↓</span>
              </a>
            </div>

            <div className="hero-note">
              <ShieldCheck size={18} />
              <span>
                Your concern deserves thoughtful human review.
              </span>
            </div>
          </div>

          <div
            className="hero-art"
            aria-label="Illustration of a supportive connection"
          >
            <div className="art-orbit orbit-one" />
            <div className="art-orbit orbit-two" />

            <NavLink
              to="/submit"
              className="art-note note-top"
              aria-label="Space to speak — share a concern"
            >
              <span className="note-icon">✳</span>
              <span>Space to speak</span>
            </NavLink>

            <div className="art-center">
              <div className="art-sun" />
              <div className="art-line line-one" />
              <div className="art-line line-two" />
              <div className="art-leaf leaf-one" />
              <div className="art-leaf leaf-two" />
              <div className="art-stem" />
              <span className="art-center-label">a place to begin</span>
            </div>

            <a
              href="#how-it-works"
              className="art-note note-bottom"
              aria-label="One step at a time — learn how MindBridge works"
            >
              <span className="note-check">✓</span>
              <span>One step at a time</span>
            </a>

            <span className="art-spark spark-one">✳</span>
            <span className="art-spark spark-two">·</span>
          </div>
        </section>

        <section className="trust-strip" id="trust-strip">
          <div className="page-container trust-inner">
            <div className="trust-intro">Built around what matters</div>
            <div className="trust-item">
              <ShieldCheck size={19} />
              <span>Clear privacy choices</span>
            </div>
            <div className="trust-item">
              <HeartHandshake size={19} />
              <span>Human-led support</span>
            </div>
            <div className="trust-item">
              <span className="trust-star">✳</span>
              <span>Updates you can follow</span>
            </div>
          </div>
        </section>

        <section
          className="how-section page-container"
          id="how-it-works"
        >
          <Reveal>
            <div className="section-heading">
              <div>
                <div className="eyebrow">A clearer way forward</div>
                <h2>Start where you are.</h2>
              </div>
              <p>
                You don't need to have everything figured out before
                asking for support.
              </p>
            </div>
          </Reveal>

          <div className="steps-grid">
            <Reveal className="step-card">
              <span className="step-number">01 / SHARE</span>
              <div className="step-illustration step-one-art">↗</div>
              <h3>Tell us what's happening</h3>
              <p>
                Share the details you're comfortable providing and
                choose how your identity should be handled.
              </p>
            </Reveal>

            <Reveal className="step-card">
              <span className="step-number">02 / REVIEW</span>
              <div className="step-illustration step-two-art">◎</div>
              <h3>Reach the right people</h3>
              <p>
                An authorized coordinator reviews your concern and
                determines the appropriate next steps.
              </p>
            </Reveal>

            <Reveal className="step-card">
              <span className="step-number">03 / FOLLOW</span>
              <div className="step-illustration step-three-art">↗</div>
              <h3>Follow your case</h3>
              <p>
                Check permitted updates and understand where your
                concern stands without starting from scratch.
              </p>
            </Reveal>
          </div>
        </section>

        <section
          className="home-privacy-section page-container"
          id="privacy"
        >
          <Reveal>
            <div className="section-heading">
              <div>
                <div className="eyebrow">
                  Your privacy, your choices
                </div>
                <h2>Support should feel safe.</h2>
              </div>
              <p>
                You decide what identifying information you provide.
                Access to sensitive case details should be limited to
                authorized people who need that information to help.
              </p>
            </div>
          </Reveal>

          <div className="steps-grid">
            <Reveal className="step-card">
              <span className="step-number">01 / CHOICE</span>
              <h3>Your identity preference</h3>
              <p>
                Choose an available identity-sharing preference when
                submitting a concern.
              </p>
            </Reveal>

            <Reveal className="step-card">
              <span className="step-number">02 / ACCESS</span>
              <h3>Need-to-know access</h3>
              <p>
                Sensitive information should only be available to
                authorized staff according to their permissions.
              </p>
            </Reveal>

            <Reveal className="step-card">
              <span className="step-number">03 / CONTROL</span>
              <h3>Human-led support</h3>
              <p>
                Authorized people review concerns and coordinate
                support. This prototype does not guarantee complete
                confidentiality or secure backend access.
              </p>
            </Reveal>
          </div>
        </section>

        <section className="closing-section page-container">
          <Reveal className="closing-panel">
            <div>
              <span className="closing-kicker">
                Whenever you're ready
              </span>
              <h2>A small first step is still a first step.</h2>
              <p>
                Start a concern or explore how the student portal works.
                You can take things one step at a time.
              </p>
            </div>

            <NavLink to="/dashboard" className="button-light">
              Enter MindBridge <ArrowUpRight size={18} />
            </NavLink>
          </Reveal>
        </section>
      </main>
    </>
  );
}

function DashboardPlaceholder() {
  const { cases, loading, error, refresh } = useNotifications();

  const categoryLabels = {
    ragging_bullying: 'Ragging & bullying',
    emotional_support: 'Emotional support',
    academic_support: 'Academic support',
    academic: 'Academic',
    hostel_issue: 'Hostel & accommodation',
    financial_assistance: 'Financial assistance',
    other: 'Other support',
  };

  const displayCases = cases
    .map((item) => {
      const status = normalizeCaseStatus(item.status);
      const dateValue =
        item.created_at ?? item.createdAt ?? item.date;

      return {
        ...item,
        status,
        statusLabel: caseStatusLabel(item.status),
        categoryLabel:
          categoryLabels[item.category] ?? item.category,
        date: dateValue
          ? new Date(dateValue).toLocaleDateString('en-IN', {
            day: '2-digit',
            month: 'short',
            year: 'numeric',
          })
          : 'Date unavailable',
      };
    })
    .sort((a, b) => {
      const dateA = new Date(
        a.created_at ?? a.createdAt ?? a.date
      ).getTime();

      const dateB = new Date(
        b.created_at ?? b.createdAt ?? b.date
      ).getTime();

      return dateB - dateA;
    });

  const totalCases = displayCases.length;

  const inProgressCount = displayCases.filter(
    (item) => item.status === 'in_progress'
  ).length;

  const awaitingReviewCount = displayCases.filter(
    (item) =>
      [
        'open',
        'submitted',
        'in_review',
        'under_review',
        'awaiting_review',
      ].includes(item.status)
  ).length;
  const countLabel = loading || error ? '—' : null;

  return (
    <main className="dashboard page-container">
      {loading && (
        <p role="status">Loading your dashboard...</p>
      )}

      {error && (
        <p role="alert">
          Could not load dashboard cases: {error}
        </p>
      )}

      <section className="dashboard-welcome">
        <div className="dashboard-welcome-copy">
          <div className="eyebrow">
            <span className="eyebrow-dot" />
            YOUR STUDENT SPACE
          </div>

          <h1>
            A place to take
            <br />
            things <em>one step at a time.</em>
          </h1>

          <p>
            Whatever is on your mind, you can start here.
            Your concerns and their progress, all in one place.
          </p>
        </div>

        <div className="welcome-side-note">
          <span className="welcome-note-symbol">✳</span>
          <span>
            There's no perfect way
            <br />
            to ask for support.
          </span>
        </div>
      </section>

      <section className="dashboard-action-row">
        <div>
          <span className="section-overline">NEED A HAND?</span>
          <h2>Something on your mind?</h2>
          <p>Share what's happening when you're ready.</p>
        </div>

        <NavLink to="/submit" className="button-primary">
          Share a concern <ArrowUpRight size={18} />
        </NavLink>
      </section>


      <section className="dashboard-action-row">
        <div>
          <span className="section-overline">AI UNIVERSITY ASSISTANT</span>
          <h2>Have a question?</h2>
          <p>
            Ask MindBridge AI about hostel rules, university policies
            and student guidelines.
          </p>
        </div>

        <NavLink to="/chatbot" className="button-primary">
          Chat with AI <ArrowUpRight size={18} />
        </NavLink>
      </section>

      <section className="dashboard-action-row">
        <div>
          <span className="section-overline">VIDEO CONSULTATION</span>
          <h2>Connect with your support team.</h2>
          <p>
            View consultation invitations, give consent, and join video sessions.
          </p>
        </div>

        <NavLink to="/video-consultation" className="button-primary">
          Open consultations
          <ArrowUpRight size={18} />
        </NavLink>
      </section>

      <section className="dashboard-overview reveal is-visible">
        <div className="dashboard-section-heading">
          <div>
            <span className="section-overline">YOUR OVERVIEW</span>
            <h2>Where things stand.</h2>
          </div>
          <span className="overview-caption">
            A quick look at your cases
          </span>
        </div>

        <div className="overview-grid">
          <article className="overview-card">
            <span className="overview-label">Total cases</span>
            <div className="overview-value-row">
              <span className="overview-number">
                {countLabel ?? String(totalCases).padStart(2, '0')}
              </span>
              <span className="overview-symbol symbol-green">
                ↗
              </span>
            </div>
            <span className="overview-footnote">
              All your submitted concerns
            </span>
          </article>

          <article className="overview-card">
            <span className="overview-label">In progress</span>
            <div className="overview-value-row">
              <span className="overview-number">
                {countLabel ?? String(inProgressCount).padStart(2, '0')}
              </span>
              <span className="overview-symbol symbol-amber">
                ◷
              </span>
            </div>
            <span className="overview-footnote">
              Currently being addressed
            </span>
          </article>

          <article className="overview-card">
            <span className="overview-label">Awaiting review</span>
            <div className="overview-value-row">
              <span className="overview-number">
                {countLabel ?? String(awaitingReviewCount).padStart(2, '0')}
              </span>
              <span className="overview-symbol symbol-coral">
                ◎
              </span>
            </div>
            <span className="overview-footnote">
              Waiting for coordinator review
            </span>
          </article>
        </div>
      </section>

      <section className="dashboard-lower-grid">
        <div className="case-list-panel">
          <div className="dashboard-section-heading case-heading">
            <div>
              <span className="section-overline">YOUR ACTIVITY</span>
              <h2>Recent cases.</h2>
            </div>

            <NavLink to="/cases" className="subtle-link">
              View all <ArrowUpRight size={15} />
            </NavLink>
          </div>

          <div className="case-list">
            {loading ? (
              <p role="status">Loading recent cases...</p>
            ) : error ? (
              <div role="alert">
                <p>Recent cases could not be loaded: {error}</p>
                <button type="button" className="secondary-button" onClick={refresh}>
                  Retry
                </button>
              </div>
            ) : displayCases.length === 0 ? (
              <p>No cases submitted yet.</p>
            ) : (
              displayCases.slice(0, 3).map((item) => (
                <article
                  className="dashboard-case"
                  key={item.id}
                >
                  <div className="case-marker" />

                  <div className="case-main">
                    <div className="case-id">{item.id}</div>
                    <h3>
                      <NavLink to={`/cases/${item.id}`} state={{ caseData: item }}>
                        {item.title}
                      </NavLink>
                    </h3>
                    <p>
                      {item.categoryLabel}
                      <span> · </span>
                      {item.date}
                    </p>
                    <p>Department: {item.department || "Awaiting routing"}</p>
                  </div>

                  <div className="case-end">
                    <span
                      className={`status-badge case-status-${item.status.replaceAll('_', '-')}`}
                    >
                      <span className="status-dot" />
                      {item.statusLabel}
                    </span>

                    <span className="case-progress-label">
                      {item.department || 'Awaiting department routing'}
                    </span>
                  </div>
                </article>
              ))
            )}
          </div>
        </div>

        <aside className="privacy-panel">
          <div className="privacy-icon">
            <ShieldCheck size={23} strokeWidth={1.6} />
          </div>

          <span className="section-overline">
            YOUR PRIVACY MATTERS
          </span>

          <h2>
            Your story.
            <br />
            <em>Your choices.</em>
          </h2>

          <p>
            Your identity-sharing preference helps determine who can
            see identifying information. Access is controlled by
            permissions, not just what appears on this screen.
          </p>

          <div className="privacy-divider" />

          <div className="privacy-promise">
            <span className="privacy-check">✓</span>
            <span>
              Review your sharing preference when submitting a concern.
            </span>
          </div>

          <div className="privacy-panel-links">
            <NavLink
              to="/privacy-preferences"
              className="privacy-learn-link"
            >
              Privacy &amp; Preferences <span>↗</span>
            </NavLink>

            <NavLink
              to="/#privacy"
              className="privacy-learn-link"
            >
              Understand our approach <span>↗</span>
            </NavLink>
          </div>
        </aside>
      </section>

      <div className="dashboard-footnote">
        <span className="footnote-star">✳</span>
        <span>
          MindBridge is a student-support prototype. For urgent danger,
          contact local emergency services or your institution's
          designated support team.
        </span>
      </div>
    </main>
  );
}

function NotFound() {
  return (
    <main className="placeholder page-container">
      <h1>Let's find your way back.</h1>
      <NavLink to="/" className="button-primary">
        Back to home
      </NavLink>
    </main>
  );
}

function DashboardRedirect() {
  const { user } = useAuth();
  return (
    <Navigate
      to={DASHBOARD_PATHS[user.role] || '/'}
      replace
    />
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <NotificationProvider>
          <ScrollToTop />
          <Navbar />

          <div className="app-main">
            <Routes>
              <Route path="/" element={<Home />} />
              <Route path="/login" element={<Login />} />
              <Route path="/register" element={<Register />} />
              <Route
                path="/forgot-password"
                element={<ForgotPassword />}
              />
              <Route path="/reset-password" element={<ResetPassword />} />
              <Route path="/verify-email" element={<VerifyEmail />} />
              <Route path="/department-portal" element={<DepartmentPortal />} />
              <Route
                path="/coordinator-invitation"
                element={<CoordinatorInvitation />}
              />
              <Route
                path="/dashboard"
                element={
                  <ProtectedRoute>
                    <DashboardRedirect />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/profile"
                element={
                  <ProtectedRoute>
                    <Profile />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/dashboard/student"
                element={
                  <ProtectedRoute roles={['student']}>
                    <DashboardPlaceholder />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/dashboard/coordinator"
                element={
                  <ProtectedRoute roles={['coordinator']}>
                    <RoleDashboard />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/dashboard/admin"
                element={
                  <ProtectedRoute roles={['admin']}>
                    <RoleDashboard />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/dashboard/department"
                element={
                  <ProtectedRoute roles={['department_staff']}>
                    <RoleDashboard />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/video-consultation"
                element={
                  <ProtectedRoute roles={["student", "department_staff"]}>
                    <VideoConsultationWorkspace />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/submit"
                element={
                  <ProtectedRoute roles={['student']}>
                    <SubmitCase />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/cases"
                element={
                  <ProtectedRoute roles={['student']}>
                    <MyCases />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/cases/:caseId"
                element={
                  <ProtectedRoute roles={['student']}>
                    <CaseDetails />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/notifications"
                element={
                  <ProtectedRoute>
                    <Notifications />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/privacy-preferences"
                element={
                  <ProtectedRoute roles={['student']}>
                    <PrivacyPreferences />
                  </ProtectedRoute>
                }
              />

              <Route path="*" element={<NotFound />} />

              <Route
                path="/help"
                element={
                  <PlaceholderPage
                    eyebrow="SUPPORT"
                    title="We're here to help."
                    description="Find guidance on using MindBridge, understanding the support process, and getting help when you need it."
                  />
                }
              />

              <Route
                path="/about"
                element={
                  <PlaceholderPage
                    eyebrow="OUR PURPOSE"
                    title="Support that puts students first."
                    description="MindBridge helps coordinate student support through a privacy-conscious, human-centred approach."
                  />
                }
              />

              <Route
                path="/accessibility"
                element={
                  <PlaceholderPage
                    eyebrow="ACCESSIBILITY"
                    title="Support should be accessible to everyone."
                    description="We're working towards a clear, inclusive, and accessible experience for every student."
                  />
                }
              />

              <Route
                path="/departments"
                element={
                  <PlaceholderPage
                    eyebrow="STUDENT SUPPORT"
                    title="Find the right support."
                    description="Explore the departments and support services that will help students navigate their concerns."
                  />
                }
              />


              <Route
                path="/chatbot"
                element={
                  <ProtectedRoute roles={['student']}>
                    <Chatbot />
                  </ProtectedRoute>
                }
              />

            </Routes>
          </div>

          <SiteFooter />
        </NotificationProvider>
      </AuthProvider>
    </BrowserRouter>
  );
}
