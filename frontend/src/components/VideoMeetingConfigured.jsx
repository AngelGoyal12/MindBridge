
import { JitsiMeeting } from "@jitsi/react-sdk";
import { MEETING_CONFIG } from "../video-consultation/meetingConfig";
import "./VideoMeetingConfigured.css";

function VideoMeetingConfigured({ roomName, displayName, onClose }) {
  return (
    <div className="configured-meeting-page">
      <header className="configured-meeting-header">
        <div>
          <h2>MindBridge Video Consultation</h2>
          <p>Student Support Session</p>
        </div>

        <button onClick={onClose}>
          Leave Meeting
        </button>
      </header>

      <div className="configured-jitsi-container">
        <JitsiMeeting
          domain={MEETING_CONFIG.domain}
          roomName={roomName}
          userInfo={{ displayName }}
          configOverwrite={MEETING_CONFIG.configOverwrite}
          interfaceConfigOverwrite={
            MEETING_CONFIG.interfaceConfigOverwrite
          }
          getIFrameRef={(iframeRef) => {
            iframeRef.style.width = "100%";
            iframeRef.style.height = "100%";
          }}
        />
      </div>
    </div>
  );
}

export default VideoMeetingConfigured;
