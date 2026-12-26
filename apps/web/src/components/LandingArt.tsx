// Each band follows its own series of peaks. The masks cut it into meter LEDs.
const ridges = [
  [3, 6, 5, 9, 16, 12, 17, 10, 8, 5, 6, 9, 7, 13, 8, 10, 14, 19, 13, 15, 9, 11, 6, 4, 9],
  [5, 3, 7, 6, 10, 7, 10, 13, 9, 7, 4, 5, 10, 6, 8, 6, 11, 10, 14, 8, 9, 5, 7, 9, 6],
  [1, 4, 2, 5, 4, 7, 4, 9, 5, 3, 4, 2, 5, 4, 6, 4, 6, 5, 7, 10, 5, 7, 3, 5, 2],
  [2, 1, 2, 3, 1, 2, 4, 2, 3, 1, 2, 3, 2, 4, 2, 5, 3, 4, 2, 5, 3, 4, 2, 3, 1],
];
function skyline(peaks: number[], band: number) {
  return Array.from({ length: 120 }, (_, i) => {
    const index = Math.floor(i / 5);
    const level = peaks[index] + ((peaks[index + 1] - peaks[index]) * (i % 5)) / 5;
    const detail = Math.sin(2.1 * i + band) * 0.83 + Math.sin(0.91 * i) * 0.65;
    return 'V' + (288 - 12 * Math.max(1, Math.round(level + detail))) + 'h12';
  }).join('');
}

export function Soundscape() {
  return (
    <div className="soundscape" aria-hidden="true">
      <svg viewBox="0 0 1440 288" preserveAspectRatio="xMidYMax slice" fill="none">
        <defs>
          <pattern id="pixels" width="12" height="12" patternUnits="userSpaceOnUse">
            <rect width="10.5" height="10.5" rx="1.3" fill="white" />
          </pattern>
          <mask id="meter">
            <rect width="1440" height="288" fill="url(#pixels)" />
          </mask>
          <linearGradient id="dusk">
            <stop stopColor="#aa83ed" />
            <stop offset=".19" stopColor="#859ef8" />
            <stop offset=".48" stopColor="#7cc9ed" />
            <stop offset=".72" stopColor="#d9a7ff" />
            <stop offset="1" stopColor="#fe9eac" />
          </linearGradient>
          <linearGradient id="dawn">
            <stop stopColor="#8977ec" />
            <stop offset=".32" stopColor="#da9bff" />
            <stop offset=".64" stopColor="#ffa38e" />
            <stop offset=".85" stopColor="#ffce87" />
            <stop offset="1" stopColor="#f99bae" />
          </linearGradient>
          <path id="pixel-star" d="M-3 -9h6v6h6v6h-6v6h-6V3h-6v-6h6z" />
          <g id="spectrum">
            {ridges.map((peaks, i) => (
              <path
                key={i}
                d={'M0 288' + skyline(peaks, i) + 'V288Z'}
                opacity={[0.38, 0.7, 0.92, 1][i]}
                fill={['url(#dusk)', 'url(#dusk)', 'url(#dawn)', '#ffdca0'][i]}
              />
            ))}
          </g>
        </defs>
        <use href="#spectrum" className="diffusion" />
        <use href="#spectrum" mask="url(#meter)" />
        {[
          [78, 120],
          [342, 54],
          [518, 110],
          [781, 38],
          [916, 100],
          [1168, 62],
          [1344, 137],
        ].map(([x, y], i) => (
          <use key={x} href="#pixel-star" x={x} y={y} fill={i % 2 ? '#ffc78e' : 'currentColor'} />
        ))}
        <path
          stroke="currentColor"
          opacity=".64"
          strokeWidth="6"
          strokeDasharray="5 91 5 186 5 53"
          d="M0 148L390 16 620 146 983 22 1440 154"
        />
      </svg>
    </div>
  );
}
