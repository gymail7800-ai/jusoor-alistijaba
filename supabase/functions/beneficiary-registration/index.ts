import { createClient } from "npm:@supabase/supabase-js@2.89.0";
import {
  parsePublicRegistrationInput,
  RegistrationValidationError,
} from "./validation.ts";

const MAX_BODY_BYTES = 16 * 1024;
const TURNSTILE_ACTION = "jusoor_registration";

function requiredEnv(name: string): string {
  const value = Deno.env.get(name)?.trim();
  if (!value) throw new Error("missing_configuration:" + name);
  return value;
}

function allowedOrigins(): string[] {
  return requiredEnv("CORS_ALLOWED_ORIGINS")
    .split(",").map((value) => value.trim()).filter(Boolean);
}

function corsHeaders(req: Request, origins: string[]): Headers {
  const origin = req.headers.get("Origin");
  const headers = new Headers({
    "Vary": "Origin",
    "Access-Control-Allow-Methods": "POST, OPTIONS",
    "Access-Control-Allow-Headers": "authorization, apikey, content-type, idempotency-key",
    "Access-Control-Max-Age": "600",
    "Content-Type": "application/json; charset=utf-8",
    "Cache-Control": "no-store",
  });
  if (origin && origins.includes(origin)) headers.set("Access-Control-Allow-Origin", origin);
  return headers;
}

function json(req: Request, origins: string[], body: Record<string, unknown>, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: corsHeaders(req, origins) });
}

async function readBoundedBody(req: Request): Promise<string> {
  const reader = req.body?.getReader();
  if (!reader) return "";
  const chunks: Uint8Array[] = [];
  let total = 0;
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    total += value.byteLength;
    if (total > MAX_BODY_BYTES) {
      await reader.cancel();
      throw new RangeError("payload_too_large");
    }
    chunks.push(value);
  }
  const bytes = new Uint8Array(total);
  let offset = 0;
  for (const chunk of chunks) {
    bytes.set(chunk, offset);
    offset += chunk.byteLength;
  }
  return new TextDecoder().decode(bytes);
}

async function sha256(value: string): Promise<string> {
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(value));
  return [...new Uint8Array(digest)].map((byte) => byte.toString(16).padStart(2, "0")).join("");
}

async function verifyTurnstile(token: string, remoteIp: string): Promise<boolean> {
  const secret = requiredEnv("TURNSTILE_SECRET_KEY");
  const expectedHostname = requiredEnv("TURNSTILE_EXPECTED_HOSTNAME").toLowerCase();
  const form = new FormData();
  form.set("secret", secret);
  form.set("response", token);
  form.set("remoteip", remoteIp);
  const response = await fetch("https://challenges.cloudflare.com/turnstile/v0/siteverify", {
    method: "POST",
    body: form,
    signal: AbortSignal.timeout(8000),
  });
  if (!response.ok) return false;
  const result = await response.json();
  return result?.success === true &&
    String(result.hostname ?? "").toLowerCase() === expectedHostname &&
    result.action === TURNSTILE_ACTION;
}

function integerEnv(name: string, min: number, max: number): number {
  const raw = requiredEnv(name);
  if (!/^\d+$/.test(raw)) throw new Error("invalid_configuration:" + name);
  const value = Number(raw);
  if (!Number.isSafeInteger(value) || value < min || value > max) {
    throw new Error("invalid_configuration:" + name);
  }
  return value;
}

function familySize(input: ReturnType<typeof parsePublicRegistrationInput>): number {
  const mode = requiredEnv("REGISTRATION_FAMILY_SIZE_MODE");
  if (mode === "adults_only") return input.males_count + input.females_count;
  if (mode === "all_members") {
    return input.males_count + input.females_count + input.children_under5;
  }
  throw new Error("invalid_configuration:REGISTRATION_FAMILY_SIZE_MODE");
}

