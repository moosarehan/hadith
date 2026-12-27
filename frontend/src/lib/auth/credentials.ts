import * as z from "zod";

/** The same limits as the backend. The messages are keys in messages/*.json, under "auth". */
export const signInSchema = z.object({
  email: z.string().trim().pipe(z.email({ error: "emailInvalid" })),
  password: z.string().min(1, { error: "passwordRequired" }).max(128, { error: "passwordLong" }),
});

export const registerSchema = signInSchema.extend({
  password: z.string().min(10, { error: "passwordShort" }).max(128, { error: "passwordLong" }),
});

export type Credentials = z.infer<typeof signInSchema>;
