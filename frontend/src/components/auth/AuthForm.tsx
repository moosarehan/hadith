"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { Eye, EyeOff } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useTranslations } from "next-intl";
import { useState, useSyncExternalStore } from "react";
import { useForm } from "react-hook-form";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api, ApiError } from "@/lib/api/client";
import { errorText } from "@/lib/api/errors";
import { registerSchema, signInSchema, type Credentials } from "@/lib/auth/credentials";
import { hasKeptQuestion } from "@/lib/pendingQuestion";

type FieldError = "emailInvalid" | "passwordRequired" | "passwordShort" | "passwordLong";
const FIELD_ERRORS: readonly string[] = ["emailInvalid", "passwordRequired", "passwordShort", "passwordLong"] satisfies FieldError[];
const isFieldError = (value: string | undefined): value is FieldError => value !== undefined && FIELD_ERRORS.includes(value);

const never = () => () => {};

export function AuthForm({ mode, next, ended }: { mode: "login" | "register"; next: string; ended: boolean }) {
  const t = useTranslations("auth");
  const tErrors = useTranslations("errors");
  const router = useRouter();
  const registering = mode === "register";
  const [showPassword, setShowPassword] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [leaving, setLeaving] = useState(false);
  const questionKept = useSyncExternalStore(never, hasKeptQuestion, () => false);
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
      if (error.status === 401) return t("wrongCredentials");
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
    <form onSubmit={submit} noValidate className="grid gap-5">
      <h1 className="headline text-3xl">{registering ? t("registerTitle") : t("signInTitle")}</h1>
      {ended ? <p className="rounded-card bg-sunk px-4 py-3">{t("sessionEnded")}</p> : null}
      {questionKept ? <p className="rounded-card bg-highlight px-4 py-3">{t("questionKept")}</p> : null}
      <div className="grid gap-1.5">
        <Label htmlFor="email">{t("email")}</Label>
        <Input
          id="email"
          type="email"
          dir="ltr"
          autoComplete="email"
          autoCapitalize="none"
          spellCheck={false}
          className="rtl:text-right"
          aria-invalid={emailError ? true : undefined}
          aria-describedby={emailError ? "email-error" : undefined}
          {...form.register("email")}
        />
        {emailError ? (
          <p id="email-error" className="text-danger">
            {emailError}
          </p>
        ) : null}
      </div>
      <div className="grid gap-1.5">
        <Label htmlFor="password">{t("password")}</Label>
        <div className="flex gap-2">
          <Input
            id="password"
            type={showPassword ? "text" : "password"}
            dir="ltr"
            autoComplete={registering ? "new-password" : "current-password"}
            autoCapitalize="none"
            spellCheck={false}
            className="rtl:text-right"
            aria-invalid={passwordError ? true : undefined}
            aria-describedby={passwordError ? "password-error" : registering ? "password-hint" : undefined}
            {...form.register("password")}
          />
          <Button
            variant="outline"
            size="icon"
            className="min-h-12 min-w-12"
            aria-label={showPassword ? t("hidePassword") : t("showPassword")}
            onClick={() => setShowPassword(!showPassword)}
          >
            {showPassword ? <EyeOff aria-hidden /> : <Eye aria-hidden />}
          </Button>
        </div>
        {passwordError ? (
          <p id="password-error" className="text-danger">
            {passwordError}
          </p>
        ) : registering ? (
          <p id="password-hint" className="text-muted">
            {t("passwordHint")}
          </p>
        ) : null}
      </div>
      <p role="alert" className="text-danger empty:hidden">
        {problem}
      </p>
      <div className="grid gap-2">
        <Button type="submit" size="large" disabled={busy}>
          {registering ? (busy ? t("registering") : t("register")) : busy ? t("signingIn") : t("signIn")}
        </Button>
        <p>
          {registering ? t("haveAccount") : t("noAccount")}{" "}
          <Link href={other} className="inline-flex min-h-11 items-center text-link underline underline-offset-4 hover:decoration-2">
            {registering ? t("signIn") : t("register")}
          </Link>
        </p>
      </div>
    </form>
  );
}
