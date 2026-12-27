"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useTranslations } from "next-intl";
import { useState } from "react";
import { useForm } from "react-hook-form";

import { api, ApiError } from "@/lib/api/client";
import { errorText } from "@/lib/api/errors";
import { registerSchema, signInSchema, type Credentials } from "@/lib/auth/credentials";

type FieldError = "emailInvalid" | "passwordRequired" | "passwordShort" | "passwordLong";
const FIELD_ERRORS: readonly string[] = ["emailInvalid", "passwordRequired", "passwordShort", "passwordLong"] satisfies FieldError[];
const isFieldError = (value: string | undefined): value is FieldError => value !== undefined && FIELD_ERRORS.includes(value);

export function AuthForm({ mode, next, ended }: { mode: "login" | "register"; next: string; ended: boolean }) {
  const t = useTranslations("auth");
  const book = useTranslations("book");
  const tErrors = useTranslations("errors");
  const router = useRouter();
  const registering = mode === "register";
  const [problem, setProblem] = useState<string | null>(null);
  const [leaving, setLeaving] = useState(false);
  const form = useForm<Credentials>({
    resolver: zodResolver(registering ? registerSchema : signInSchema),
    defaultValues: { email: "", password: "" },
  });
  const { errors, isSubmitting } = form.formState;
  const busy = isSubmitting || leaving;

  function explain(error: unknown): string {
    if (error instanceof ApiError) {
      if (error.code === "email_taken") return t("emailTaken");
      if (error.code === "created_not_signed_in") return t("createdButNotSignedIn");
      if (error.status === 401) return book("wrongCredentials");
      return tErrors(errorText(error), { seconds: error.retryAfter ?? 0 });
    }
    return tErrors("generic");
  }

  const submit = form.handleSubmit(async (values) => {
    setProblem(null);
    try {
      await (registering ? api.register(values) : api.signIn(values));
      setLeaving(true);
      router.replace(next);
      router.refresh();
    } catch (error) {
      setProblem(explain(error));
    }
  });

  const other = `${registering ? "/login" : "/register"}${next === "/chat" ? "" : `?next=${encodeURIComponent(next)}`}`;
  const fieldError = (name: "email" | "password") => {
    const message = errors[name]?.message;
    return isFieldError(message) ? t(message) : null;
  };
  const [emailError, passwordError] = [fieldError("email"), fieldError("password")];

  return (
    <>
      <h1>{book(registering ? "register" : "signIn")}</h1>
      <form onSubmit={submit} noValidate>
        {ended ? <p className="aside">{t("sessionEnded")}</p> : null}
        <label htmlFor="email">{t("email")}</label>
        <div className={emailError ? "write bad" : "write"}>
          <input
            id="email"
            type="email"
            dir="ltr"
            autoComplete="email"
            autoCapitalize="none"
            spellCheck={false}
            aria-invalid={emailError ? true : undefined}
            aria-describedby={emailError ? "email-error" : undefined}
            {...form.register("email")}
          />
        </div>
        {emailError ? (
          <p id="email-error" className="err">
            {emailError}
          </p>
        ) : null}
        <label htmlFor="password">{t("password")}</label>
        <div className={passwordError ? "write bad" : "write"}>
          <input
            id="password"
            type="password"
            dir="ltr"
            autoComplete={registering ? "new-password" : "current-password"}
            aria-invalid={passwordError ? true : undefined}
            aria-describedby={passwordError ? "password-error" : registering ? "password-hint" : undefined}
            {...form.register("password")}
          />
        </div>
        {passwordError ? (
          <p id="password-error" className="err">
            {passwordError}
          </p>
        ) : registering ? (
          <p id="password-hint" className="hint">
            {t("passwordHint")}
          </p>
        ) : null}
        {/* Always there, so that the words are announced when they arrive. */}
        <p role="alert" className="err" hidden={problem === null}>
          {problem}
        </p>
        <button type="submit" className="go wide" disabled={busy}>
          {registering ? (busy ? t("registering") : t("register")) : busy ? t("signingIn") : book("signIn")}
        </button>
      </form>
      <p className="aside">
        {book(registering ? "haveAccount" : "newHere")}{" "}
        <Link href={other} className="link">
          {book(registering ? "signIn" : "register")}
        </Link>
      </p>
    </>
  );
}
