import { AudioLines, BookOpenText, FileText, Film, Mic, Monitor, Play, ShieldCheck } from 'lucide-react';
import { Friend } from './Cast';
import './room-art.css';

const scenes = {
  live: [0, Mic],
  upload: [1, AudioLines],
  references: [2, BookOpenText],
  private: [3, ShieldCheck],
} as const;

type Room = keyof typeof scenes;

export function RoomHeading({
  room,
  title,
  description,
  withTab = false,
}: {
  room: Room;
  title: string;
  description: string;
  withTab?: boolean;
}) {
  const [index, Symbol] = scenes[room];
  const Badge = withTab ? Monitor : Symbol;
  return (
    <header className="room-heading">
      <h1>{title}</h1>
      <p className="muted mt-2">{description}</p>
      <div className="room-scene" data-room={room} aria-hidden="true">
        <svg viewBox="0 0 156 80" fill="none" stroke="currentColor">
          {room === 'live' &&
            [0, 1, 2, 3].map((i) => (
              <g key={i} opacity={1 - i * 0.2}>
                <path
                  d={`M${39 - i * 7} ${25 - i * 3} q${-10 - i * 2} ${14 + i * 3} 0 ${28 + i * 6} M${117 + i * 7} ${25 - i * 3} q${10 + i * 2} ${14 + i * 3} 0 ${28 + i * 6}`}
                />
              </g>
            ))}
          {room === 'upload' && (
            <>
              <path d="M12 57h132" strokeDasharray="2 5" />
              <path d="M28 48V23m-8 8 8-8 8 8m92 11V28m-5 5 5-5 5 5" strokeWidth="2" />
            </>
          )}
          {room === 'references' && (
            <>
              <path d="m29 56-8-32 37-9 8 32zM90 46l8-39 36 8-8 39z" fill="currentColor" fillOpacity=".22" />
              <path d="m30 30 16-4m-14 10 10-3m62-16 20 5m-21 1 16 4" />
              <path d="M18 41h19l5 5h18v20H18z" fill="currentColor" stroke="none" />
            </>
          )}
          {room === 'private' && (
            <>
              <path d="M15 36c15-29 98-33 124 0M15 36c4 39 112 46 124 0" strokeDasharray="2 4" />
              <circle cx="19" cy="45" r="3" fill="currentColor" />
              <circle cx="132" cy="29" r="2" fill="currentColor" />
            </>
          )}
        </svg>
        <Friend index={index} size={76} />
        <span key={String(withTab)}>
          <Badge />
        </span>
      </div>
    </header>
  );
}

export function FileFan({ audio = false }: { audio?: boolean }) {
  return (
    <span className="file-fan" aria-hidden="true">
      <span>{audio ? <Film /> : 'PDF'}</span>
      <span>{audio ? <Play /> : 'TXT'}</span>
      <span>{audio ? <AudioLines /> : <FileText />}</span>
    </span>
  );
}
