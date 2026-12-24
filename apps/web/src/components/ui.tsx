'use client';

import React from 'react';
import { messageForError } from '@/lib/errors';

import { PixelScene } from './PixelArt';
import { CircleAlert, CheckCircle2, Info, ShieldAlert } from 'lucide-react';
export const btnPrimary = 'button primary';
export const btnSecondary = 'button secondary';
export const btnDanger = 'button danger';
export const cardCls = 'panel';
export const inputCls = 'field';

export function Field({
  id,
  label,
  hint,
  children,
}: {
  id: string;
  label: string;
  hint?: string;
  children: React.ReactNode;
}) {
  return (
    <div className="field-group">
      <label htmlFor={id}>{label}</label>
      {hint && React.isValidElement<{ 'aria-describedby'?: string }>(children)
        ? React.cloneElement(children, { 'aria-describedby': id + '-hint' })
        : children}
      {hint && (
        <p className="hint" id={id + '-hint'}>
          {hint}
        </p>
      )}
    </div>
  );
}
export function Toggle({
  id,
  label,
  checked,
  onChange,
  disabled,
}: {
  id: string;
  label: string;
  checked: boolean;
  onChange: (v: boolean) => void;
  disabled?: boolean;
}) {
  return (
    <button
      type="button"
      aria-checked={checked}
      role="switch"
      id={id}
      className="switch"
      disabled={disabled}
      onClick={() => onChange(!checked)}
    >
      <span />
      {label}
    </button>
  );
}
export function Spinner({ label = 'Memuat…' }: { label?: string }) {
  return (
    <div role="status" className="row muted py-10">
      <span className="spinner" />
      {label}
    </div>
  );
}
export function Skeleton({ rows = 3 }: { rows?: number }) {
  return (
    <div role="status" aria-label="Memuat" className="stack py-4">
      {Array.from({ length: rows }, (_, i) => (
        <div key={i} className="skeleton" />
      ))}
    </div>
  );
}
export function ErrorState({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  return (
    <Alert kind="error">
      <p>{messageForError(error)}</p>
      {onRetry && (
        <button className="button secondary mt-3" onClick={onRetry}>
          Coba lagi
        </button>
      )}
    </Alert>
  );
}
export function EmptyState({ children }: { children: React.ReactNode }) {
  return (
    <div className="empty">
      <PixelScene item="live" />
      <div>{children}</div>
    </div>
  );
}
export function Alert({
  kind = 'info',
  children,
}: {
  kind?: 'info' | 'warn' | 'error' | 'success';
  children: React.ReactNode;
}) {
  const Icon = { info: Info, warn: ShieldAlert, error: CircleAlert, success: CheckCircle2 }[kind];
  return (
    <div className={'alert ' + kind} role={kind === 'error' ? 'alert' : 'status'}>
      <Icon size={18} />
      <div>{children}</div>
    </div>
  );
}
export function Badge({
  tone = 'zinc',
  children,
}: {
  tone?: 'zinc' | 'teal' | 'amber' | 'red';
  children: React.ReactNode;
}) {
  return <span className={'tag ' + tone}>{children}</span>;
}
export function ConfirmDialog({
  open,
  title,
  body,
  confirmLabel,
  danger,
  busy,
  onCancel,
  onConfirm,
}: {
  open: boolean;
  title: string;
  body: React.ReactNode;
  confirmLabel: string;
  danger?: boolean;
  busy?: boolean;
  onCancel: () => void;
  onConfirm: () => void;
}) {
  const ref = React.useRef<HTMLDialogElement>(null);
  React.useEffect(() => {
    const el = ref.current;
    if (open) el?.showModal();
    else el?.close();
  }, [open]);
  return (
    <dialog
      aria-label={title}
      ref={ref}
      className="dialog"
      onCancel={(e) => {
        e.preventDefault();
        if (!busy) onCancel();
      }}
    >
      <h2>{title}</h2>
      <div className="muted my-5">{body}</div>
      <div className="row justify-end">
        <button type="button" className={btnSecondary} disabled={busy} onClick={onCancel}>
          Batal
        </button>
        <button
          type="button"
          className={danger ? btnDanger : btnPrimary}
          disabled={busy}
          onClick={onConfirm}
        >
          {busy ? 'Memproses…' : confirmLabel}
        </button>
      </div>
    </dialog>
  );
}
export function ProgressBar({ pct, label }: { pct: number; label: string }) {
  const value = Math.max(0, Math.min(100, Math.round(pct) || 0));
  return (
    <div>
      <div className="row spread text-sm mb-2">
        <span>{label}</span>
        {value}%
      </div>
      <progress aria-label={label} max="100" value={value} />
    </div>
  );
}
