/** Shared mutable input state for drone / first-person flight (keyboard + on-screen controller). */
export const flightInput = { forward: false, back: false, left: false, right: false, up: false, down: false, yawL: false, yawR: false, pitchU: false, pitchD: false, fast: false }
export type FlightKey = keyof typeof flightInput
export const captureRegistry: { '3d'?: () => string; '2d'?: () => Promise<string> } = {}
export function download(dataUrlOrBlobUrl: string, filename: string) {
  const a = document.createElement('a'); a.href = dataUrlOrBlobUrl; a.download = filename; document.body.appendChild(a); a.click(); a.remove()
}
