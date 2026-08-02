import {
  useRef,
  useState,
  type ChangeEvent,
  type DragEvent,
  type ReactNode,
} from "react";

/* ------------------------------------------------------------------- steps */

/**
 * One numbered step in the workflow.
 *
 * The whole editor is a short, ordered list. Numbering it is not decoration --
 * it tells a first-time user there is an end to this, and which order to work
 * in. Steps stay open by default so nothing is hidden behind a click.
 */
export function Step({
  index,
  title,
  hint,
  status,
  children,
}: {
  index: number;
  title: string;
  hint?: ReactNode;
  status?: ReactNode;
  children: ReactNode;
}) {
  return (
    <section className="card p-4 sm:p-5">
      <header className="mb-3.5 flex items-center gap-3">
        <span
          aria-hidden="true"
          className="flex size-7 shrink-0 items-center justify-center rounded-full bg-accent text-[13px] font-bold text-white"
        >
          {index}
        </span>
        <h2 className="flex-1 text-[16px] font-semibold tracking-tight text-ink">{title}</h2>
        {status}
      </header>
      {hint && <p className="mb-3 -mt-1 text-[13.5px] leading-snug text-ink-3">{hint}</p>}
      {children}
    </section>
  );
}

export function Field({
  label,
  hint,
  children,
  htmlFor,
}: {
  label: string;
  hint?: ReactNode;
  children: ReactNode;
  htmlFor?: string;
}) {
  return (
    <div className="space-y-1.5">
      <div className="flex items-baseline justify-between gap-3">
        <label className="field-label" htmlFor={htmlFor}>
          {label}
        </label>
        {hint}
      </div>
      {children}
    </div>
  );
}

/* ------------------------------------------------------------------ inputs */

export function TextInput({
  value,
  onChange,
  placeholder,
  id,
  deva,
  ariaLabel,
}: {
  value: string;
  onChange: (value: string) => void;
  placeholder?: string;
  id?: string;
  /** Render in the Devanagari face so Nepali input previews true. */
  deva?: boolean;
  ariaLabel?: string;
}) {
  return (
    <input
      id={id}
      aria-label={ariaLabel}
      className="control"
      style={deva ? { fontFamily: "var(--font-deva)" } : undefined}
      value={value}
      placeholder={placeholder}
      onChange={(event) => onChange(event.target.value)}
    />
  );
}

export function TextArea({
  value,
  onChange,
  placeholder,
  rows = 3,
  id,
  big,
}: {
  value: string;
  onChange: (value: string) => void;
  placeholder?: string;
  rows?: number;
  id?: string;
  /** The headline field: set large, because it is the one that matters. */
  big?: boolean;
}) {
  return (
    <textarea
      id={id}
      rows={rows}
      className="control resize-none"
      style={{
        fontFamily: "var(--font-deva)",
        fontSize: big ? "20px" : undefined,
        lineHeight: big ? 1.45 : 1.5,
        fontWeight: big ? 600 : undefined,
      }}
      value={value}
      placeholder={placeholder}
      onChange={(event) => onChange(event.target.value)}
    />
  );
}

/* ----------------------------------------------------------------- buttons */

export function Button({
  children,
  onClick,
  variant = "default",
  disabled,
  full,
  size = "md",
  title,
}: {
  children: ReactNode;
  onClick?: () => void;
  variant?: "default" | "primary" | "quiet" | "danger";
  disabled?: boolean;
  full?: boolean;
  size?: "sm" | "md" | "lg";
  title?: string;
}) {
  const styles = {
    primary: "bg-accent text-white hover:bg-accent-hover font-semibold shadow-sm",
    default: "bg-card text-ink border border-line-strong hover:bg-sunken font-medium",
    quiet: "text-ink-2 hover:bg-sunken font-medium",
    danger: "text-danger hover:bg-danger/8 font-medium border border-transparent",
  }[variant];

  const sizes = {
    sm: "min-h-9 px-3 text-[13.5px] rounded-lg gap-1.5",
    md: "min-h-11 px-4 text-[14.5px] rounded-[10px] gap-2",
    lg: "min-h-[52px] px-5 text-[16px] rounded-xl gap-2",
  }[size];

  return (
    <button
      type="button"
      title={title}
      onClick={onClick}
      disabled={disabled}
      className={`inline-flex items-center justify-center transition-colors duration-100 disabled:cursor-not-allowed disabled:opacity-45 ${styles} ${sizes} ${
        full ? "w-full" : ""
      }`}
    >
      {children}
    </button>
  );
}

/* ---------------------------------------------------------------- dropzone */

