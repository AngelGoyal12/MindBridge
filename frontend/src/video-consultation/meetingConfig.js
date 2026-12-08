export const MEETING_CONFIG = {
  domain: "meet.jit.si",

  configOverwrite: {
    startWithAudioMuted: true,
    startWithVideoMuted: true,
    prejoinPageEnabled: true,
  },

  interfaceConfigOverwrite: {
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
  },
};