import { GoogleGenerativeAI } from "@google/generative-ai";

function getGeminiClient(): GoogleGenerativeAI {
  const apiKey = process.env.GEMINI_API_KEY;
  if (!apiKey) throw new Error("GEMINI_API_KEY not configured");
  return new GoogleGenerativeAI(apiKey);
}

export async function estimateNutritionWithGemini(
  dish: string,
  baseValues: object | null,
  state: string,
  district: string
): Promise<object> {
  const client = getGeminiClient();
  const model = client.getGenerativeModel({ model: "gemini-1.5-flash" });

  const prompt = `User is in ${district}, ${state}. Dish: ${dish}.
${baseValues ? `Base IFCT 2017 values: ${JSON.stringify(baseValues)}.` : "No base data available, estimate from scratch."}
Adjust for local preparation style (cooking oils, spices, portion norms for this region).
Return ONLY valid JSON (no markdown):
{
  "calories": 0,
  "protein_g": 0.0,
  "carbs_g": 0.0,
  "fat_g": 0.0,
  "fiber_g": 0.0,
  "portion_size_g": 0,
  "region_note": "brief explanation of regional adjustments"
}`;

  const result = await model.generateContent(prompt);
  const text = result.response.text().trim();
  return safeParseGeminiJson(text);
}

function safeParseGeminiJson(text: string): unknown {
  try { return JSON.parse(text); } catch {}
  const mdMatch = text.match(/```(?:json)?\s*(\{[\s\S]*?\})\s*```/);
  if (mdMatch) { try { return JSON.parse(mdMatch[1]); } catch {} }
  const objMatch = text.match(/\{[\s\S]*\}/);
  if (objMatch) { try { return JSON.parse(objMatch[0]); } catch {} }
  throw new Error(`Could not parse Gemini response: ${text.slice(0, 200)}`);
}
