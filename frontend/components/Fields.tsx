"use client";

import { useState } from "react";

import { MIN_PASSWORD } from "@/lib/auth";

export const INPUT =
  "min-h-[54px] w-full rounded-[18px] bg-lav-2 px-[18px] text-base font-semibold text-ink outline-none focus:ring-[3px] focus:ring-ring";

export function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <label className="flex flex-col gap-1.5 text-[13px] font-extrabold text-soft">
      {label}
      {children}
    </label>
  );
}

export function PasswordField({ label, isNew, value, onChange }: { label?: string; isNew: boolean; value: string; onChange: (v: string) => void }) {
  const [show, setShow] = useState(false);
  return (
    <div className="relative">
      <Field label={label ?? (isNew ? `Password (at least ${MIN_PASSWORD} characters)` : "Password")}>
        <input
          type={show ? "text" : "password"}
          name="password"
          autoComplete={isNew ? "new-password" : "current-password"}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          className={`${INPUT} pr-[72px]`}
        />
      </Field>
      <button
        type="button"
        onClick={() => setShow((s) => !s)}
        aria-label={show ? "Hide password" : "Show password"}
        className="absolute bottom-0 right-2 min-h-[54px] px-3 text-[13px] font-extrabold text-link"
      >
        {show ? "Hide" : "Show"}
      </button>
    </div>
  );
}
