import React from 'react';
import type { Citation } from './types';
import { formatMs } from './format';

/**
 * Parser markdown kecil yang AMAN: semua teks pengguna/LLM dirender sebagai
 * node teks React (otomatis ter-escape). Tidak ada dangerouslySetInnerHTML.
 * Mendukung: heading, paragraf, daftar - / 1., kutipan, blok kode, garis,
 * tabel sederhana, **tebal**, *miring*, `kode`, tautan http(s)/mailto,
 * dan sitasi [T2]/[K1]/[L1]/[12:40] yang bisa diklik.
 */
export type CitationClick = (ref: string) => void;

const INLINE_RE =
  /(\*\*[^*]+\*\*|__[^_]+__|\*[^*\n]+\*|_[^_\n]+_|`[^`\n]+`|\[[^\]]+\]\([^)\s]+\)|\[[TKL]\d+\]|\[\d{1,2}:\d{2}(?::\d{2})?\])/g;

function renderInline(text: string, onCitation?: CitationClick, keyPrefix = ''): React.ReactNode[] {
  const parts = text.split(INLINE_RE).filter((p) => p !== '');
  return parts.map((part, i) => {
    const key = `${keyPrefix}-${i}`;
    if (/^\*\*[^*]+\*\*$/.test(part) || /^__[^_]+__$/.test(part)) {
      return <strong key={key}>{renderInline(part.slice(2, -2), onCitation, key)}</strong>;
    }
    if (/^\*[^*]+\*$/.test(part) || /^_[^_]+_$/.test(part)) {
      return <em key={key}>{renderInline(part.slice(1, -1), onCitation, key)}</em>;
    }
    if (/^`[^`]+`$/.test(part)) {
      return (
        <code key={key} className="rounded bg-zinc-100 px-1 py-0.5 text-[0.85em] dark:bg-zinc-800">
          {part.slice(1, -1)}
        </code>
      );
    }
    const link = part.match(/^\[([^\]]+)\]\(([^)\s]+)\)$/);
    if (link) {
      const href = link[2];
      if (/^(https?:\/\/|mailto:)/i.test(href)) {
        return (
          <a key={key} href={href} target="_blank" rel="noopener noreferrer"
            className="text-teal-700 underline underline-offset-2 dark:text-teal-300">
            {link[1]}
          </a>
        );
      }
      return <span key={key}>{link[1]}</span>;
    }
    const cite = part.match(/^\[([TKL]\d+)\]$/);
    const ts = part.match(/^\[(\d{1,2}:\d{2}(?::\d{2})?)\]$/);
    if (cite || ts) {
      const ref = cite ? cite[1] : ts![1];
      if (onCitation) {
        return (
          <button key={key} type="button" onClick={() => onCitation(ref)}
            aria-label={`Lihat sumber ${ref}`}
            className="mx-0.5 inline-flex items-baseline rounded bg-teal-50 px-1 text-[0.85em] font-medium text-teal-800 hover:bg-teal-100 focus-visible:outline-2 focus-visible:outline-teal-600 dark:bg-teal-950 dark:text-teal-200 dark:hover:bg-teal-900">
            [{ref}]
          </button>
        );
      }
      return <span key={key} className="font-medium text-teal-800 dark:text-teal-200">[{ref}]</span>;
    }
    return <React.Fragment key={key}>{part}</React.Fragment>;
  });
}

