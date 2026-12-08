
import VideoMeeting from "../components/VideoMeeting";

function VideoConsultation() {
  const handleClose = () => {
    window.location.href = "/";
  };

  return (
    <VideoMeeting
      roomName="mindbridge-demo-room-2026"
      displayName="Angel - Student"
      onClose={handleClose}
    />
  );
}

export default VideoConsultation;
