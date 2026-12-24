export interface SunSample { minutes: number; azimuth: number; elevation: number }
export function sunAt(samples: SunSample[], minutes: number): { az: number; el: number } {
  if (!samples.length) return { az: 135, el: 45 }
  if (minutes <= samples[0].minutes) return { az: samples[0].azimuth, el: samples[0].elevation }
  for (let i = 1; i < samples.length; i++) {
    if (minutes <= samples[i].minutes) {
      const a = samples[i - 1], b = samples[i], f = (minutes - a.minutes) / (b.minutes - a.minutes || 1)
      return { az: a.azimuth + (b.azimuth - a.azimuth) * f, el: a.elevation + (b.elevation - a.elevation) * f }
    }
  }
  const l = samples[samples.length - 1]; return { az: l.azimuth, el: l.elevation }
}
export const hhmm = (m: number) => `${String(Math.floor(m / 60)).padStart(2, '0')}:${String(Math.floor(m % 60)).padStart(2, '0')}`
