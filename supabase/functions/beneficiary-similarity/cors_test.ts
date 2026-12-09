import { buildCorsHeaders } from "./_shared/cors.ts";

Deno.test("allows only exact configured origins", () => {
  const allowed = buildCorsHeaders("https://app.example.test", [
    "https://app.example.test",
  ]);
  if (allowed.get("Access-Control-Allow-Origin") !== "https://app.example.test") {
    throw new Error("configured origin was not allowed");
  }
  const denied = buildCorsHeaders("https://attacker.example", [
    "https://app.example.test",
  ]);
  if (denied.has("Access-Control-Allow-Origin")) {
    throw new Error("unconfigured origin was allowed");
  }
});

Deno.test("does not use wildcard origin or credentials", () => {
  const headers = buildCorsHeaders(null, ["https://app.example.test"]);
  if (headers.get("Access-Control-Allow-Origin") === "*") {
    throw new Error("wildcard CORS is forbidden");
  }
  if (headers.has("Access-Control-Allow-Credentials")) {
    throw new Error("credentialed CORS is not enabled");
  }
});
