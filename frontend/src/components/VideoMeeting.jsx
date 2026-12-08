
import { JitsiMeeting } from "@jitsi/react-sdk";
import "./VideoMeeting.css";

function VideoMeeting({ roomName, displayName, onClose }) {
  return (
    <div className="video-meeting-page">
      <div className="video-meeting-header">
        <div>
          <h2>MindBridge Video Consultation</h2>
          <p>Private student support session</p>
        </div>

        <button onClick={onClose} className="leave-meeting-btn">
          Leave Meeting
        </button>
      </div>

      <div className="jitsi-container">
        <JitsiMeeting
          domain="meet.jit.si"
          roomName={roomName}
          userInfo={{
            displayName: displayName || "MindBridge Participant",
          }}
          configOverwrite={{
            startWithAudioMuted: true,
            startWithVideoMuted: true,
            prejoinPageEnabled: true,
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
            ],
          }}
          getIFrameRef={(iframeRef) => {
            iframeRef.style.width = "100%";
            iframeRef.style.height = "100%";
          }}
        />
      </div>
    </div>
  );
}

export default VideoMeeting;
