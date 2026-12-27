import type { NextRequest } from "next/server";

import { signIn } from "@/lib/auth/signIn";

export const POST = (request: NextRequest) => signIn(request, false);
