
import { useState } from "react";
import VideoMeetingConfigured from "../components/VideoMeetingConfigured";
import { generateRoomName, getDisplayName } from "../video-consultation/meetingUtils";

function VideoConsultationDemo() {
  const [roomName, setRoomName] = useState("mindbridge-demo-room");
  const [name, setName] = useState("");
  const [joined, setJoined] = useState(false);

  if (joined) {
    return (
      <VideoMeetingConfigured
        roomName={roomName.trim()}
        displayName={getDisplayName({ name: name.trim() })}
        onClose={() => setJoined(false)}
      />
    );
  }

  return (
    <div style={{ padding: "40px", maxWidth: "500px", margin: "auto" }}>
      <h1>MindBridge Video Consultation</h1>

      <label>Participant name</label>
      <input
        value={name}
        onChange={(e) => setName(e.target.value)}
        placeholder="Enter your name"
      />

      <br /><br />

      <label>Meeting room</label>
      <input
        value={roomName}
        onChange={(e) => setRoomName(e.target.value)}
      />

      <br /><br />

      <button
        disabled={!name.trim() || !roomName.trim()}
        onClick={() => setJoined(true)}
      >
        Join Meeting
      </button>

      <button
        onClick={() => setRoomName(generateRoomName())}
      >
        Generate New Room
      </button>
    </div>
  );
}

export default VideoConsultationDemo;
