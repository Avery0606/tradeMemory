export interface Scene {
  draw(size: number, yaw: number, pitch: number, pulse: number, point?: readonly number[]): boolean
  dispose(): void
}
export function createScene(canvas: HTMLCanvasElement): Scene | null
