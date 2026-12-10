import {
  InputValidationError,
  parseSimilarityInput,
} from "./_shared/validation.ts";

Deno.test("normalizes a phone and trims optional fields", () => {
  const result = parseSimilarityInput({
    phone: "+967 770-123-456",
    name: "  أحمد   محمد ",
    camp: " مخيم النور ",
  });

  if (result.phone !== "967770123456") throw new Error("phone normalization failed");
  if (result.name !== "أحمد محمد") throw new Error("name normalization failed");
  if (result.camp !== "مخيم النور") throw new Error("camp normalization failed");
});

Deno.test("requires either a valid phone or a name", () => {
  let rejected = false;
  try {
    parseSimilarityInput({ phone: "", name: " ", camp: "" });
  } catch (error) {
    rejected = error instanceof InputValidationError;
  }
  if (!rejected) throw new Error("empty lookup input should be rejected");
});

Deno.test("rejects overlong fields", () => {
  let rejected = false;
  try {
    parseSimilarityInput({ name: "ن".repeat(121) });
  } catch (error) {
    rejected = error instanceof InputValidationError;
  }
  if (!rejected) throw new Error("overlong name should be rejected");
});

Deno.test("rejects phone values outside the accepted digit range", () => {
  let rejected = false;
  try {
    parseSimilarityInput({ phone: "1234" });
  } catch (error) {
    rejected = error instanceof InputValidationError;
  }
  if (!rejected) throw new Error("short phone should be rejected");
});



Deno.test("rejects unsupported fields rather than silently ignoring them", () => {
  let rejected = false;
  try {
    parseSimilarityInput({ name: "Synthetic User", role: "admin" });
  } catch (error) {
    rejected = error instanceof InputValidationError;
  }
  if (!rejected) throw new Error("unsupported field should be rejected");
});

Deno.test("rejects alphabetic phone input", () => {
  let rejected = false;
  try {
    parseSimilarityInput({ phone: "abc1234567890" });
  } catch (error) {
    rejected = error instanceof InputValidationError;
  }
  if (!rejected) throw new Error("alphabetic phone should be rejected");
});
