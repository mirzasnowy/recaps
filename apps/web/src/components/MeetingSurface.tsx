import { type ReactNode, type CSSProperties } from 'react';
import { ChevronDown, FileText } from 'lucide-react';
import { Friend } from './Cast';

export function MeetingSurface({ children, className = '' }: { children: ReactNode; className?: string }) {
  return <div className={'during ' + className}>{children}</div>;
}

export function SegmentLanguage({ language }: { language?: string | null }) {
  const label = language === 'id' ? 'Bahasa Indonesia' : language === 'en' ? 'Bahasa Inggris' : null;
  return label && <span className="ml-2 text-xs text-zinc-500">{label}</span>;
}

export function Utterance({
  speaker,
  language,
  time,
  children,
  index,
  matched = false,
  id,
}: {
  speaker?: string | null;
  language?: string | null;
  time: string;
  children: ReactNode;
  index: number;
  matched?: boolean;
  id?: string;
}) {
  const known = ['Mira', 'Bima', 'Oka', 'Lila'].indexOf(speaker || '');
  const person =
    known >= 0 ? known : Array.from(speaker || '').reduce((hash, c) => (hash + c.charCodeAt(0)) % 4, 0);
  return (
    <div
      className="speech-row"
      id={id}
      data-match={matched}
      style={{ '--line-index': Math.min(index, 5) } as CSSProperties}
    >
      <Friend index={person} size={39} />
      <div>
        <strong>{speaker || 'Pembicara'}</strong> <time>{time}</time>
        <SegmentLanguage language={language} />
        <p>{children}</p>
      </div>
    </div>
  );
}

export function Exchange({ question, children }: { question: string; children: ReactNode }) {
  return (
    <div className="exchange">
      <p className="outgoing">{question}</p>
      <div className="incoming">
        <Friend index={0} size={26} />
        <div>
          <strong>Recaps</strong>
          {children}
        </div>
      </div>
    </div>
  );
}

export function Evidence({ label, quote }: { label: string; quote: string }) {
  return (
    <details className="evidence">
      <summary>
        <FileText />
        {label}
        <ChevronDown />
      </summary>
      <blockquote>{quote}</blockquote>
    </details>
  );
}
