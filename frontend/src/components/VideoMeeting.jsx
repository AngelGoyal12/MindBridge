
import { useEffect, useState } from "react";
import { JitsiMeeting } from "@jitsi/react-sdk";
import "./VideoMeeting.css";

function VideoMeeting({
  roomName,
  displayName,
  scheduledAt,
  durationMinutes,
  onClose,
}) {
  const [connectionStatus, setConnectionStatus] = useState(
    "Waiting for scheduled meeting..."
  );
  const [participantMessage, setParticipantMessage] = useState(
    "Waiting for the other participant..."
  );
  const [remainingSeconds, setRemainingSeconds] = useState(null);
  const [meetingExpired, setMeetingExpired] = useState(false);
  const [meetingStarted, setMeetingStarted] = useState(false);

  const startTime = new Date(scheduledAt).getTime();
  const endTime =
    startTime + Number(durationMinutes) * 60 * 1000;

  useEffect(() => {
    if (!scheduledAt || !durationMinutes || Number.isNaN(startTime)) {
      return;
    }

    const updateCountdown = () => {
      const now = Date.now();

      if (now < startTime) {
        setMeetingStarted(false);
        setRemainingSeconds(
          Math.ceil((startTime - now) / 1000)
        );
      } else if (now < endTime) {
        setMeetingStarted(true);
        setRemainingSeconds(
          Math.ceil((endTime - now) / 1000)
        );
      } else {
        setRemainingSeconds(0);
        setMeetingExpired(true);
        setConnectionStatus("Scheduled meeting time has ended.");
      }
    };

    updateCountdown();
    const timer = setInterval(updateCountdown, 1000);

    return () => clearInterval(timer);
  }, [scheduledAt, durationMinutes, startTime, endTime]);

  function formatTime(seconds) {
    const hours = Math.floor(seconds / 3600);
    const minutes = Math.floor((seconds % 3600) / 60);
    const secs = seconds % 60;

    return [
      String(hours).padStart(2, "0"),
      String(minutes).padStart(2, "0"),
      String(secs).padStart(2, "0"),
    ].join(":");
  }

  function handleApiReady(api) {
    setConnectionStatus("Meeting loaded. Joining conference...");

    api.addListener("videoConferenceJoined", () => {
      setConnectionStatus("You are connected");
      setParticipantMessage("You have joined the consultation.");
    });

    api.addListener("participantJoined", (participant) => {
      setParticipantMessage(
        `${participant.displayName || "Another participant"} joined the consultation.`
      );
    });

    api.addListener("participantLeft", () => {
      setParticipantMessage("A participant left the consultation.");
    });

    api.addListener("videoConferenceLeft", () => {
      setConnectionStatus("You left the meeting");
    });

    const expiryCheck = setInterval(() => {
      if (Date.now() >= endTime) {
        clearInterval(expiryCheck);
        api.executeCommand("hangup");
      }
    }, 1000);
  }

  if (!roomName) {
    return (
      <div className="vm-error">
        <h2>Meeting room unavailable</h2>
        <p>We could not find the meeting room details.</p>
        <button onClick={onClose}>Go Back</button>
      </div>
    );
  }

  if (meetingExpired) {
    return (
      <main className="video-meeting-page vm-expired">
        <h2>Consultation time completed</h2>
        <p>The scheduled duration for this meeting has ended.</p>
        <button onClick={onClose}>Return to MindBridge</button>
      </main>
    );
  }

  return (
    <main className="video-meeting-page">
      <header className="video-meeting-header">
        <div className="vm-brand">
          <div className="vm-brand-icon">M</div>
          <div>
            <h2>MindBridge</h2>
            <p>Video consultation</p>
          </div>
        </div>

        <div className="vm-header-right">
          <span className="vm-live-indicator">
            <span />
            {meetingStarted ? "LIVE SESSION" : "SCHEDULED SESSION"}
          </span>

          <button onClick={onClose} className="leave-meeting-btn">
            Leave meeting
          </button>
        </div>
      </header>

      <section className="vm-session-info">
        <div>
          <h1>Support session</h1>
          <p>{connectionStatus}</p>
        </div>

        <div className="vm-session-timer">
          <span>
            {meetingStarted ? "Time remaining" : "Starts in"}
          </span>
          <strong>
            {remainingSeconds !== null
              ? formatTime(remainingSeconds)
              : "--:--:--"}
          </strong>
        </div>

        <span className="vm-participant-status">
          {participantMessage}
        </span>
      </section>

      <section className="jitsi-container">
        <JitsiMeeting
          domain="meet.jit.si"
          roomName={roomName}
          userInfo={{
            displayName: displayName || "MindBridge Participant",
          }}
          configOverwrite={{
            prejoinPageEnabled: false,
            startWithAudioMuted: true,
            startWithVideoMuted: true,
            disableDeepLinking: true,
            enableWelcomePage: false,
            enableClosePage: false,
          }}
          interfaceConfigOverwrite={{
            TOOLBAR_BUTTONS: [
              "microphone",
              "camera",
              "closedcaptions",
              "desktop",
              "fullscreen",
              "chat",
              "raisehand",
              "tileview",
              "hangup",
              "settings",
            ],
          }}
          onApiReady={handleApiReady}
          onReadyToClose={onClose}
          getIFrameRef={(iframeRef) => {
            iframeRef.style.width = "100%";
            iframeRef.style.height = "100%";
            iframeRef.style.border = "0";
            iframeRef.style.display = "block";
            iframeRef.setAttribute(
              "allow",
              "camera; microphone; fullscreen; display-capture; autoplay"
            );
          }}
        />
      </section>

      <footer className="vm-footer">
        <span>MindBridge Student Support</span>
        <span>Keep your consultation private. Do not share meeting access.</span>
      </footer>
    </main>
  );
}

export default VideoMeeting;
