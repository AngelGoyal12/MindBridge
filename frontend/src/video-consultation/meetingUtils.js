export function generateRoomName() {
  const uniqueId = crypto.randomUUID();

  return `mindbridge-${uniqueId}`;
}

export function getDisplayName(user) {
  if (!user) {
    return "MindBridge Participant";
  }

  return user.name || user.email || "MindBridge Participant";
}