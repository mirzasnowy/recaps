export function Wave() {
  const levels = [4, 6, 12, 33, 14, 21, 8, 4, 9, 18, 38, 28, 48, 22, 14, 27, 18, 8, 4, 7, 22, 11, 21, 8];
  const bars = [...levels, ...levels, ...levels, ...levels];
  return (
    <svg className="voice-wave" aria-hidden="true" viewBox="0 0 576 124" preserveAspectRatio="none">
      <path
        fill="none"
        stroke="currentColor"
        strokeWidth="3"
        strokeLinecap="round"
        d={bars.map((height, i) => `M${i * 6 + 3} ${62 - height}v${2 * height}`).join(' ')}
      />
    </svg>
  );
}
