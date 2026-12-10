import { createClient } from "npm:@supabase/supabase-js@2.89.0";
import {
  InputValidationError,
  parseSimilarityInput,
} from "./_shared/validation.ts";
import { buildCorsHeaders } from "./_shared/cors.ts";

function responseHeaders(req: Request): Headers {
  const allowedOrigins = (Deno.env.get("CORS_ALLOWED_ORIGINS") ?? "")
    .split(",")
    .map((origin) => origin.trim())
    .filter(Boolean);
  return buildCorsHeaders(req.headers.get("Origin"), allowedOrigins);
}

function jsonResponse(
  req: Request, body: Record<string, unknown>, status = 200,
): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: responseHeaders(req),
  });
}

function env(name: string): string {
  const value = Deno.env.get(name);
  if (!value) throw new Error(`Missing required server environment variable: ${name}`);
  return value;
}

function defaultKeyFromJson(name: string): string | null {
  const raw = Deno.env.get(name);
  if (!raw) return null;
  try {
    const parsed = JSON.parse(raw);
    return typeof parsed.default === "string" ? parsed.default : null;
  } catch {
    return null;
  }
}

async function readBoundedBody(req: Request, maxBytes: number): Promise<string> {
  const reader = req.body?.getReader();
  if (!reader) return "";
  const chunks: Uint8Array[] = [];
  let total = 0;

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    total += value.byteLength;
    if (total > maxBytes) {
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

Deno.serve(async (req: Request) => {
  if (req.method === "OPTIONS") {
    const headers = responseHeaders(req);
    if (req.headers.get("Origin") && !headers.has("Access-Control-Allow-Origin")) {
      return new Response(null, { status: 403, headers });
    }
    return new Response("ok", { status: 204, headers });
  }

  if (req.method !== "POST") {
    return jsonResponse(req, { error: "method_not_allowed" }, 405);
  }

  const authorization = req.headers.get("Authorization") || "";
  const tokenMatch = authorization.match(/^Bearer\s+(.+)$/i);
  if (!tokenMatch) {
    return jsonResponse(req, { error: "unauthorized" }, 401);
  }

  let input;
  try {
    const rawBody = await readBoundedBody(req, 4096);
    input = parseSimilarityInput(JSON.parse(rawBody));
  } catch (error) {
    if (error instanceof RangeError) {
      return jsonResponse(req, { error: "payload_too_large" }, 413);
    }
    if (error instanceof InputValidationError || error instanceof SyntaxError) {
      return jsonResponse(req, { error: "invalid_request" }, 400);
    }
    return jsonResponse(req, { error: "invalid_request" }, 400);
  }

  try {
    const projectUrl = env("SUPABASE_URL");
    const anonKey = Deno.env.get("SUPABASE_ANON_KEY") ??
      defaultKeyFromJson("SUPABASE_PUBLISHABLE_KEYS");
    const serviceRoleKey = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY") ??
      defaultKeyFromJson("SUPABASE_SECRET_KEYS");
    if (!anonKey || !serviceRoleKey) {
      throw new Error("Missing Supabase publishable/secret server environment");
    }

    // Verify the bearer token against Supabase Auth. Never trust browser-stored roles.
    const authClient = createClient(projectUrl, anonKey, {
      auth: { persistSession: false, autoRefreshToken: false },
    });
    const { data: authData, error: authError } = await authClient.auth.getUser(tokenMatch[1]);
    const userId = authData.user?.id;
    if (authError || !userId) {
      return jsonResponse(req, { error: "unauthorized" }, 401);
    }

    // This client is server-only. Its key must never be sent to the browser.
    const admin = createClient(projectUrl, serviceRoleKey, {
      auth: { persistSession: false, autoRefreshToken: false },
    });

    // Require one unambiguous, active app_users identity. User metadata is not used.
    const { data: memberships, error: membershipError } = await admin
      .from("app_users")
      .select("id, role, is_active, status")
      .or(`auth_uid.eq.${userId},auth_user_id.eq.${userId}`)
      .limit(2);

    if (membershipError) {
      return jsonResponse(req, { error: "authorization_unavailable" }, 503);
    }

    if (!memberships || memberships.length !== 1) {
      return jsonResponse(req, { error: "forbidden" }, 403);
    }

    const membership = memberships[0];
    const role = String(membership.role || "").toLowerCase();
    const activeStatus = String(membership.status ?? "").toLowerCase() === "active";
    if (
      !["rep", "admin"].includes(role) ||
      membership.is_active !== true ||
      !activeStatus
    ) {
      return jsonResponse(req, { error: "forbidden" }, 403);
    }

    // Existing database function performs the lookup. PII remains server-side.
    const { data, error } = await admin.rpc("check_beneficiary_similarity", {
      p_phone: input.phone ?? "",
      p_name: input.name ?? "",
      p_camp: input.camp ?? "",
    });

    if (error) {
      // Do not return database messages or input data to the caller.
      return jsonResponse(req, { error: "similarity_check_unavailable" }, 503);
    }

    const result = Array.isArray(data) ? data[0] : data;
    if (!result || typeof result.is_duplicate !== "boolean") {
      return jsonResponse(req, { error: "invalid_similarity_result" }, 502);
    }

    // Deliberately omit matched_ref and all beneficiary PII from the response.
    return jsonResponse(req, {
      isSimilar: result.is_duplicate,
      reason: result.is_duplicate ? "possible_duplicate_requires_human_review" : null,
    });
  } catch (_error) {
    // No console logging: request payloads contain personal data.
    return jsonResponse(req, { error: "internal_error" }, 500);
  }
});
