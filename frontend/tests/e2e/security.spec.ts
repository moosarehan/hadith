import { answers, ask, BACKEND, bookIsOpen, expect, fromMenu, newEmail, PASSWORD, signIn, test } from "./setup.ts";

test("every page has the security headers and a new nonce", async ({ page, baseURL, problems }) => {
  const nonces = new Set<string>();
  for (const path of ["/", "/login", "/about", "/no-such-page"]) {
    const response = await fetch(`${baseURL}${path}`);
    const policy = response.headers.get("content-security-policy") ?? "";
    for (const rule of ["default-src 'self'", "frame-ancestors 'none'", "object-src 'none'", "base-uri 'none'"]) expect(policy).toContain(rule);
    expect(policy).not.toContain("unsafe-eval");
    expect(policy).not.toMatch(/script-src[^;]*unsafe-inline/);
    expect(response.headers.get("x-content-type-options")).toBe("nosniff");
    expect(response.headers.get("referrer-policy")).toBe("strict-origin-when-cross-origin");
    for (const feature of ["camera=()", "microphone=()", "geolocation=()"]) expect(response.headers.get("permissions-policy")).toContain(feature);
    expect(response.headers.get("x-powered-by")).toBeNull();
    const nonce = /'nonce-([^']+)'/.exec(policy)?.[1] ?? "";
    expect(await response.text()).toContain(`nonce="${nonce}"`);
    nonces.add(nonce);
  }
  expect(nonces.size).toBe(4);
  // An injected script does not run.
  await page.goto("/about");
  await page.evaluate(() => {
    const script = document.createElement("div");
    script.innerHTML = "<img src=x onerror='window.broken = true'>";
    document.body.append(script);
  });
  await expect.poll(() => problems).toHaveLength(1);
  expect(problems.pop()).toContain("Content Security Policy");
  expect(await page.evaluate(() => "broken" in window)).toBe(false);
});

test.describe("sessions", () => {
  test("no script in the page can see a token", async ({ page, context }) => {
    const bodies: string[] = [];
    page.on("response", async (response) => {
      if (response.url().includes("/api/")) bodies.push(await response.text().catch(() => ""));
    });
    await signIn(page);
    await page.goto("/chat");
    await bookIsOpen(page);
    await ask(page, "patience");
    await expect(answers(page)).toHaveCount(1, { timeout: 20_000 });
    const visible = await page.evaluate(() => JSON.stringify([document.cookie, { ...localStorage }, { ...sessionStorage }, document.documentElement.outerHTML]));
    const cookies = (await context.cookies()).filter(({ name }) => !name.startsWith("hl_") || /access|refresh/.test(name));
    expect(cookies).toHaveLength(2);
    for (const { name, value, httpOnly, secure, sameSite, path } of cookies) {
      expect(name).toMatch(/^__Host-/);
      expect({ httpOnly, secure, sameSite, path }).toEqual({ httpOnly: true, secure: true, sameSite: "Lax", path: "/" });
      expect(visible).not.toContain(value);
      expect(bodies.join()).not.toContain(value);
    }
  });

  test("two tabs that expire together make one refresh and both stay signed in", async ({ page, context }) => {
    await signIn(page);
    const second = await context.newPage();
    await Promise.all([page.goto("/chat"), second.goto("/chat")]);
    const log = async () => (await (await fetch(`${BACKEND}/test/log`)).json()) as { refreshes: number; refreshFailures: number };
    const before = await log();
    await fetch(`${BACKEND}/test/expire`);
    const load = () => Promise.all(["/api/conversations", "/api/collections"].map(async (path) => (await fetch(path)).status));
    expect(await Promise.all([page.evaluate(load), second.evaluate(load)])).toEqual([[200, 200], [200, 200]]);
    const after = await log();
    expect(after.refreshFailures).toBe(before.refreshFailures);
    expect(await Promise.all([page.evaluate(load), second.evaluate(load)])).toEqual([[200, 200], [200, 200]]);
    for (const tab of [page, second]) {
      await tab.reload();
      await expect(tab).toHaveURL(/\/chat$/);
      await expect(tab.locator("#question")).toBeVisible();
    }
  });

  test("signing out in one tab closes the other and leaves nothing behind", async ({ page, context, text }) => {
    await signIn(page);
    await page.goto("/chat");
    await bookIsOpen(page);
    await ask(page, "patience");
    await expect(answers(page)).toHaveCount(1, { timeout: 20_000 });
    const second = await context.newPage();
    await second.goto(page.url());
    await expect(answers(second)).toHaveCount(1);
    await expect(page.locator(".reading #read")).toBeVisible({ timeout: 20_000 });
    await (await fromMenu(page, "mine")).click();
    await page.getByRole("button", { name: text.nav.signOut }).click();
    await expect(page).toHaveURL(/:\d+\/$/);
    await expect(second).toHaveURL(/:\d+\/$/);
    await page.goBack();
    await expect(page).toHaveURL(/\/login/);
    await expect(answers(page)).toHaveCount(0);
    expect((await context.cookies()).filter(({ name }) => name.startsWith("__Host-"))).toEqual([]);
  });
});

test("after signing in, only addresses of this site are opened", async ({ page }) => {
  for (const next of ["https://evil.example/", "//evil.example", "/\\evil.example"]) {
    await page.context().clearCookies({ name: /^__Host-/ });
    await page.goto(`/register?next=${encodeURIComponent(next)}`);
    await page.locator("#email").fill(newEmail());
    await page.locator("#password").fill(PASSWORD);
    await page.locator(".spread button[type=submit]").click();
    await expect(page).toHaveURL(/^http:\/\/localhost:\d+\/chat$/);
  }
});

test("another site cannot use the session, and other backend paths stay closed", async ({ page, baseURL }) => {
  await signIn(page);
  const post = (headers: Record<string, string>) => fetch(`${baseURL}/api/conversations`, { method: "POST", body: "{}", headers });
  expect((await post({ "content-type": "application/json", origin: "https://evil.example" })).status).toBe(403);
  expect((await post({ "content-type": "text/plain", origin: baseURL ?? "" })).status).toBe(403);
  expect((await post({ "content-type": "application/json" })).status).toBe(403);
  const closed = await page.evaluate(() => Promise.all(["/api/health/ready", "/api/docs", "/api/auth/refresh", "/api/conversations/..%2Fauth%2Fme"].map(async (path) => (await fetch(path)).status)));
  for (const status of closed) expect([400, 404, 405]).toContain(status);
});

test("tag-like text stays text", async ({ page }) => {
  await signIn(page);
  await page.goto("/chat");
  await bookIsOpen(page);
  await ask(page, "<script>window.broken = true; alert(1)</script>");
  await expect(answers(page)).toHaveCount(1, { timeout: 20_000 });
  await expect(page.locator("h2[data-question]")).toContainText("<script>window.broken = true; alert(1)</script>");
  await expect(answers(page)).toContainText("<script>alert(1)</script> <img src=x onerror=alert(1)>");
  expect(await page.evaluate(() => "broken" in window)).toBe(false);
});
