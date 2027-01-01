// Shared by the frame scheduler and the sprite animations. A two-frame pose
// must not advance twice between quiet TV draws or it will appear frozen.
export const IS_TV = typeof location !== "undefined" && (new URLSearchParams(location.search).has("tv") || /SmartTV|Web0S/i.test(globalThis.navigator?.userAgent || ""));
export const BEAT_MS = 120;
export const TV_MOTION_MS = 1000 / 15;
export const TV_QUIET_MS = 2 * BEAT_MS;
export const POSE_MS = IS_TV ? TV_QUIET_MS : BEAT_MS;
