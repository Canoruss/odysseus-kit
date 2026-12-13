export function agentRunKey(windowId) {
  if (!Number.isInteger(windowId) || windowId < 0) throw new TypeError('Invalid window ID');
  return 'activeAgentRun:' + windowId;
}
