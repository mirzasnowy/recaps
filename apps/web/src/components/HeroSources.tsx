function Office({ letter, colors }: { letter: string; colors: string[] }) {
  return (
    <svg viewBox="0 0 32 32">
      <rect x="9" y="3" width="21" height="26" rx="2.5" fill={colors[0]} />
      <path d="M9 10h21v7H9z" fill={colors[1]} />
      <path d="M9 17h21v9H9z" fill={colors[2]} />
      <path d="M9 23h21v4q0 2-2 2H11q-2 0-2-2z" fill={colors[3]} />
      {letter === 'X' && <path d="M9 5q0-2 2-2h9v26H11q-2 0-2-2z" fill="#002818" opacity=".26" />}
      <rect x="1" y="8" width="17" height="17" rx="2" fill={colors[3]} />
      <text x="9.5" y="21" textAnchor="middle" fontSize="12" fontWeight="750" fill="white">
        {letter}
      </text>
    </svg>
  );
}

const sources = [
  [
    'Google Meet',
    <svg key="meet" viewBox="0 0 32 32">
      <path fill="#00832d" d="M19 13 29 5q2-1 2 1v20q0 2-2 1L19 19Z" />
      <path fill="#00ac47" d="M15 10 22 3v26l-7-7z" />
      <path fill="#ffba00" d="M8 3h14l-7 7H8Z" />
      <path fill="#ea4335" d="M1 10 8 3v7Z" />
      <path fill="#2684fc" d="M1 10h7v12H1Z" />
      <path fill="#0066da" d="M1 22h7v7H3q-2 0-2-2Z" />
      <path fill="#00ac47" d="M8 22h7l7 7H8Z" />
    </svg>,
  ],
  [
    'Zoom',
    <svg key="zoom" viewBox="0 0 32 32">
      <rect x="1" y="1" width="30" height="30" fill="#1464ff" rx="12" />
      <path
        d="M5 12h8l-8 8h8m2 1v-9m0 3q1-4 4-3 2 0 2 3v6m0-6q1-4 4-3 2 0 2 3v6"
        fill="none"
        stroke="white"
        strokeWidth="2.2"
        strokeLinejoin="round"
      />
    </svg>,
  ],
  [
    'Microsoft Teams',
    <svg key="teams" viewBox="0 0 32 32">
      <circle cx="26" cy="9" r="3.5" fill="#6569ce" />
      <path d="M21 14h10v7a5 5 0 0 1-10 0Z" fill="#5155bd" />
      <circle cx="17" cy="6" r="4.5" fill="#9297ff" />
      <path d="M10 12h14v11a7 7 0 0 1-14 0Z" fill="#8185ed" />
      <rect x="1" y="9" width="16" height="16" rx="2" fill="#484fc5" />
      <path stroke="white" strokeWidth="2" d="M5 13h8m-4 0v10" />
    </svg>,
  ],
  [
    'Rapat tatap muka',
    <svg key="in-person" viewBox="0 0 32 32">
      <path
        fill="#478fff"
        d="M12 1h8a3 3 0 0 1 3 3v3a3 3 0 0 1-3 3h-4l-4 3v-3a3 3 0 0 1-3-3V4a3 3 0 0 1 3-3Z"
      />
      <path fill="white" d="M12 4.5h8v2h-8z" />
      <g fill="#269aff">
        <circle cx="5.5" cy="13" r="4.2" />
        <path d="M0 28v-6a4 4 0 0 1 7-2.8L10 22h3a2 2 0 0 1 0 4H8v4H2a2 2 0 0 1-2-2Z" />
      </g>
      <g fill="#4169f5" transform="translate(32 0) scale(-1 1)">
        <circle cx="5.5" cy="13" r="4.2" />
        <path d="M0 28v-6a4 4 0 0 1 7-2.8L10 22h3a2 2 0 0 1 0 4H8v4H2a2 2 0 0 1-2-2Z" />
      </g>
      <rect x="9.5" y="27.5" width="13" height="3" rx="1.5" fill="#7dbaff" />
    </svg>,
  ],
  [
    'PowerPoint · simpan sebagai PDF',
    <svg key="ppt" viewBox="0 0 32 32">
      <circle cx="18" cy="16" r="13" fill="#d84a22" />
      <path d="M18 3a13 13 0 0 1 13 13H18Z" fill="#ff926c" />
      <path d="M5 16A13 13 0 0 1 18 3v13Z" fill="#fa693a" />
      <rect x="1" y="8" width="16" height="17" rx="2" fill="#b93113" />
      <path stroke="white" strokeWidth="2" fill="none" d="M7 22V12h3a3 3 0 0 1 0 6H7" />
    </svg>,
  ],
  ['Word · DOCX', <Office key="word" letter="W" colors={['#50aff6', '#277be0', '#185bc4', '#114795']} />],
  [
    'Excel · simpan sebagai PDF',
    <Office key="excel" letter="X" colors={['#32bf8a', '#21a366', '#107c41', '#0b6038']} />,
  ],
  [
    'PDF',
    <svg key="pdf" viewBox="0 0 32 32">
      <path d="M6 2h14l8 8v18q0 2-2 2H6q-2 0-2-2V4q0-2 2-2" fill="#fff" stroke="#cbcdd2" />
      <path d="M20 2v8h8" fill="#d2d4d9" />
      <rect x="1" y="14" width="23" height="11" rx="1.6" fill="#d82112" />
      <text x="12.5" y="22.6" textAnchor="middle" fontSize="8.8" fontWeight="800" fill="white">
        PDF
      </text>
    </svg>,
  ],
] as const;

export function HeroSources() {
  return (
    <div
      className="hero-sources"
      role="img"
      aria-label="Audio Meet, Zoom, Teams, atau tatap muka. Referensi Word dan PDF. Simpan PowerPoint dan Excel sebagai PDF terlebih dahulu."
    >
      {sources.map(([label, icon]) => (
        <span key={label} aria-hidden="true">
          {icon}
        </span>
      ))}
    </div>
  );
}