export function Dropzone({
  onFile,
  label,
  hint,
  busy,
  tall,
}: {
  onFile: (file: File) => void;
  label: string;
  hint?: string;
  busy?: boolean;
  tall?: boolean;
}) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);

  function take(files: FileList | null) {
    const file = files?.[0];
    if (file) onFile(file);
  }

  return (
    <div
      onDragOver={(event: DragEvent) => {
        event.preventDefault();
        setOver(true);
      }}
      onDragLeave={() => setOver(false)}
      onDrop={(event: DragEvent) => {
        event.preventDefault();
        setOver(false);
        take(event.dataTransfer.files);
      }}
      onClick={() => inputRef.current?.click()}
      onKeyDown={(event) => {
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          inputRef.current?.click();
        }
      }}
      role="button"
      tabIndex={0}
      aria-label={label}
      aria-busy={busy}
      className={`flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed text-center transition-colors duration-120 ${
        tall ? "px-4 py-9" : "px-4 py-5"
      } ${
        over
          ? "border-accent bg-accent-soft"
          : "border-line-strong bg-sunken/60 hover:border-ink-3 hover:bg-sunken"
      }`}
    >
      <input
        ref={inputRef}
        type="file"
        accept="image/*"
        className="hidden"
        onChange={(event: ChangeEvent<HTMLInputElement>) => {
          take(event.target.files);
          event.target.value = "";
        }}
      />
      <svg viewBox="0 0 24 24" aria-hidden="true" className="mb-2 size-6 text-ink-3">
        <path
          d="M12 16V4m0 0L7.5 8.5M12 4l4.5 4.5M4 16v2.5A1.5 1.5 0 0 0 5.5 20h13a1.5 1.5 0 0 0 1.5-1.5V16"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.7"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>
      <div className="text-[15px] font-medium text-ink">{busy ? "Adding…" : label}</div>
      {hint && <div className="mt-1 text-[13px] text-ink-3">{hint}</div>}
    </div>
  );
}

/* -------------------------------------------------------------- misc bits */

export function Toggle({
  checked,
  onChange,
  label,
  description,
}: {
  checked: boolean;
  onChange: (value: boolean) => void;
  label: string;
  description?: string;
}) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      onClick={() => onChange(!checked)}
      className="flex w-full items-start gap-3 rounded-lg py-1.5 text-left"
    >
      <span
        aria-hidden="true"
        className={`relative mt-0.5 h-6 w-10 shrink-0 rounded-full transition-colors duration-150 ${
          checked ? "bg-accent" : "bg-line-strong"
        }`}
      >
        <span
          className={`absolute top-[3px] size-[18px] rounded-full bg-white shadow-sm transition-[left] duration-150 ${
            checked ? "left-[19px]" : "left-[3px]"
          }`}
        />
      </span>
      <span className="min-w-0">
        <span className="block text-[14.5px] text-ink">{label}</span>
        {description && (
          <span className="mt-0.5 block text-[13px] leading-snug text-ink-3">{description}</span>
        )}
      </span>
    </button>
  );
}

export function Segmented<T extends string>({
  value,
  onChange,
  options,
  label,
}: {
  value: T;
  onChange: (value: T) => void;
  options: { value: T; label: string }[];
  label: string;
}) {
  return (
    <div
      role="radiogroup"
      aria-label={label}
      className="flex gap-1 rounded-xl border border-line bg-sunken p-1"
    >
      {options.map((option) => {
        const active = option.value === value;
        return (
          <button
            key={option.value}
            type="button"
            role="radio"
            aria-checked={active}
            onClick={() => onChange(option.value)}
            className={`min-h-10 flex-1 rounded-lg px-2 text-[14px] font-medium transition-colors duration-100 ${
              active
                ? "bg-card text-ink shadow-sm ring-1 ring-line-strong"
                : "text-ink-2 hover:text-ink"
            }`}
          >
            {option.label}
          </button>
        );
      })}
    </div>
  );
}

export function ConfirmButton({
  onConfirm,
  label,
  question,
  confirmLabel = "Yes, remove",
}: {
  onConfirm: () => void;
  label: string;
  question: string;
  confirmLabel?: string;
}) {
  const [asking, setAsking] = useState(false);
  if (!asking) {
    return (
      <Button variant="quiet" size="sm" onClick={() => setAsking(true)}>
        {label}
      </Button>
    );
  }
  return (
    <span className="flex items-center gap-1.5">
      <span className="text-[13px] text-ink-2">{question}</span>
      <Button
        variant="danger"
        size="sm"
        onClick={() => {
          onConfirm();
          setAsking(false);
        }}
      >
        {confirmLabel}
      </Button>
      <Button variant="quiet" size="sm" onClick={() => setAsking(false)}>
        Cancel
      </Button>
    </span>
  );
}
