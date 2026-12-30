import { afterEach, expect, test, vi } from "vitest";
import { checkApi } from "./health";

afterEach(() => { vi.unstubAllGlobals(); });

test("checks API liveness", async () => {
  vi.stubGlobal("fetch", async () => Response.json({ status: "ok" }));
  expect(await checkApi()).toBe(true);
});

test("handles connection failure", async () => {
  vi.stubGlobal("fetch", async () => { throw new Error("offline"); });
  expect(await checkApi()).toBe(false);
});