export function Markdown({ text, onCitation }: { text: string; onCitation?: CitationClick }) {
  const lines = (text || '').replace(/\r\n/g, '\n').split('\n');
  const blocks: React.ReactNode[] = [];
  let i = 0;
  let k = 0;
  while (i < lines.length) {
    const line = lines[i];
    if (!line.trim()) { i++; continue; }

    if (/^```/.test(line.trim())) {
      const buf: string[] = [];
      i++;
      while (i < lines.length && !/^```/.test(lines[i].trim())) buf.push(lines[i++]);
      i++;
      blocks.push(
        <pre key={k++} className="overflow-x-auto rounded-lg bg-zinc-100 p-3 text-sm dark:bg-zinc-800">
          <code>{buf.join('\n')}</code>
        </pre>,
      );
      continue;
    }

    const heading = line.match(/^(#{1,4})\s+(.*)$/);
    if (heading) {
      const level = heading[1].length;
      const cls = level <= 2 ? 'text-lg font-semibold mt-5 first:mt-0' : 'text-base font-semibold mt-4 first:mt-0';
      const Tag = (`h${Math.min(level + 1, 5)}`) as 'h2' | 'h3' | 'h4' | 'h5';
      blocks.push(<Tag key={k++} className={cls}>{renderInline(heading[2], onCitation, `h${k}`)}</Tag>);
      i++;
      continue;
    }

    if (/^\s*(-{3,}|\*{3,}|_{3,})\s*$/.test(line)) {
      blocks.push(<hr key={k++} className="my-4 border-zinc-200 dark:border-zinc-700" />);
      i++;
      continue;
    }

    // Tabel sederhana: baris | a | b | diikuti |---|---|
    if (/^\s*\|.*\|\s*$/.test(line) && i + 1 < lines.length && /^\s*\|[\s:|-]+\|\s*$/.test(lines[i + 1])) {
      const splitRow = (r: string) => r.trim().replace(/^\||\|$/g, '').split('|').map((c) => c.trim());
      const head = splitRow(line);
      i += 2;
      const rows: string[][] = [];
      while (i < lines.length && /^\s*\|.*\|\s*$/.test(lines[i])) rows.push(splitRow(lines[i++]));
      blocks.push(
        <div key={k++} className="overflow-x-auto">
          <table className="w-full border-collapse text-sm">
            <thead>
              <tr>{head.map((c, j) => (
                <th key={j} className="border border-zinc-200 px-2 py-1 text-left dark:border-zinc-700">
                  {renderInline(c, onCitation, `th${k}-${j}`)}
                </th>))}
              </tr>
            </thead>
            <tbody>
              {rows.map((r, ri) => (
                <tr key={ri}>{r.map((c, j) => (
                  <td key={j} className="border border-zinc-200 px-2 py-1 dark:border-zinc-700">
                    {renderInline(c, onCitation, `td${k}-${ri}-${j}`)}
                  </td>))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>,
      );
      continue;
    }

    if (/^\s*[-*+]\s+/.test(line)) {
      const items: string[] = [];
      while (i < lines.length && /^\s*[-*+]\s+/.test(lines[i])) {
        items.push(lines[i].replace(/^\s*[-*+]\s+/, ''));
        i++;
        // baris lanjutan menjorok
        while (i < lines.length && /^\s{2,}\S/.test(lines[i]) && !/^\s*[-*+]\s+/.test(lines[i])) {
          items[items.length - 1] += ' ' + lines[i].trim();
          i++;
        }
      }
      blocks.push(
        <ul key={k++} className="list-disc space-y-1 pl-5">
          {items.map((it, j) => <li key={j}>{renderInline(it, onCitation, `li${k}-${j}`)}</li>)}
        </ul>,
      );
      continue;
    }

    if (/^\s*\d+[.)]\s+/.test(line)) {
      const items: string[] = [];
      while (i < lines.length && /^\s*\d+[.)]\s+/.test(lines[i])) {
        items.push(lines[i].replace(/^\s*\d+[.)]\s+/, ''));
        i++;
      }
      blocks.push(
        <ol key={k++} className="list-decimal space-y-1 pl-5">
          {items.map((it, j) => <li key={j}>{renderInline(it, onCitation, `ol${k}-${j}`)}</li>)}
        </ol>,
      );
      continue;
    }

    if (/^\s*>\s?/.test(line)) {
      const buf: string[] = [];
      while (i < lines.length && /^\s*>\s?/.test(lines[i])) buf.push(lines[i++].replace(/^\s*>\s?/, ''));
      blocks.push(
        <blockquote key={k++} className="border-l-4 border-teal-200 pl-3 text-zinc-600 dark:border-teal-800 dark:text-zinc-300">
          {renderInline(buf.join(' '), onCitation, `bq${k}`)}
        </blockquote>,
      );
      continue;
    }

    const buf: string[] = [line.trim()];
    i++;
    while (
      i < lines.length && lines[i].trim() &&
      !/^(#{1,4})\s+/.test(lines[i]) && !/^\s*[-*+]\s+/.test(lines[i]) &&
      !/^\s*\d+[.)]\s+/.test(lines[i]) && !/^\s*>/.test(lines[i]) && !/^```/.test(lines[i].trim())
    ) {
      buf.push(lines[i].trim());
      i++;
    }
    blocks.push(<p key={k++} className="leading-relaxed">{renderInline(buf.join(' '), onCitation, `p${k}`)}</p>);
  }
  return <div className="space-y-3">{blocks}</div>;
}

export function citationLabel(c: Citation): string {
  if (c.type === 'document' || c.filename) {
    return c.page ? `${c.filename || 'Dokumen'}, hal ${c.page}` : c.filename || 'Dokumen';
  }
  if (c.start_ms != null) {
    const time = formatMs(c.start_ms);
    if (c.transcript_version == null) return time;
    return time + ' · ' + (c.transcript_version === 0 ? 'Versi asli' : 'Versi terkoreksi ' + c.transcript_version);
  }
  return c.ref;
}