Deno.serve(async (req: Request) => {
  let origins: string[];
  try {
    origins = allowedOrigins();
  } catch {
    return new Response(JSON.stringify({ error: "service_unavailable" }), {
      status: 503,
      headers: { "Content-Type": "application/json", "Cache-Control": "no-store" },
    });
  }

  const origin = req.headers.get("Origin");
  if (!origin || !origins.includes(origin)) {
    return json(req, origins, { error: "origin_not_allowed" }, 403);
  }
  if (req.method === "OPTIONS") return new Response(null, { status: 204, headers: corsHeaders(req, origins) });
  if (req.method !== "POST") return json(req, origins, { error: "method_not_allowed" }, 405);

  const idempotencyKey = req.headers.get("Idempotency-Key") ?? "";
  if (!/^[A-Za-z0-9_-]{16,128}$/.test(idempotencyKey)) {
    return json(req, origins, { error: "invalid_request" }, 400);
  }

  let input: ReturnType<typeof parsePublicRegistrationInput>;
  let captchaToken: string;
  try {
    const raw = await readBoundedBody(req);
    const envelope = JSON.parse(raw);
    if (!envelope || typeof envelope !== "object" || Array.isArray(envelope)) throw new Error("invalid");
    const keys = Object.keys(envelope);
    if (keys.some((key) => !["registration", "captcha_token"].includes(key))) throw new Error("invalid");
    if (typeof envelope.captcha_token !== "string" ||
        envelope.captcha_token.length < 10 || envelope.captcha_token.length > 2048) throw new Error("invalid");
    captchaToken = envelope.captcha_token;
    input = parsePublicRegistrationInput(envelope.registration);
  } catch (error) {
    if (error instanceof RangeError) return json(req, origins, { error: "payload_too_large" }, 413);
    if (error instanceof RegistrationValidationError || error instanceof SyntaxError) {
      return json(req, origins, { error: "invalid_request" }, 400);
    }
    return json(req, origins, { error: "invalid_request" }, 400);
  }

  try {
    const maxCount = integerEnv("REGISTRATION_MAX_COUNT", 1, 10000);
    const maxFamilySize = integerEnv("REGISTRATION_MAX_FAMILY_SIZE", 1, 10000);
    const maxRequests = integerEnv("REGISTRATION_RATE_LIMIT_MAX", 1, 100);
    const windowSeconds = integerEnv("REGISTRATION_RATE_LIMIT_WINDOW_SECONDS", 1, 86400);
    const computedFamilySize = familySize(input);
    if (
      input.males_count > maxCount || input.females_count > maxCount ||
      input.children_under5 > maxCount || computedFamilySize < 1 ||
      computedFamilySize > maxFamilySize
    ) {
      return json(req, origins, { error: "invalid_request" }, 400);
    }

    // Use only the edge-proxy client IP header. Fail closed rather than trusting a
    // browser-supplied X-Forwarded-For value or collapsing all visitors into one bucket.
    const remoteIp = req.headers.get("cf-connecting-ip")?.trim();
    if (!remoteIp || remoteIp.length > 64) {
      return json(req, origins, { error: "registration_temporarily_unavailable" }, 503);
    }
    if (!await verifyTurnstile(captchaToken, remoteIp)) {
      return json(req, origins, { error: "captcha_verification_failed" }, 400);
    }

    const payload = {
      head_name: input.head_name,
      phone: input.phone,
      governorate: input.governorate,
      district: input.district,
      camp: input.camp,
      males_count: input.males_count,
      females_count: input.females_count,
      children_under5: input.children_under5,
      housing_type: input.housing_type,
      priority_level: input.priority_level,
      informed_consent: input.informed_consent,
      whatsapp_number: input.whatsapp_number,
      whatsapp_consent: input.whatsapp_consent,
    };
    const payloadHash = await sha256(JSON.stringify(payload));
    const rateSecret = requiredEnv("REGISTRATION_RATE_KEY_SECRET");
    const rateKey = await sha256(rateSecret + ":" + remoteIp);
    const admin = createClient(requiredEnv("SUPABASE_URL"), requiredEnv("SUPABASE_SERVICE_ROLE_KEY"), {
      auth: { persistSession: false, autoRefreshToken: false },
    });

    const { data, error } = await admin.rpc("submit_jusoor_dev_registration_atomic", {
      p_idempotency_key: idempotencyKey,
      p_payload_hash: payloadHash,
      p_rate_key: rateKey,
      p_max_requests: maxRequests,
      p_window_seconds: windowSeconds,
      p_head_name: input.head_name,
      p_phone: input.phone,
      p_gov: input.governorate,
      p_district: input.district,
      p_camp: input.camp,
      p_family_size: computedFamilySize,
      p_males_count: input.males_count,
      p_females_count: input.females_count,
      p_children_under5: input.children_under5,
      p_housing_type: input.housing_type,
      p_priority_level: input.priority_level,
      p_whatsapp_number: input.whatsapp_number,
      p_whatsapp_consent: input.whatsapp_consent,
    });

    if (error || !Array.isArray(data) || !data[0] || typeof data[0].ref_code !== "string") {
      // Do not log or return database errors or registration payloads.
      return json(req, origins, { error: "registration_temporarily_unavailable" }, 503);
    }
    return json(req, origins, {
      success: true,
      tracking_reference: data[0].ref_code,
      replayed: data[0].replayed === true,
    }, 200);
  } catch {
    // Configuration and provider errors fail closed. Never log request PII or secrets.
    return json(req, origins, { error: "registration_temporarily_unavailable" }, 503);
  }
});
