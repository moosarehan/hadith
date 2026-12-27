import { cookies, headers } from "next/headers";
import { getRequestConfig } from "next-intl/server";

import { parseLocale, PREFERENCE_COOKIES } from "@/lib/preferences";

export default getRequestConfig(async () => {
  const [cookieStore, headerList] = await Promise.all([cookies(), headers()]);
  const locale = parseLocale(cookieStore.get(PREFERENCE_COOKIES.locale)?.value, headerList.get("accept-language"));
  const messages = (await import(`../../../messages/${locale}.json`)).default;
  return { locale, messages, timeZone: "UTC" };
});
